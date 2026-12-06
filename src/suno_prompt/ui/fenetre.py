"""Fenêtre principale : compositeur, paramètres, génération en arrière-plan."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QMainWindow,
    QMessageBox,
    QTabWidget,
)

from ..core.assistant import (
    RapportApplication,
    appliquer_changements,
    comparer,
    decrire_structure_retouche,
    libelle_retouche,
    libelle_version_retouche,
    lire_reponse_assistant,
)
from ..core.versions import (
    HistoriqueVersions,
    VersionMorceau,
    appliquer_instantane,
    historique_depuis,
    instantane_projet,
    maintenant,
)
from ..core.catalogues import obtenir_fournisseur
from ..core.langues import a_besoin_de_traduction
from ..core.cout import ajouter_couts, calculer_cout, date_tarifs, estimer_cout, sommer_usages
from ..core.estimation import estimer_etape
from ..core.parametres_ia import (
    appliquer_parametres_ia,
    assainir_parametres,
    mention_hors_catalogue_appliquee,
)
from ..core.structure import avertissements_structure
from ..core.voix import libelle_voix
from ..core.voix_proposition import RapportPrefill
from ..core.prompts import messages_assistant
from ..core.texte import construire_titre_auto, titre_pour_sauvegarde
from ..core.validation import erreurs_saisie
from ..providers.assistant import MAX_TOKENS_ASSISTANT, repondre_assistant
from ..providers.client import appliquer_surcharge, ouvrir_client, tester_connexion
from ..providers.erreurs import Annulation, ErreurIA
from ..providers.generation import (
    generer_progressif,
    proposer_parametres,
    regenerer_paroles,
    regenerer_style,
    retoucher_interpretation,
    retoucher_paroles,
    retoucher_titre,
)
from ..providers.secrets import CoffreSysteme, resoudre_cle
from ..storage.chemins import dossier_donnees, dossier_programme
from ..storage.erreurs import ErreurStockage
from ..storage.conversations import ajouter_message, derniere_conversation, nouvelle_conversation
from ..storage.journal import journaliser
from ..storage.journal_couts import JournalCouts, reprendre_historique
from ..storage.prompts import (
    charger_prompt,
    mettre_a_jour_prompt,
    projet_depuis_enregistrement,
    resultat_depuis_enregistrement,
    ecrire_prompt,
    sauvegarder_manuel,
    sauvegarder_prompt,
)
from .resultats import DialogueVersions
from ..storage.reglages import Reglages, lire_plafond
from ..workers.tache import TacheGeneration
from .a_propos import texte_a_propos
from .apercu import formater_cout
from .bibliotheque import PageBibliotheque
from .compositeur import Compositeur
from .couts import PageCouts
from .controles import confirmer
from .icone import appliquer_icone
from .parametres import PageParametres
from .theme import appliquer_theme


def _textes_differents(resultat, edite) -> bool:
    return (
        (resultat.paroles or "") != (edite.paroles or "")
        or (resultat.prompt_style or "") != (edite.prompt_style or "")
        or (resultat.traduction or "") != (edite.traduction or "")
        or (resultat.titre_chanson or "") != (edite.titre_chanson or "")
    )


def coin_visible(
    x: int,
    y: int,
    largeur: int,
    hauteur: int,
    zones: list[tuple[int, int, int, int]],
) -> tuple[int, int] | None:
    """None si la fenêtre coupe déjà un écran. Sinon un coin du premier écran."""
    if largeur <= 0 or hauteur <= 0 or not zones:
        return None

    def coupe(zone: tuple[int, int, int, int]) -> bool:
        gauche, haut, large, haut_zone = zone
        if large <= 0 or haut_zone <= 0:
            return False
        return not (
            x + largeur <= gauche
            or gauche + large <= x
            or y + hauteur <= haut
            or haut + haut_zone <= y
        )

    if any(coupe(zone) for zone in zones):
        return None
    gauche, haut, _large, _haut = zones[0]
    return gauche + 40, haut + 40


class FenetrePrincipale(QMainWindow):
    def __init__(self, dossier=None, coffre=None, transport=None):
        super().__init__()
        self.dossier = (
            Path(dossier) if dossier is not None else dossier_donnees(dossier_programme())
        )
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.coffre = coffre if coffre is not None else CoffreSysteme()
        self._transport_injecte = transport
        self._transport_actif = None
        self._config_actif: dict = {}
        self.reglages = Reglages(self.dossier)
        self._tache = None
        self._mode = ""
        self._resultat = None
        self._projet_genere = None
        self._nom_auto = None
        self._signature_auto = None
        self._titre_sauvegarde_auto = ""
        self._titre_fichier = ""
        self._photo: tuple | None = None
        self._photo_reglages: tuple | None = None
        self._discussion = None
        self._autres_en_cours = False
        self._dernier_assistant = "DeepSeek"
        self._dernier_generation = "DeepSeek"
        self._cout_accepte: set[str] = set()
        self._historique = HistoriqueVersions()
        self._retouche = None
        self._journal = None
        self._journal_morceau = None

        self.setWindowTitle("Aetherkor Prompt Studio")
        appliquer_icone(self)
        self._installer_menu()
        self.setMinimumSize(960, 640)
        self.resize(1200, 800)
        self.compositeur = Compositeur(self.dossier / "saved_structures")
        self.compositeur.definir_config_estimation(self._config_generation)
        self.parametres = PageParametres(self.reglages, self.coffre, self.dossier)
        self.compositeur.mots_uses = self.parametres.mots_saisis()
        self.parametres.mots_uses_modifies.connect(self._prendre_mots_uses)
        self.bibliotheque = PageBibliotheque(
            self.dossier / "saved_prompts",
            self.dossier / "saved_structures",
            self.dossier,
        )
        self.couts = PageCouts(self.dossier)
        self.onglets = QTabWidget()
        self.onglets.addTab(self.compositeur, "Compositeur")
        self.onglets.addTab(self.bibliotheque, "Bibliothèque")
        self.onglets.addTab(self.couts, "Coûts")
        self.onglets.addTab(self.parametres, "Paramètres")
        self.setCentralWidget(self.onglets)

        self.compositeur.demander_generation.connect(self.generer)
        self.compositeur.demander_annulation.connect(self.annuler)
        self.compositeur.demander_paroles.connect(self.regenerer_paroles)
        self.compositeur.demander_style.connect(self.regenerer_style)
        self.compositeur.demander_prefill.connect(self.prefill)
        self.compositeur.demander_enregistrement.connect(self.enregistrer)
        self.compositeur.demander_nouveau.connect(self.nouveau)
        self.compositeur.fournisseur_change.connect(lambda _nom: self._rafraichir_cle())
        self.compositeur.demander_parametres.connect(lambda: self.onglets.setCurrentWidget(self.parametres))
        self.compositeur.assistant.ouvrir_parametres.connect(self._ouvrir_parametres_assistant)
        self.compositeur.demander_message_assistant.connect(self.envoyer_assistant)
        self.compositeur.demander_ecrire_maintenant.connect(self._ecrire_maintenant)
        self.compositeur.demander_autres_questions.connect(self._poser_autres_questions)
        self.compositeur.assistant.questions_change.connect(self._memoriser_questions)
        self.compositeur.demander_nouvelle_discussion.connect(self.nouvelle_discussion)
        self.compositeur.appliquer_proposition.connect(self.appliquer_proposition)
        self.compositeur.ignorer_proposition.connect(self.ignorer_proposition)
        self.compositeur.demander_retouche.connect(self.lancer_retouche)
        self.compositeur.assistant.ignorer_retouche.connect(self.ignorer_retouche)
        self.compositeur.annuler_version.connect(self.annuler_version)
        self.compositeur.retablir_version.connect(self.retablir_version)
        self.compositeur.ouvrir_versions.connect(self.ouvrir_versions)
        for zone in (
            self.compositeur.resultats.paroles,
            self.compositeur.resultats.style,
            self.compositeur.resultats.traduction,
            self.compositeur.resultats.titre,
        ):
            zone.textChanged.connect(self._maj_boutons_versions)
        self.compositeur.assistant.fournisseur_change.connect(self._sur_fournisseur_assistant)
        self.compositeur.combo_fournisseur.currentTextChanged.connect(self._sur_fournisseur_generation)
        self.parametres.theme_demande.connect(self.appliquer_theme_visuel)
        self.parametres.cles_modifiees.connect(self._rafraichir_cle)
        self.parametres.cles_modifiees.connect(self.compositeur._maj_cout_estime)
        self.parametres.tester_demande.connect(self.tester_cle)
        self.bibliotheque.charger_demande.connect(self._charger_bibliotheque)
        self.bibliotheque.modifie.connect(self._bibliotheque_modifiee)
        self.bibliotheque.supprime.connect(self._bibliotheque_supprimee)
        self.bibliotheque.importe.connect(self._apres_import)
        self.onglets.currentChanged.connect(self._onglet_change)

        self._raccourcis = []
        for sequence in ("Ctrl+Return", "Ctrl+Enter"):
            raccourci = QShortcut(QKeySequence(sequence), self)
            raccourci.activated.connect(self._raccourci_generer)
            self._raccourcis.append(raccourci)
        sauver = QShortcut(QKeySequence("Ctrl+S"), self)
        sauver.activated.connect(self.enregistrer)
        self._raccourcis.append(sauver)
        self._maj_raccourcis()

        self._restaurer()
        self._rafraichir_cle()
        appliquer_theme(QApplication.instance(), self.reglages.theme_visuel())
        self._reprendre_couts()

    def _installer_menu(self) -> None:
        aide = self.menuBar().addMenu("Aide")
        self.action_a_propos = QAction("À propos", self)
        self.action_a_propos.triggered.connect(self.afficher_a_propos)
        aide.addAction(self.action_a_propos)

    def afficher_a_propos(self) -> None:
        QMessageBox.about(self, "À propos", texte_a_propos(self.dossier))

    def appliquer_theme_visuel(self, nom: str) -> None:
        self.reglages.definir_theme(nom)
        self.reglages.enregistrer()
        appliquer_theme(QApplication.instance(), self.reglages.theme_visuel())

    def _consigne_assistant(self) -> str:
        """Dernier message de l'utilisateur à l'assistant, ou une chaîne vide."""
        for message in reversed(self.compositeur.assistant.historique()):
            if message.get("role") == "user":
                return str(message.get("texte") or "")
        return ""

    def _poser_consigne_assistant(self, projet) -> None:
        projet.consigne_assistant = self._consigne_assistant()

    def generer(self) -> None:
        if self._occupe():
            return
        projet = self.compositeur.lire_projet()
        self._poser_consigne_assistant(projet)
        erreurs = erreurs_saisie(projet)
        if erreurs:
            self.onglets.setCurrentWidget(self.compositeur)
            self.compositeur.montrer_saisie_a_corriger(projet)
            self.compositeur.definir_banniere("\n".join(erreurs), "erreur")
            return
        try:
            client = self._ouvrir(projet.fournisseur)
        except ErreurIA as erreur:
            self.compositeur.definir_banniere(erreur.message, "erreur")
            return
        if self._plafond_refuse(projet, "generer", client.config):
            return
        self._signaler_contradictions(projet)
        self._projet_genere = projet
        self._lancer(
            lambda etape, annule: generer_progressif(
                projet, client, etape=etape, annule=annule, parallele=True
            ),
            "generer",
        )

    def regenerer_paroles(self) -> None:
        self._regenerer("paroles")

    def regenerer_style(self) -> None:
        self._regenerer("style")

    def prefill(self) -> None:
        if self._occupe():
            return
        projet = self.compositeur.lire_projet()
        brief = self.compositeur.brief_texte()
        if not brief.strip() and not projet.theme.strip():
            self.compositeur.definir_banniere(
                "Renseignez une consigne ou un thème avant de proposer les réglages.",
                "erreur",
            )
            return
        try:
            client = self._ouvrir(projet.fournisseur, morceau=False)
        except ErreurIA as erreur:
            self.compositeur.definir_banniere(erreur.message, "erreur")
            return

        def action(etape, annule):
            etape("Proposition des réglages…")
            if annule():
                raise Annulation()
            return proposer_parametres(
                client,
                brief,
                projet.theme,
                projet.temperature,
                audace=projet.audace,
                annule=annule,
                avec_usage=True,
            )

        self._lancer(action, "prefill")

    def envoyer_assistant(self, texte: str) -> None:
        self._envoyer_assistant(texte, None, False)

    def _ecrire_maintenant(self, texte: str) -> None:
        self._envoyer_assistant(texte, False, False)

    def _poser_autres_questions(self, texte: str) -> None:
        self._envoyer_assistant(texte, None, True)

    def _envoyer_assistant(self, texte: str, questions_actives, autres_questions: bool) -> None:
        if self._occupe():
            self.compositeur.assistant.rendre_cartes_non_envoyees()
            return
        texte = (texte or "").strip()
        if not texte:
            self.compositeur.assistant.rendre_cartes_non_envoyees()
            return
        if questions_actives is None:
            actives = self.compositeur.assistant.questions_avant_ecrire()
        else:
            actives = bool(questions_actives)
        extra = bool(autres_questions)
        self.onglets.setCurrentWidget(self.compositeur)
        projet = self.compositeur.lire_projet()
        try:
            client = self._ouvrir(self.compositeur.assistant.fournisseur(), morceau=False)
        except ErreurIA as erreur:
            self.compositeur.assistant.ajouter_erreur(erreur.message)
            self.compositeur.assistant.rendre_cartes_non_envoyees()
            return
        historique = self.compositeur.assistant.historique()
        self.compositeur.assistant.figer_cartes_questions()
        self.compositeur.assistant.oublier_gel_des_cartes()
        self.compositeur.assistant.ajouter_utilisateur(texte)
        self.compositeur.assistant.vider_saisie()
        self._assurer_discussion()
        try:
            ajouter_message(
                self._dossier_conversations(),
                self._discussion,
                {"role": "user", "texte": texte},
            )
        except ErreurStockage as erreur:
            self.compositeur.definir_banniere(str(erreur), "erreur")
        self.compositeur.assistant.montrer_attente(
            estimer_cout(
                self._config_actif,
                messages_assistant(
                    historique,
                    projet,
                    texte,
                    questions_actives=actives,
                    autres_questions=extra,
                ),
                MAX_TOKENS_ASSISTANT,
            )
        )

        def action(etape, annule):
            etape("Réponse de l'assistant…")
            return repondre_assistant(
                client,
                historique,
                projet,
                texte,
                annule=annule,
                questions_actives=actives,
                autres_questions=extra,
            )

        self._autres_en_cours = extra
        self._lancer(action, "assistant")

    def _memoriser_questions(self, actif: bool) -> None:
        self.reglages.definir_questions_avant_ecrire(bool(actif))
        try:
            self.reglages.enregistrer()
        except OSError:
            pass

    def nouvelle_discussion(self) -> None:
        if self._occupe() or not self.compositeur.assistant.a_des_messages():
            return
        nom, _data = nouvelle_conversation(
            self._dossier_conversations(),
            self.compositeur.assistant.fournisseur(),
        )
        self._discussion = nom
        self.compositeur.assistant.vider()

    def appliquer_proposition(self, changements) -> None:
        if not any(getattr(changement, "coche", False) for changement in changements or []):
            self.compositeur.definir_banniere(
                "Aucune case cochée. Les réglages n'ont pas changé.",
                "attention",
            )
            return
        rapport = RapportApplication()
        projet = appliquer_changements(self.compositeur.lire_projet(), changements, rapport)
        self.compositeur.afficher_projet(
            projet,
            self.compositeur.brief_texte(),
            raccorder_souvenir=True,
        )
        texte = "Réglages appliqués. Vérifie-les dans les onglets, puis clique sur Générer les prompts."
        nombre = rapport.citations_non_appliquees
        if nombre == 1:
            texte += " 1 citation n'a pas pu être appliquée."
        elif nombre > 1:
            texte += f" {nombre} citations n'ont pas pu être appliquées."
        self.compositeur.definir_banniere(texte, "ok")

    def ignorer_proposition(self) -> None:
        self.compositeur.definir_banniere(
            "Proposition ignorée. Les réglages n'ont pas changé.",
            "ok",
        )

    def ignorer_retouche(self) -> None:
        self.compositeur.definir_banniere("Retouche ignorée.", "ok")

    def lancer_retouche(self, retouche) -> None:
        if self._occupe():
            return
        if not isinstance(retouche, dict):
            return
        if self._resultat is None:
            self.compositeur.definir_banniere("Générez d'abord un prompt.", "erreur")
            return
        self._memoriser_editions()
        projet = self.compositeur.lire_projet()
        self._poser_consigne_assistant(projet)
        self._projet_genere = projet
        try:
            client = self._ouvrir(projet.fournisseur, rattacher=True)
        except ErreurIA as erreur:
            self.compositeur.definir_banniere(erreur.message, "erreur")
            return
        self._retouche = retouche
        if self._plafond_refuse(projet, "retouche", client.config):
            return
        cible = retouche.get("cible") or "paroles"
        sections = list(retouche.get("sections") or [])
        consigne = retouche.get("consigne") or ""
        structure = retouche.get("structure")
        paroles = self._resultat.paroles or ""
        style = self._resultat.prompt_style or ""
        traduction = self._resultat.traduction or ""

        if cible == "style":
            action = lambda etape, annule: regenerer_style(
                projet, client, etape=etape, annule=annule, consigne=consigne
            )
        elif cible == "titre":
            action = lambda etape, annule: retoucher_titre(
                projet, client, consigne, etape=etape, annule=annule
            )
        elif cible == "interpretation":
            action = lambda etape, annule: retoucher_interpretation(
                projet,
                client,
                paroles,
                sections,
                consigne,
                style,
                traduction=traduction,
                etape=etape,
                annule=annule,
            )
        else:
            action = lambda etape, annule: retoucher_paroles(
                projet,
                client,
                paroles,
                sections,
                consigne,
                style,
                structure=structure,
                etape=etape,
                annule=annule,
            )
        self._lancer(action, "retouche")

    def annuler_version(self) -> None:
        if self._occupe() or self._resultat is None:
            return
        if self._memoriser_editions() and not self._historique.peut_annuler():
            self._enregistrer_auto(self._resultat, sur_place=True)
        version = self._historique.annuler()
        if version is None:
            self._maj_boutons_versions()
            return
        self._appliquer_version(version)

    def retablir_version(self) -> None:
        if self._occupe() or self._resultat is None:
            return
        poussee = self._memoriser_editions()
        version = self._historique.retablir()
        if version is None:
            if poussee:
                self._enregistrer_auto(self._resultat, sur_place=True)
            self._maj_boutons_versions()
            return
        self._appliquer_version(version)

    def ouvrir_versions(self) -> None:
        if self._occupe():
            return
        if not self._historique.versions:
            self.compositeur.definir_banniere("Aucune version enregistrée.", "attention")
            return
        dialogue = DialogueVersions(self._historique, self)
        if not dialogue.exec():
            return
        if not dialogue.action or dialogue.action[0] != "restaurer":
            return
        self._restaurer_version(dialogue.action[1])

    def enregistrer(self) -> None:
        if self._occupe():
            return
        if self._resultat is None:
            self.compositeur.definir_banniere(
                "Générez un prompt avant de l'enregistrer.", "erreur"
            )
            return
        projet = self.compositeur.lire_projet()
        self._projet_genere = projet
        self._memoriser_editions()
        resultat = self.compositeur.resultat_edite(self._resultat)
        resultat.theme = projet.theme
        resultat.style_musical = projet.style_musical()
        self._suivre_titre_chanson(resultat)
        titre = self.compositeur.resultats.titre_sauvegarde.text().strip()
        if not titre:
            self.compositeur.definir_banniere("Donnez un titre à la sauvegarde.", "erreur")
            return
        versions, curseur = self._arguments_versions()
        try:
            nom = sauvegarder_manuel(
                self.dossier / "saved_prompts",
                projet,
                resultat,
                titre,
                self._nom_auto,
                self._signature_auto,
                versions=versions,
                version_courante=curseur,
            )
        except ErreurStockage as erreur:
            self.compositeur.definir_banniere(str(erreur), "erreur")
            return
        self._resultat.paroles = resultat.paroles
        self._resultat.prompt_style = resultat.prompt_style
        self._resultat.traduction = resultat.traduction
        self._resultat.titre_chanson = resultat.titre_chanson
        self._resultat.theme = resultat.theme
        self._resultat.style_musical = resultat.style_musical
        self._projet_genere = projet
        self._nom_auto = nom
        self._signature_auto = resultat.signature()
        self._titre_fichier = titre
        self._fixer_photo()
        self._maj_boutons_versions()
        journaliser(self.dossier, f"Enregistré : {nom}")
        self._lier_morceau(nom, titre)
        self.bibliotheque.rafraichir()
        self.compositeur.definir_banniere(f"Enregistré : {nom}", "ok")

    def nouveau(self) -> None:
        if self._occupe():
            return
        if not confirmer(
            self,
            "Nouveau projet",
            "Effacer le formulaire ? La chanson déjà enregistrée reste dans son dossier.",
            "Effacer",
            "Annuler",
        ):
            return
        self._oublier_resultat()
        self.compositeur.vider()

    def annuler(self) -> None:
        if self._tache is None or not self._tache.isRunning():
            return
        self._tache.demander_arret()
        transport = self._transport_actif
        if transport is not None and hasattr(transport, "fermer"):
            transport.fermer()
        self.compositeur.definir_etape("Annulation demandée…")

    def tester_cle(self, nom: str, cle: str, modele: str) -> None:
        if self._occupe():
            return
        self.parametres.definir_message("Test de la clé en cours…", "attention")
        journal = self._journal_pour(nom, morceau=False)

        def action(etape, annule):
            etape("Test de la clé…")
            if annule():
                raise Annulation()
            return tester_connexion(
                nom,
                coffre=self.coffre,
                transport=self._transport_injecte,
                cle=cle or None,
                modele=modele or None,
                journal=journal,
            )

        self._lancer(action, "test")

    def closeEvent(self, event) -> None:
        if self._retouches_non_enregistrees() and not self._occupe():
            if confirmer(
                self,
                "Fermeture",
                "Enregistrer les retouches avant de fermer ?",
                "Enregistrer",
                "Fermer sans enregistrer",
            ):
                self.enregistrer()
                if self._retouches_non_enregistrees():
                    event.ignore()
                    return
        self._sauver_session()
        tache = self._tache
        if tache is not None and tache.isRunning():
            tache.demander_arret()
            transport = self._transport_actif
            if transport is not None and hasattr(transport, "fermer"):
                transport.fermer()
            for signal in (
                tache.progression,
                tache.terminee,
                tache.echouee,
                tache.annulee,
                tache.finished,
            ):
                try:
                    signal.disconnect()
                except (RuntimeError, TypeError):
                    pass
            application = QApplication.instance()
            if application is not None:
                application.setQuitOnLastWindowClosed(False)
                tache.finished.connect(application.quit)
                if not tache.isRunning():
                    application.quit()
            tache.setParent(None)
            self._tache = None
        event.accept()

    def _regenerer(self, mode: str) -> None:
        if self._occupe():
            return
        if self._resultat is None:
            self.compositeur.definir_banniere("Générez d'abord un prompt.", "erreur")
            return
        projet = self.compositeur.lire_projet()
        self._poser_consigne_assistant(projet)
        erreurs = erreurs_saisie(projet)
        if erreurs:
            self.onglets.setCurrentWidget(self.compositeur)
            self.compositeur.montrer_saisie_a_corriger(projet)
            self.compositeur.definir_banniere("\n".join(erreurs), "erreur")
            return
        try:
            client = self._ouvrir(projet.fournisseur)
        except ErreurIA as erreur:
            self.compositeur.definir_banniere(erreur.message, "erreur")
            return
        if self._plafond_refuse(projet, mode, client.config):
            return
        self._projet_genere = projet
        style = self.compositeur.resultats.style.toPlainText()
        if mode == "paroles":
            action = lambda etape, annule: regenerer_paroles(
                projet, client, style, etape=etape, annule=annule
            )
        else:
            action = lambda etape, annule: regenerer_style(
                projet, client, etape=etape, annule=annule
            )
        self._lancer(action, mode)

    def _ouvrir(self, nom: str, *, morceau: bool = True, rattacher: bool = False):
        surcharge = self.reglages.surcharge(nom)
        modele = str(surcharge.get("modele") or "").strip() or None
        client = ouvrir_client(
            nom,
            coffre=self.coffre,
            transport=self._transport_injecte,
            modele=modele,
        )
        appliquer_surcharge(client, surcharge)
        client.journal = self._journal_pour(nom, morceau=morceau, rattacher=rattacher)
        client.carnet = lambda message, dossier=self.dossier: journaliser(dossier, message)
        self._transport_actif = client.transport
        self._config_actif = dict(client.config)
        return client

    def _journal_pour(self, nom: str, *, morceau: bool = True, rattacher: bool = False):
        """Une génération neuve part sans morceau. Seul rattacher garde celui affiché.

        rattacher sert à une retouche, qui réécrit le même fichier.
        Une régénération écrit un nouveau fichier : elle ne le reprend pas.
        Le journal du morceau reste celui qui a produit la chanson : un message
        à l'assistant ou un test de clé ne le remplace pas.
        """
        try:
            config = dict(obtenir_fournisseur(nom))
        except KeyError:
            config = {}
        surcharge = self.reglages.surcharge(nom)
        prix_modifies = any(
            surcharge.get(cle) not in (None, "")
            for cle in ("prix_prompt", "prix_completion")
        )
        garder = morceau and rattacher
        journal = JournalCouts(
            self.dossier,
            source_tarif="parametres" if prix_modifies else "catalogue",
            date_tarifs="" if prix_modifies else date_tarifs(config),
            titre=self._titre_connu() if garder else "",
            id_morceau=(self._nom_auto or "") if garder else "",
        )
        self._journal = journal
        if morceau:
            self._journal_morceau = journal
        return journal

    def _lancer(self, action, mode: str) -> None:
        self._mode = mode
        theme = (self.compositeur.champ_theme.toPlainText() or "").strip().replace("\n", " ")
        if len(theme) > 80:
            theme = theme[:80] + "…"
        nom = (
            self.compositeur.assistant.fournisseur()
            if mode == "assistant"
            else self.compositeur.fournisseur()
        )
        journaliser(
            self.dossier,
            f"{mode} demandé — {nom}"
            + (f" — {theme}" if theme else ""),
        )
        self._tache = TacheGeneration(action)
        self._tache.progression.connect(self.compositeur.definir_etape)
        self._tache.terminee.connect(self._terminee)
        self._tache.echouee.connect(self._echouee)
        self._tache.annulee.connect(self._annulee)
        self._tache.finished.connect(self._fin_occupation)
        self.compositeur.definir_occupe(True)
        if mode == "test":
            self.onglets.setCurrentWidget(self.parametres)
        else:
            self.onglets.setCurrentWidget(self.compositeur)
        self._tache.start()

    def _terminee(self, resultat) -> None:
        if self._mode == "test":
            self.parametres.definir_message(str(resultat), "ok")
            self.parametres.rafraichir_cles()
            return
        if self._mode == "prefill":
            self._appliquer_prefill(resultat)
            return
        if self._mode == "assistant":
            self._montrer_reponse_assistant(resultat)
            return
        if self._mode == "paroles":
            self._fusionner_paroles(resultat)
            return
        if self._mode == "style":
            self._fusionner_style(resultat)
            return
        if self._mode == "retouche":
            self._appliquer_retouche(resultat)
            return
        self._resultat = resultat
        self._historique = HistoriqueVersions()
        self._pousser_version("generation", "Génération")
        self._montrer(resultat)
        self._montrer_structure_generee()
        self._enregistrer_auto(resultat)

    def _fusionner_paroles(self, partiel) -> None:
        self._memoriser_editions()
        base = self._resultat
        base.paroles = partiel.paroles
        base.traduction = partiel.traduction
        base.prompt_style = partiel.prompt_style
        self._reprendre_choix(base, partiel)
        self._cumuler(base, partiel)
        self._montrer(base)
        self._montrer_structure_generee()
        self._enregistrer_auto(base)

    def _fusionner_style(self, partiel) -> None:
        self._memoriser_editions()
        base = self._resultat
        base.prompt_style = partiel.prompt_style
        self._reprendre_choix(base, partiel)
        self._cumuler(base, partiel)
        self._montrer(base)
        self._enregistrer_auto(base)

    def _cumuler(self, base, partiel) -> None:
        """Les jetons s'additionnent. Chaque coût garde le prix de son propre appel."""
        base.avertissements = list(partiel.avertissements)
        base.usage = sommer_usages([base.usage, partiel.usage])
        base.cout_usd = ajouter_couts(base.cout_usd, partiel.cout_usd)

    def _memoriser_editions(self) -> bool:
        """Garde les textes encore seulement affichés, avant d'en remplacer une partie."""
        if self._resultat is None:
            return False
        edite = self.compositeur.resultat_edite(self._resultat)
        if not _textes_differents(self._resultat, edite):
            self._copier_textes(edite)
            return False
        self._assurer_base()
        self._copier_textes(edite)
        self._pousser_version("edition", "Édition manuelle")
        return True

    def _copier_textes(self, edite) -> None:
        self._resultat.paroles = edite.paroles
        self._resultat.prompt_style = edite.prompt_style
        self._resultat.traduction = edite.traduction
        self._resultat.titre_chanson = edite.titre_chanson

    def _assurer_base(self) -> None:
        """Garde l'état d'avant une édition, pour pouvoir l'annuler."""
        courante = self._historique.courante()
        if courante is not None and self._meme_version(courante):
            return
        self._pousser_version("edition", "Version chargée")

    def _meme_version(self, version) -> bool:
        return (
            (version.paroles or "") == (self._resultat.paroles or "")
            and (version.prompt_style or "") == (self._resultat.prompt_style or "")
            and (version.traduction or "") == (self._resultat.traduction or "")
            and (version.titre_chanson or "") == (self._resultat.titre_chanson or "")
        )

    def _pousser_version(self, origine: str, libelle: str) -> None:
        if self._resultat is None:
            return
        projet = self._projet_genere or self.compositeur.lire_projet()
        self._historique.enregistrer(
            VersionMorceau(
                date=maintenant(),
                origine=origine,
                libelle=libelle,
                paroles=self._resultat.paroles or "",
                prompt_style=self._resultat.prompt_style or "",
                traduction=self._resultat.traduction or "",
                titre_chanson=self._resultat.titre_chanson or "",
                projet=instantane_projet(projet),
            )
        )
        self._maj_boutons_versions()

    def _arguments_versions(self):
        if not self._historique.versions:
            return None, None
        return self._historique.vers_dicts(), self._historique.curseur

    def _edition_en_cours(self) -> bool:
        if self._resultat is None or not hasattr(self, "compositeur"):
            return False
        return _textes_differents(
            self._resultat, self.compositeur.resultat_edite(self._resultat)
        )

    def _maj_boutons_versions(self) -> None:
        if not hasattr(self, "compositeur"):
            return
        self.compositeur.resultats.definir_historique(
            self._historique.peut_annuler() or self._edition_en_cours(),
            self._historique.peut_retablir(),
        )

    def _appliquer_version(self, version) -> None:
        if version is None or self._resultat is None:
            return
        self._resultat.paroles = version.paroles
        self._resultat.prompt_style = version.prompt_style
        self._resultat.traduction = version.traduction
        self._resultat.titre_chanson = version.titre_chanson
        projet = self._projet_genere or self.compositeur.lire_projet()
        appliquer_instantane(projet, version.projet)
        self._projet_genere = projet
        self.compositeur.afficher_projet(projet, self.compositeur.brief_texte())
        self._montrer(self._resultat)
        self._maj_boutons_versions()
        self._enregistrer_auto(self._resultat, sur_place=True)

    def _restaurer_version(self, index: int) -> None:
        if self._resultat is None:
            return
        self._memoriser_editions()
        version = self._historique.restaurer(index)
        if version is None:
            return
        self._appliquer_version(version)

    def _appliquer_retouche(self, partiel) -> None:
        if self._resultat is None:
            self.compositeur.definir_banniere("Générez d'abord un prompt.", "erreur")
            return
        self._memoriser_editions()
        cible = (self._retouche or {}).get("cible") or "paroles"
        base = self._resultat
        if cible == "style":
            if partiel.prompt_style:
                base.prompt_style = partiel.prompt_style
        elif cible == "titre":
            if partiel.titre_chanson:
                base.titre_chanson = partiel.titre_chanson
        else:
            base.paroles = partiel.paroles
            base.traduction = partiel.traduction or ""
            if partiel.prompt_style:
                base.prompt_style = partiel.prompt_style
        self._reprendre_choix(base, partiel)
        self._cumuler(base, partiel)
        if cible in ("paroles", "interpretation"):
            projet = self._projet_genere or self.compositeur.lire_projet()
            self._projet_genere = projet
            self.compositeur.afficher_projet(projet, self.compositeur.brief_texte())
        self._montrer(base)
        self._pousser_version("retouche", libelle_version_retouche(self._retouche or {}))
        self._enregistrer_auto(base, sur_place=True)

    def _proposer_retouche(self, retouche) -> None:
        if not isinstance(retouche, dict):
            return
        projet = self.compositeur.lire_projet()
        self._retouche = retouche
        try:
            estime = self._estimer_retouche(projet, self._config_generation())
        except Exception:
            estime = 0.0
        texte = (
            f"Retouche proposée : {libelle_retouche(retouche)}. "
            f"Coût estimé ≈ {formater_cout(estime)}"
        )
        detail = ""
        if retouche.get("structure"):
            detail = decrire_structure_retouche(
                projet.structure,
                retouche.get("structure"),
                projet,
            )
        self.compositeur.assistant.montrer_retouche(retouche, texte, detail)

    def _estimer_retouche(self, projet, config) -> float:
        return self._estimer_etape(projet, config, "retouche")

    def _config_generation(self) -> dict:
        nom = self.compositeur.fournisseur()
        try:
            config = dict(obtenir_fournisseur(nom))
        except KeyError:
            return {}
        surcharge = self.reglages.surcharge(nom)
        for cle in ("prix_prompt", "prix_completion"):
            valeur = surcharge.get(cle)
            if valeur not in (None, ""):
                config[cle] = valeur
        return config

    def _reprendre_choix(self, base, partiel) -> None:
        """Le thème, les styles et le fournisseur enregistrés sont ceux de cette génération."""
        if partiel.theme:
            base.theme = partiel.theme
        if partiel.style_musical:
            base.style_musical = partiel.style_musical
        if partiel.fournisseur:
            base.fournisseur = partiel.fournisseur
        if partiel.modele:
            base.modele = partiel.modele

    def _montrer(self, resultat) -> None:
        projet = self._projet_genere
        langue = projet.langue if projet else "Français"
        montrer = (
            a_besoin_de_traduction(projet)
            if projet is not None
            else (langue or "Français").strip() != "Français"
        )
        self.compositeur.afficher_resultat(resultat, langue, montrer)
        self.compositeur.montrer_resultats()

    def _appliquer_prefill(self, data) -> None:
        usage = None
        if isinstance(data, tuple) and len(data) == 2:
            data, usage = data
        cout = calculer_cout(self._config_actif, usage)
        suffixe = f" Coût : {formater_cout(cout)}." if cout is not None else ""
        if not isinstance(data, dict):
            self.compositeur.definir_banniere(
                "La réponse n'a pas pu être lue. Réessayez." + suffixe, "erreur"
            )
            return
        projet = self.compositeur.lire_projet()
        propre = assainir_parametres(data)
        mention = mention_hors_catalogue_appliquee(projet, propre)
        rapport = RapportPrefill()
        cles_avant = {voix.cle for voix in projet.voix if voix.cle}
        appliquer_parametres_ia(projet, data, rapport)
        self.compositeur.afficher_projet(
            projet,
            self.compositeur.brief_texte(),
            raccorder_souvenir=True,
        )
        ajouts = [libelle_voix(voix) for voix in projet.voix if voix.cle not in cles_avant]
        phrase = "Les champs encore vides ont été complétés. Vos choix déjà remplis sont restés."
        if len(ajouts) == 1:
            phrase += f" Voix ajoutée : {ajouts[0]}."
        elif ajouts:
            phrase += " Voix ajoutées : " + ", ".join(ajouts) + "."
        if rapport.notes:
            phrase += " " + " ".join(rapport.notes) + "."
        self.compositeur.definir_banniere(phrase + mention + suffixe, "ok")

    def _signaler_contradictions(self, projet) -> None:
        """Avertit sans bloquer, et sans appel IA, avant de lancer la génération."""
        notes = avertissements_structure(getattr(projet, "structure", None))
        if notes:
            self.compositeur.definir_banniere("\n".join(notes), "attention")

    def _enregistrer_auto(self, resultat, sur_place: bool = False) -> None:
        projet = self._projet_genere or self.compositeur.lire_projet()
        nouveau_fichier = not (sur_place and self._nom_auto)
        titre = self._choisir_titre_sauvegarde(
            resultat, projet, nouveau_fichier=nouveau_fichier
        )
        versions, curseur = self._arguments_versions()
        dossier = self.dossier / "saved_prompts"
        try:
            if sur_place and self._nom_auto:
                nom = mettre_a_jour_prompt(
                    dossier,
                    self._nom_auto,
                    projet,
                    resultat,
                    titre,
                    versions=versions,
                    version_courante=curseur,
                )
            else:
                nom = sauvegarder_prompt(
                    dossier,
                    projet,
                    resultat,
                    titre,
                    versions=versions,
                    version_courante=curseur,
                )
        except ErreurStockage as erreur:
            self.compositeur.definir_banniere(str(erreur), "erreur")
            return
        resultat.fichier_auto = nom
        self._nom_auto = nom
        self._signature_auto = resultat.signature()
        self._titre_fichier = titre
        self._fixer_photo()
        journaliser(self.dossier, f"Enregistré : {nom}")
        self._lier_morceau(nom, titre)
        self.bibliotheque.rafraichir()
        dossier = self.dossier / "saved_prompts"
        texte = f"Enregistré automatiquement.\nFichier : {nom}\nDossier : {dossier}"
        structure = []
        for note in avertissements_structure(getattr(projet, "structure", None)):
            if note and note not in structure:
                structure.append(note)
        if structure:
            reste = []
            for note in resultat.avertissements or []:
                if note not in structure and note not in reste:
                    reste.append(note)
            texte = "\n".join(structure + reste) + "\n\n" + texte
            genre = "attention"
        elif resultat.avertissements:
            texte = "\n".join(resultat.avertissements) + "\n\n" + texte
            genre = "attention"
        else:
            genre = "ok"
        self.compositeur.definir_banniere(texte, genre)

    def _echouee(self, message: str) -> None:
        journaliser(self.dossier, f"Échec ({self._mode}) : {message}")
        if self._mode == "test":
            self.parametres.definir_message(message, "erreur")
            return
        if self._mode == "assistant":
            self.compositeur.assistant.ajouter_erreur(message)
            return
        self.compositeur.definir_banniere(message, "erreur")

    def _annulee(self) -> None:
        journaliser(self.dossier, f"Annulé ({self._mode})")
        if self._mode == "test":
            self.parametres.definir_message("Test annulé.", "attention")
            return
        if self._mode == "assistant":
            self.compositeur.assistant.ajouter_note(
                "Réponse annulée. L'appel déjà envoyé peut avoir été compté par le fournisseur."
            )
            return
        self.compositeur.definir_banniere(
            "Génération annulée. L'étape déjà envoyée peut avoir été comptée par le fournisseur.",
            "attention",
        )

    def _fin_occupation(self) -> None:
        # terminee, echouee et annulee partent avant finished. Une réponse a donc
        # déjà lu le marqueur. Sans réponse, il ne doit pas coller au tour suivant.
        self._autres_en_cours = False
        self.compositeur.definir_occupe(False)
        self.compositeur.definir_etape("")
        self._rafraichir_cle()
        self.parametres.rafraichir_journal()

    def _onglet_change(self, index: int) -> None:
        self._maj_raccourcis()
        self._sauver_session()
        self.parametres.rafraichir_cles()
        if self.onglets.widget(index) is self.bibliotheque:
            self.bibliotheque.rafraichir()
        if self.onglets.widget(index) is self.couts:
            self.couts.rafraichir()
        if self.onglets.widget(index) is self.parametres:
            self.parametres.montrer_fournisseur(self.compositeur.fournisseur())
            self.parametres.rafraichir_journal()
            self.parametres.rafraichir_images()

    def _prendre_mots_uses(self, texte: str) -> None:
        self.compositeur.mots_uses = texte or ""

    def _charger_bibliotheque(self, nom: str) -> None:
        data = charger_prompt(self.dossier / "saved_prompts", nom)
        if not isinstance(data, dict):
            self.bibliotheque.definir_message("Cette chanson est introuvable.", "erreur")
            return
        projet = projet_depuis_enregistrement(data)
        resultat = resultat_depuis_enregistrement(data)
        resultat.fichier_auto = nom
        self._resultat = resultat
        self._projet_genere = projet
        self._nom_auto = nom
        self._signature_auto = resultat.signature()
        self.compositeur.afficher_projet(projet)
        self.compositeur.afficher_resultat(
            resultat,
            projet.langue or "Français",
            a_besoin_de_traduction(projet),
        )
        self._titre_fichier = str(data.get("titre") or "")
        self.compositeur.resultats.titre_sauvegarde.setText(self._titre_fichier)
        self._historique = historique_depuis(data.get("versions"), data.get("version_courante"))
        self._maj_boutons_versions()
        self._noter_titre_automatique(self._titre_fichier, str(data.get("titre_chanson") or ""))
        self._fixer_photo()
        self._aligner_fournisseurs()
        self.compositeur.montrer_resultats()
        self.onglets.setCurrentWidget(self.compositeur)
        self.compositeur.definir_banniere(
            f"Chanson chargée : {data.get('titre') or nom}",
            "ok",
        )

    def _bibliotheque_modifiee(self, nom: str) -> None:
        if self._nom_auto != nom or self._resultat is None:
            return
        data = charger_prompt(self.dossier / "saved_prompts", nom)
        if not isinstance(data, dict):
            return
        self._reporter_titre_fichier(str(data.get("titre") or ""))
        self._reporter_si_inchange("paroles", data.get("paroles") or "", self.compositeur.resultats.paroles)
        self._reporter_si_inchange("prompt_style", data.get("prompt_style") or "", self.compositeur.resultats.style)
        self._reporter_si_inchange(
            "traduction",
            data.get("traduction") or "",
            self.compositeur.resultats.traduction,
        )
        titre = data.get("titre_chanson") or ""
        if self.compositeur.resultats.titre.text() == (self._resultat.titre_chanson or ""):
            self._resultat.titre_chanson = titre
            self.compositeur.resultats.titre.setText(titre)
            self._aligner_photo("titre_chanson")
        self._signature_auto = self._resultat.signature()

    def _reporter_titre_fichier(self, titre: str) -> None:
        """Un renommage dans la bibliothèque suit, sauf si le champ a été retouché."""
        champ = self.compositeur.resultats.titre_sauvegarde.text()
        if champ.strip() == (self._titre_fichier or "").strip():
            self.compositeur.resultats.titre_sauvegarde.setText(titre)
            chanson = ""
            if self._resultat is not None:
                chanson = self._resultat.titre_chanson or ""
            self._noter_titre_automatique(titre, chanson)
            self._aligner_photo("titre_sauvegarde")
        self._titre_fichier = titre

    def _reporter_si_inchange(self, attribut: str, valeur: str, zone) -> None:
        actuel = zone.toPlainText()
        if actuel != (getattr(self._resultat, attribut) or ""):
            return
        setattr(self._resultat, attribut, valeur)
        zone.setPlainText(valeur)
        self._aligner_photo(attribut)

    def _bibliotheque_supprimee(self, nom: str) -> None:
        if self._nom_auto == nom:
            self._nom_auto = None
            self._signature_auto = None

    def _apres_import(self) -> None:
        self.compositeur.structure.recharger_noms()
        self.parametres.rafraichir_journal()

    def _occupe(self) -> bool:
        return self._tache is not None and self._tache.isRunning()

    def _rafraichir_cle(self) -> None:
        nom = self.compositeur.fournisseur()
        try:
            config = obtenir_fournisseur(nom)
        except KeyError:
            self.compositeur.definir_cle(False)
            return
        self.compositeur.definir_cle(bool(resoudre_cle(config["env"], coffre=self.coffre)))

    def _restaurer(self) -> None:
        geo = self.reglages.geometrie()
        try:
            if geo.get("largeur") and geo.get("hauteur"):
                self.resize(int(geo["largeur"]), int(geo["hauteur"]))
            if geo.get("x") is not None and geo.get("y") is not None:
                self.move(int(geo["x"]), int(geo["y"]))
            self._ramener_a_l_ecran()
        except (TypeError, ValueError):
            pass
        ratio = self.reglages.ratio_gauche()
        if ratio is not None:
            self.compositeur.definir_ratio_gauche(ratio)
        charge = self.reglages.charger_projet()
        if charge:
            projet, brief = charge
            self.compositeur.afficher_projet(projet, brief)
        self.compositeur.assistant.definir_fournisseur(self.reglages.fournisseur_assistant())
        self.compositeur.assistant.definir_questions_avant_ecrire(
            self.reglages.questions_avant_ecrire()
        )
        self.compositeur.plafond.setText(self._texte_plafond(self.reglages.plafond_morceau()))
        self._rouvrir_discussion()
        self._aligner_fournisseurs()

    def _sauver_session(self) -> None:
        try:
            self.reglages.definir_projet(self.compositeur.lire_projet(), self.compositeur.brief_texte())
            self.reglages.definir_fournisseur_assistant(self.compositeur.assistant.fournisseur())
            self.reglages.definir_questions_avant_ecrire(
                self.compositeur.assistant.questions_avant_ecrire()
            )
            self.reglages.definir_plafond_morceau(self.compositeur.plafond.text())
            geo = self.geometry()
            self.reglages.definir_geometrie(geo.x(), geo.y(), geo.width(), geo.height())
            self.reglages.definir_ratio_gauche(self.compositeur.ratio_gauche())
            self.reglages.enregistrer()
        except OSError:
            pass

    def _raccourci_generer(self) -> None:
        zone = self.compositeur.assistant.zone_saisie
        saisie = zone.saisie
        focus = QApplication.focusWidget()
        if focus is saisie or saisie.isAncestorOf(focus or saisie):
            zone.declencher()
            return
        self.generer()

    def _ouvrir_parametres_assistant(self) -> None:
        self.onglets.setCurrentWidget(self.parametres)
        self.parametres.montrer_fournisseur(self.compositeur.assistant.fournisseur())

    def _dossier_conversations(self):
        return self.dossier / "conversations"

    def _assurer_discussion(self) -> str:
        if self._discussion:
            return self._discussion
        nom, _data = nouvelle_conversation(
            self._dossier_conversations(),
            self.compositeur.assistant.fournisseur(),
        )
        self._discussion = nom
        return nom

    def _rouvrir_discussion(self) -> None:
        trouvee = derniere_conversation(self._dossier_conversations())
        if not trouvee:
            self._discussion = None
            return
        nom, data = trouvee
        self._discussion = nom
        self.compositeur.assistant.afficher_discussion(data)
        dernier = None
        for message in (data.get("messages") or []) if isinstance(data, dict) else []:
            if isinstance(message, dict) and message.get("role") == "assistant" and message.get("json_brut"):
                dernier = message
        if not dernier:
            return
        reponse = lire_reponse_assistant(dernier.get("json_brut"))
        if reponse.proposition:
            self.compositeur.assistant.montrer_carte(
                comparer(self.compositeur.lire_projet(), reponse.proposition)
            )
        self._proposer_retouche(reponse.retouche)

    def _montrer_reponse_assistant(self, resultat) -> None:
        extra = bool(self._autres_en_cours)
        self._autres_en_cours = False
        self.compositeur.assistant.ajouter_reponse(resultat, tour_supplementaire=extra)
        brut = ""
        historique = self.compositeur.assistant.historique()
        if historique:
            brut = historique[-1].get("json_brut") or ""
        message = {
            "role": "assistant",
            "texte": resultat.reponse.message,
            "json_brut": brut,
            "cout_usd": resultat.cout_usd,
            "usage": resultat.usage,
        }
        if extra:
            message["tour_supplementaire"] = True
        try:
            discussion = ajouter_message(
                self._dossier_conversations(),
                self._discussion,
                message,
            )
        except ErreurStockage as erreur:
            self.compositeur.definir_banniere(str(erreur), "erreur")
        else:
            self._marquer_message_assistant(discussion)
        if resultat.reponse.proposition:
            self.compositeur.assistant.montrer_carte(
                comparer(self.compositeur.lire_projet(), resultat.reponse.proposition)
            )
        self._proposer_retouche(resultat.reponse.retouche)

    def _plafond_refuse(self, projet, mode: str, config: dict) -> bool:
        plafond = lire_plafond(self.compositeur.plafond.text())
        if plafond is None:
            return False
        estime = self._estimer_etape(projet, config, mode)
        deja = self._resultat.cout_usd if self._resultat is not None else None
        total = ajouter_couts(deja, estime)
        if total is None or total <= plafond:
            return False
        texte = (
            f"Cette étape est estimée à ≈ {formater_cout(estime)}, "
            f"le total du morceau passerait à ≈ {formater_cout(total)}, "
            f"au-dessus de ton plafond de {formater_cout(plafond)}. Continuer ?"
        )
        return not confirmer(self, "Plafond de coût", texte, "Continuer", "Annuler")

    def _estimer_etape(self, projet, config, mode: str) -> float:
        paroles = self._resultat.paroles if self._resultat is not None else ""
        style = self._resultat.prompt_style if self._resultat is not None else ""
        return estimer_etape(
            projet,
            config,
            mode,
            retouche=self._retouche,
            paroles=paroles,
            style=style,
        )

    def _reprendre_couts(self) -> None:
        try:
            reprendre_historique(self.dossier)
        except Exception:
            journaliser(self.dossier, "Reprise des coûts impossible.")

    def _titre_connu(self) -> str:
        if self._resultat is not None:
            titre = (getattr(self._resultat, "titre_chanson", "") or "").strip()
            if titre:
                return titre
        return (self._titre_fichier or "").strip()

    def _lier_morceau(self, nom: str, titre: str) -> None:
        journal = self._journal_morceau
        if journal is None:
            return
        try:
            ecrit = journal.lier(nom, titre or "")
        except Exception:
            ecrit = False
        if ecrit:
            return
        journaliser(self.dossier, "Journal des coûts : liaison impossible.")
        self._ancrer_generation(nom, journal)

    def _ancrer_generation(self, nom: str, journal) -> None:
        """La liaison n'est pas au journal : le fichier porte l'id, pour la reprise."""
        identifiant = str(getattr(journal, "id_generation", "") or "").strip()
        if not nom or not identifiant:
            return
        dossier = self.dossier / "saved_prompts"
        data = charger_prompt(dossier, nom)
        if not isinstance(data, dict):
            return
        if str(data.get("id_generation") or "").strip() == identifiant:
            return
        data["id_generation"] = identifiant
        try:
            ecrire_prompt(dossier, nom, data)
        except Exception:
            journaliser(self.dossier, "Journal des coûts : ancrage impossible.")

    def _marquer_message_assistant(self, data) -> None:
        journal = self._journal
        if journal is None or not self._discussion or not isinstance(data, dict):
            return
        messages = data.get("messages")
        if not isinstance(messages, list) or not messages:
            return
        try:
            journal.marquer_message(self._discussion, len(messages) - 1)
        except Exception:
            journaliser(self.dossier, "Journal des coûts : liaison impossible.")

    def _prix_sortie(self, nom: str) -> float:
        try:
            config = obtenir_fournisseur(nom)
        except KeyError:
            return 0.0
        surcharge = self.reglages.surcharge(nom)
        valeur = surcharge.get("prix_completion")
        if valeur not in (None, ""):
            try:
                return float(valeur)
            except (TypeError, ValueError):
                pass
        try:
            return float(config.get("prix_completion") or 0)
        except (TypeError, ValueError):
            return 0.0

    def _est_nettement_plus_cher(self, nom: str) -> bool:
        reference = self._prix_sortie("DeepSeek")
        if reference <= 0:
            return False
        return self._prix_sortie(nom) >= reference * 3

    def _garder_fournisseur(self, nom: str, canal: str) -> bool:
        ancien = self._dernier_assistant if canal == "assistant" else self._dernier_generation
        if nom == ancien or not self._est_nettement_plus_cher(nom):
            return True
        if self.reglages.masquer_avertissement_cout() or nom in self._cout_accepte:
            return True
        if not self._demander_fournisseur_cher(nom):
            return False
        self._cout_accepte.add(nom)
        return True

    def _demander_fournisseur_cher(self, nom: str) -> bool:
        if nom == "xAI":
            texte = (
                "xAI donne souvent un résultat plus riche, mais coûte nettement plus cher "
                "que DeepSeek (raisonnement compté en sortie). Continuer ?"
            )
        else:
            texte = f"{nom} coûte nettement plus cher que DeepSeek. Continuer ?"
        boite = QMessageBox(self)
        boite.setIcon(QMessageBox.Icon.Question)
        boite.setWindowTitle("Coût")
        boite.setText(texte)
        case = QCheckBox("Ne plus me demander")
        boite.setCheckBox(case)
        oui = boite.addButton("Continuer", QMessageBox.ButtonRole.YesRole)
        non = boite.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        boite.setDefaultButton(non)
        boite.setEscapeButton(non)
        boite.exec()
        if boite.clickedButton() is not oui:
            return False
        if case.isChecked():
            self.reglages.definir_masquer_avertissement_cout(True)
            try:
                self.reglages.enregistrer()
            except OSError:
                pass
        return True

    def _sur_fournisseur_assistant(self, nom: str) -> None:
        if not self._garder_fournisseur(nom, "assistant"):
            self.compositeur.assistant.definir_fournisseur(self._dernier_assistant)
            return
        self._dernier_assistant = self.compositeur.assistant.fournisseur()
        self.reglages.definir_fournisseur_assistant(self._dernier_assistant)
        try:
            self.reglages.enregistrer()
        except OSError:
            pass

    def _sur_fournisseur_generation(self, nom: str) -> None:
        if not self._garder_fournisseur(nom, "generation"):
            combo = self.compositeur.combo_fournisseur
            combo.blockSignals(True)
            index = combo.findText(self._dernier_generation)
            if index >= 0:
                combo.setCurrentIndex(index)
            combo.blockSignals(False)
            self.compositeur._maj_note_fournisseur()
            return
        self._dernier_generation = self.compositeur.fournisseur()

    def _aligner_fournisseurs(self) -> None:
        self._dernier_assistant = self.compositeur.assistant.fournisseur()
        self._dernier_generation = self.compositeur.fournisseur()

    def _texte_plafond(self, valeur) -> str:
        if valeur is None:
            return ""
        texte = f"{float(valeur):.8f}".rstrip("0").rstrip(".")
        return texte or "0"

    def _oublier_resultat(self) -> None:
        self._resultat = None
        self._projet_genere = None
        self._nom_auto = None
        self._signature_auto = None
        self._titre_sauvegarde_auto = ""
        self._titre_fichier = ""
        self._photo = None
        self._photo_reglages = None
        self._historique = HistoriqueVersions()
        self._retouche = None
        self._maj_boutons_versions()

    def _maj_raccourcis(self) -> None:
        actif = self.onglets.currentWidget() is self.compositeur
        for raccourci in self._raccourcis:
            raccourci.setEnabled(actif)

    def _photo_ecran(self) -> tuple:
        resultats = self.compositeur.resultats
        return (
            resultats.paroles.toPlainText(),
            resultats.style.toPlainText(),
            resultats.traduction.toPlainText(),
            resultats.titre.text().strip(),
            resultats.titre_sauvegarde.text().strip(),
        )

    def _empreinte_courante(self) -> tuple:
        projet = self.compositeur.lire_projet()
        return (
            projet.theme,
            tuple(projet.styles),
            tuple(projet.instruments),
            tuple(projet.voix_types),
            tuple(projet.voix_timbres),
            projet.tempo_bpm,
            projet.tempo_min,
            projet.tempo_max,
            projet.utiliser_fourchette_tempo,
            projet.tonalite,
            projet.tonalite_libre,
            projet.mode_musical,
            projet.signature_rythmique,
            tuple(tuple(section.vers_dict().items()) for section in projet.structure),
            projet.langue,
            projet.langue_personnalisee,
            projet.longueur,
            projet.exclude,
            round(float(projet.temperature), 4),
            projet.instrumental,
            projet.voix_sans_paroles,
            projet.enrichir_paroles_style,
            projet.references_artistes,
            projet.fournisseur,
            projet.generer_titre,
            projet.audace,
        )

    def _montrer_structure_generee(self) -> None:
        """Affiche la forme retenue : celle de l'utilisateur, ou celle lue dans la réponse."""
        projet = self._projet_genere
        if projet is None:
            return
        self.compositeur.structure.definir(projet.structure)

    def _fixer_photo(self) -> None:
        self._photo = self._photo_ecran()
        self._photo_reglages = self._empreinte_courante()

    def _aligner_photo(self, champ: str) -> None:
        if self._photo is None:
            return
        index = {
            "paroles": 0,
            "prompt_style": 1,
            "traduction": 2,
            "titre_chanson": 3,
            "titre_sauvegarde": 4,
        }[champ]
        photo = list(self._photo)
        photo[index] = self._photo_ecran()[index]
        self._photo = tuple(photo)

    def _retouches_non_enregistrees(self) -> bool:
        if self._resultat is None:
            return False
        actuel = self._photo_ecran()
        if self._photo is None:
            return any(actuel)
        if actuel != self._photo:
            return True
        return self._empreinte_courante() != self._photo_reglages

    def _ramener_a_l_ecran(self) -> None:
        application = QApplication.instance()
        if application is None:
            return
        zones = []
        for ecran in application.screens():
            zone = ecran.availableGeometry()
            zones.append((zone.x(), zone.y(), zone.width(), zone.height()))
        cadre = self.frameGeometry()
        coin = coin_visible(cadre.x(), cadre.y(), cadre.width(), cadre.height(), zones)
        if coin is not None:
            self.move(coin[0], coin[1])

    def _suivre_titre_chanson(self, resultat) -> None:
        """Le nom automatique suit le titre de la chanson, tant qu'il n'a pas été personnalisé."""
        champ = self.compositeur.resultats.titre_sauvegarde.text().strip()
        chanson = titre_pour_sauvegarde("", resultat.titre_chanson or "")
        if not (resultat.titre_chanson or "").strip():
            return
        if champ and champ != self._titre_sauvegarde_auto and not champ.startswith("Auto - "):
            return
        if champ != chanson:
            self.compositeur.resultats.titre_sauvegarde.setText(chanson)
        self._titre_sauvegarde_auto = chanson

    def _choisir_titre_sauvegarde(self, resultat, projet, *, nouveau_fichier: bool = True) -> str:
        self._suivre_titre_chanson(resultat)
        champ = self.compositeur.resultats.titre_sauvegarde.text().strip()
        if nouveau_fichier and (not champ or champ.startswith("Auto - ")):
            titre = construire_titre_auto(resultat.theme or projet.theme)
            self.compositeur.resultats.titre_sauvegarde.setText(titre)
            self._titre_sauvegarde_auto = titre
            return titre
        if champ:
            return champ
        titre = construire_titre_auto(resultat.theme or projet.theme)
        self.compositeur.resultats.titre_sauvegarde.setText(titre)
        self._titre_sauvegarde_auto = titre
        return titre

    def _noter_titre_automatique(self, titre: str, titre_chanson: str) -> None:
        titre = (titre or "").strip()
        chanson = titre_pour_sauvegarde("", titre_chanson or "")
        if titre and (titre == chanson or titre.startswith("Auto - ")):
            self._titre_sauvegarde_auto = titre
        else:
            self._titre_sauvegarde_auto = ""
