"""La fenêtre s'ouvre sans écran et sans appel réseau."""

import time

import pytest

from suno_prompt.providers.secrets import CoffreMemoire
from suno_prompt.providers.transport import ReponseBrute


class TransportMemoire:
    def __init__(self):
        self.requetes = []
        self.textes = []

    def preparer(self, texte):
        self.textes.append(texte)
        return self

    def envoyer(self, requete):
        self.requetes.append(requete)
        texte = self.textes.pop(0) if self.textes else "reponse"
        return ReponseBrute(
            texte=texte,
            prompt_tokens=1000,
            completion_tokens=500,
            total_tokens=1500,
            finish_reason="stop",
            usage_present=True,
        )


def _attendre(application, predicat, delai=5):
    from PySide6.QtCore import QElapsedTimer

    horloge = QElapsedTimer()
    horloge.start()
    while horloge.elapsed() < delai * 1000:
        application.processEvents()
        if predicat():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _relacher(etiquette) -> None:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    evenement = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        QPointF(2, 2),
        QPointF(2, 2),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    etiquette.mouseReleaseEvent(evenement)


def _repondre_message(texte_bouton: str, vu: list | None = None) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    def agir():
        candidats = []
        actif = QApplication.activeModalWidget()
        if isinstance(actif, QMessageBox):
            candidats.append(actif)
        candidats.extend(
            widget for widget in QApplication.topLevelWidgets() if isinstance(widget, QMessageBox)
        )
        for widget in candidats:
            for bouton in widget.buttons():
                if bouton.text() == texte_bouton:
                    if vu is not None:
                        vu.append(texte_bouton)
                    bouton.click()
                    return

    QTimer.singleShot(0, agir)


def _fenetre(qapp, tmp_path, transport):
    from suno_prompt.ui.fenetre import FenetrePrincipale

    coffre = CoffreMemoire()
    coffre.ecrire("DEEPSEEK_API_KEY", "secret-test")
    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=coffre, transport=transport)
    fenetre.show()
    qapp.processEvents()
    return fenetre


def test_validation_puis_generation_puis_memoire(qapp, tmp_path):
    transport = TransportMemoire().preparer("hardstyle, night").preparer("[Verse]\nbonjour")
    fenetre = _fenetre(qapp, tmp_path, transport)

    fenetre.compositeur.onglets_forme.setCurrentIndex(4)
    fenetre.generer()
    qapp.processEvents()
    assert transport.requetes == []
    assert "thème" in fenetre.compositeur.banniere.text()
    assert "style" in fenetre.compositeur.banniere.text()
    assert "secret" not in fenetre.compositeur.banniere.text()
    assert fenetre.compositeur.onglets_forme.tabText(
        fenetre.compositeur.onglets_forme.currentIndex()
    ) == "Thème"

    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.onglets_forme.setCurrentIndex(4)
    fenetre.generer()
    qapp.processEvents()
    assert transport.requetes == []
    assert "style" in fenetre.compositeur.banniere.text()
    assert fenetre.compositeur.onglets_forme.tabText(
        fenetre.compositeur.onglets_forme.currentIndex()
    ) == "Style"
    fenetre.compositeur.styles.definir(["Hardstyle"])
    assert "Hardstyle" in fenetre.compositeur.lire_projet().styles
    fenetre.generer()
    assert _attendre(qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text())
    fenetre.compositeur.pages.setCurrentIndex(1)
    fenetre.compositeur.montrer_resultats()
    assert fenetre.compositeur.pages.currentIndex() == 0
    fenetre.compositeur.resultats._copier("abc", "Paroles")
    assert qapp.clipboard().text() == "abc"
    assert "Enregistré automatiquement" in fenetre.compositeur.banniere.text()
    assert "copié" in fenetre.compositeur.note_copie.text()
    fenetre.onglets.setCurrentWidget(fenetre.parametres)
    qapp.processEvents()
    assert all(not raccourci.isEnabled() for raccourci in fenetre._raccourcis)
    fenetre.onglets.setCurrentWidget(fenetre.compositeur)
    qapp.processEvents()
    assert all(raccourci.isEnabled() for raccourci in fenetre._raccourcis)
    assert fenetre.compositeur.cle.text() == "Clé présente"
    _relacher(fenetre.compositeur.cle)
    qapp.processEvents()
    assert fenetre.onglets.currentWidget() is fenetre.compositeur
    fenetre.compositeur.definir_cle(False)
    _relacher(fenetre.compositeur.cle)
    qapp.processEvents()
    assert fenetre.onglets.currentWidget() is fenetre.parametres
    fenetre.compositeur.definir_cle(True)
    fenetre.onglets.setCurrentWidget(fenetre.compositeur)
    qapp.processEvents()
    assert all(raccourci.isEnabled() for raccourci in fenetre._raccourcis)
    assert fenetre.compositeur.resultats.paroles.toPlainText() == "[Verse]\nbonjour"
    assert fenetre.compositeur.resultats.style.toPlainText() == "hardstyle, night"
    assert len(transport.requetes) == 2
    assert list((tmp_path / "saved_prompts").glob("*.json"))

    fenetre.compositeur.resultats.style.setPlainText("a" * 1001)
    assert fenetre.compositeur.resultats.etat_compteur() == "depasse"
    fenetre.compositeur.resultats.style.setPlainText("a" * 10)
    assert fenetre.compositeur.resultats.etat_compteur() == "ok"
    fenetre.compositeur.resultats.style.setPlainText("hardstyle, night")

    assert "#1c3d2e" in qapp.styleSheet()
    fenetre.appliquer_theme_visuel("clair")
    assert "#f4f1eb" in qapp.styleSheet()
    assert "#e5f6ec" in qapp.styleSheet()
    assert "#1c3d2e" not in qapp.styleSheet()
    fenetre.compositeur.resultats.titre_sauvegarde.setText("Ma nuit")
    fenetre.enregistrer()
    assert "Enregistré" in fenetre.compositeur.banniere.text()
    assert len(list((tmp_path / "saved_prompts").glob("*.json"))) == 1

    import json

    fenetre.compositeur.resultats.paroles.setPlainText("[Verse]\nretouche non sauvée")
    boites = []
    _repondre_message("Fermer sans enregistrer", boites)
    fenetre.close()
    qapp.processEvents()
    assert boites == ["Fermer sans enregistrer"]
    fichiers = list((tmp_path / "saved_prompts").glob("*.json"))
    assert len(fichiers) == 1
    assert json.loads(fichiers[0].read_text(encoding="utf-8"))["paroles"] == "[Verse]\nbonjour"

    suivante = _fenetre(qapp, tmp_path, TransportMemoire())
    assert suivante.compositeur.champ_theme.toPlainText() == "une nuit d'été"
    assert "Hardstyle" in suivante.compositeur.styles.valeurs()
    assert suivante.reglages.theme_visuel() == "clair"
    suivante.compositeur.actualiser_apercu()
    assert "une nuit d'été" in suivante.compositeur.zone_apercu.toPlainText()

    from PySide6.QtWidgets import QGroupBox, QPushButton

    suivante.compositeur.styles.definir(["Pop"])
    boites = []
    for groupe in suivante.findChildren(QGroupBox):
        if groupe.title() == "Styles":
            for bouton in groupe.findChildren(QPushButton):
                if bouton.text() == "Réinitialiser":
                    _repondre_message("Effacer", boites)
                    bouton.click()
    assert boites == ["Effacer"]
    assert suivante.compositeur.styles.valeurs() == []
    suivante.compositeur.temperature.setValue(150)
    assert suivante.compositeur.label_temperature.text() == "1.50"
    suivante.compositeur.resultats._copier("abc", "Test")
    assert qapp.clipboard().text() == "abc"
    suivante.compositeur.vider()
    suivante.compositeur.bouton_prefill.click()
    qapp.processEvents()
    assert "thème" in suivante.compositeur.banniere.text()
    suivante.close()
    qapp.processEvents()


def test_regenerer_le_style_enregistre_les_styles_choisis(qapp, tmp_path):
    import json

    transport = (
        TransportMemoire()
        .preparer("folk, acoustic")
        .preparer("[Verse]\nnoel")
        .preparer("indie rock, pop")
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    dossier = tmp_path / "saved_prompts"
    fenetre.compositeur.champ_theme.setPlainText("une chanson de noel")
    fenetre.compositeur.styles.definir(["Folk", "Acoustique"])
    styles_depart = fenetre.compositeur.lire_projet().style_musical()
    fenetre.generer()
    assert _attendre(qapp, lambda: fenetre.compositeur.bouton_style.isEnabled())
    assert len(list(dossier.glob("*.json"))) == 1

    fenetre.compositeur.styles.definir(["Indie rock", "Pop"])
    styles = fenetre.compositeur.lire_projet().style_musical()
    fenetre.compositeur.bouton_style.click()
    assert _attendre(qapp, lambda: len(list(dossier.glob("*.json"))) == 2)

    fichiers = sorted(dossier.glob("*.json"), key=lambda chemin: chemin.stat().st_mtime)
    premier = json.loads(fichiers[0].read_text(encoding="utf-8"))
    second = json.loads(fichiers[1].read_text(encoding="utf-8"))
    assert premier["style_musical"] == styles_depart
    assert "Folk" in premier["style_musical"] and "Acoustique" in premier["style_musical"]
    assert premier["prompt_style"] == "folk, acoustic"
    assert second["style_musical"] == styles
    assert "Indie rock" in second["style_musical"]
    assert "Pop" in second["style_musical"]
    assert second["prompt_style"] == "indie rock, pop"
    assert second["paroles"] == premier["paroles"]
    assert fenetre.compositeur.resultats.style.toPlainText() == "indie rock, pop"
    fenetre.close()
    qapp.processEvents()


def test_le_titre_genere_nomme_la_sauvegarde_et_les_retouches_restent(qapp, tmp_path):
    import json

    transport = (
        TransportMemoire()
        .preparer("folk, acoustic")
        .preparer("[Verse]\nnoel")
        .preparer("Nuit salée")
        .preparer("indie rock, pop")
        .preparer("dream pop, night")
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    dossier = tmp_path / "saved_prompts"
    fenetre.compositeur.champ_theme.setPlainText("une chanson de noel")
    fenetre.compositeur.styles.definir(["Folk"])
    fenetre.compositeur.generer_titre.setChecked(True)
    fenetre.generer()
    assert _attendre(qapp, lambda: fenetre.compositeur.bouton_style.isEnabled())

    fichiers = sorted(dossier.glob("*.json"), key=lambda chemin: chemin.stat().st_mtime)
    premier = json.loads(fichiers[-1].read_text(encoding="utf-8"))
    assert premier["titre"] == "Nuit salée"
    assert premier["titre_chanson"] == "Nuit salée"
    assert fenetre.compositeur.resultats.titre_sauvegarde.text() == "Nuit salée"

    fenetre.compositeur.resultats.paroles.setPlainText("[Verse]\nparoles retouchées")
    fenetre.compositeur.bouton_style.click()
    assert _attendre(
        qapp,
        lambda: fenetre.compositeur.bouton_style.isEnabled() and len(list(dossier.glob("*.json"))) == 2,
    )
    fichiers = sorted(dossier.glob("*.json"), key=lambda chemin: chemin.stat().st_mtime)
    second = json.loads(fichiers[-1].read_text(encoding="utf-8"))
    assert second["prompt_style"] == "indie rock, pop"
    assert second["paroles"] == "[Verse]\nparoles retouchées"
    assert second["titre"] == "Nuit salée"
    assert second["titre_chanson"] == "Nuit salée"

    fenetre.compositeur.resultats.titre.setText("Aube")
    fenetre.compositeur.bouton_style.click()
    assert _attendre(
        qapp,
        lambda: fenetre.compositeur.bouton_style.isEnabled() and len(list(dossier.glob("*.json"))) == 3,
    )
    fichiers = sorted(dossier.glob("*.json"), key=lambda chemin: chemin.stat().st_mtime)
    troisieme = json.loads(fichiers[-1].read_text(encoding="utf-8"))
    assert troisieme["titre"] == "Aube"
    assert troisieme["titre_chanson"] == "Aube"
    assert troisieme["prompt_style"] == "dream pop, night"
    assert troisieme["paroles"] == "[Verse]\nparoles retouchées"
    fenetre.close()
    qapp.processEvents()


def test_coin_visible_laisse_une_fenetre_deja_a_l_ecran():
    from suno_prompt.ui.fenetre import coin_visible

    ecran = [(0, 0, 800, 600)]
    assert coin_visible(10, 10, 100, 100, ecran) is None
    assert coin_visible(0, 0, 2000, 2000, ecran) is None
    assert coin_visible(-2000, -2000, 100, 100, ecran) == (40, 40)
    assert coin_visible(0, 0, 0, 100, ecran) is None
    assert coin_visible(10, 10, 100, 100, []) is None


def test_regenerer_additionne_les_couts_deja_chiffres(qapp, tmp_path):
    from suno_prompt.core.modeles import ResultatGeneration

    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre._resultat = ResultatGeneration(
        paroles="[Verse]\nbonjour",
        prompt_style="ancien",
        theme="une nuit d'été",
        style_musical="Hardstyle",
        usage={"prompt_tokens": 1_000_000, "completion_tokens": 0, "total_tokens": 1_000_000},
        cout_usd=0.66,
        fournisseur="DeepSeek",
        modele="deepseek-v4-pro",
    )
    fenetre.compositeur.resultats.paroles.setPlainText("[Verse]\nbonjour")
    fenetre.compositeur.resultats.style.setPlainText("ancien")
    fenetre._projet_genere = fenetre.compositeur.lire_projet()
    fenetre._config_actif = {"prix_prompt": 10, "prix_completion": 10}
    partiel = ResultatGeneration(
        prompt_style="nouveau style",
        theme="une nuit d'été",
        style_musical="Hardstyle",
        usage={"prompt_tokens": 1000, "completion_tokens": 0, "total_tokens": 1000},
        cout_usd=0.01,
        fournisseur="Groq",
        modele="autre",
    )
    fenetre._fusionner_style(partiel)
    assert fenetre._resultat.cout_usd == pytest.approx(0.67)
    assert fenetre._resultat.usage["prompt_tokens"] == 1_001_000
    assert fenetre._resultat.fournisseur == "Groq"
    assert "Enregistré automatiquement" in fenetre.compositeur.banniere.text()
    fenetre.close()
    qapp.processEvents()


def test_parametres_tiennent_dans_la_fenetre(qapp, tmp_path):
    from PySide6.QtWidgets import QGroupBox, QScrollArea

    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    fenetre.resize(960, 640)
    fenetre.onglets.setCurrentWidget(fenetre.parametres)
    qapp.processEvents()
    zones = fenetre.parametres.findChildren(QScrollArea)
    assert len(zones) == 1
    for nom in ("DeepSeek", "xAI"):
        fenetre.parametres.montrer_fournisseur(nom)
        qapp.processEvents()
        groupe_mots = next(
            groupe
            for groupe in fenetre.parametres.findChildren(QGroupBox)
            if groupe.title() == "Mots usés"
        )
        assert zones[0].verticalScrollBar().maximum() < groupe_mots.height()
        assert fenetre.parametres.mots_uses.mapTo(
            zones[0].widget(), fenetre.parametres.mots_uses.rect().topLeft()
        ).y() < zones[0].viewport().height()
        assert fenetre.parametres._cartes[nom]["page"].isVisible()
        assert fenetre.parametres.journal.height() >= 60
    visibles = [
        nom
        for nom, carte in fenetre.parametres._cartes.items()
        if carte["page"].isVisible()
    ]
    assert visibles == ["xAI"]
    fenetre.close()
    qapp.processEvents()


def test_prix_illisible_ouvre_quand_meme_la_fenetre(qapp, tmp_path):
    import json

    (tmp_path / "reglages.json").write_text(
        json.dumps(
            {
                "fournisseurs": {
                    "DeepSeek": {
                        "modele": "deepseek-v4-pro",
                        "prix_prompt": "abc",
                        "prix_completion": "xyz",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    carte = fenetre.parametres._cartes["DeepSeek"]
    assert carte["prix_prompt"].value() == pytest.approx(0.66)
    assert carte["prix_completion"].value() == pytest.approx(1.98)
    fenetre.close()
    qapp.processEvents()


def test_structure_vide_est_inscrite_et_les_reglages_suivent(qapp, tmp_path):
    import json

    transport = TransportMemoire().preparer("style, night").preparer("[Verse]\nbonjour")
    fenetre = _fenetre(qapp, tmp_path, transport)
    assert fenetre.compositeur.structure.sections() == []
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Pop"])
    fenetre.generer()
    assert _attendre(qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text())
    assert [section.nom for section in fenetre.compositeur.structure.sections()] == ["Verse"]
    fichier = next((tmp_path / "saved_prompts").glob("*.json"))
    data = json.loads(fichier.read_text(encoding="utf-8"))
    assert [item["nom"] for item in data["structure"]] == ["Verse"]
    assert data["instruments"] == []
    assert data["tempo_bpm"] == 0

    fenetre.compositeur.instruments.definir(["Piano"])
    fenetre.compositeur.bpm.setValue(110)
    boites = []
    _repondre_message("Enregistrer", boites)
    fenetre.close()
    qapp.processEvents()
    assert boites == ["Enregistrer"]
    assert len(list((tmp_path / "saved_prompts").glob("*.json"))) == 1
    relu = json.loads(fichier.read_text(encoding="utf-8"))
    assert relu["instruments"] == ["Piano"]
    assert relu["tempo_bpm"] == 110
    assert [item["nom"] for item in relu["structure"]] == ["Verse"]
    assert relu["paroles"] == "[Verse]\nbonjour"


def test_tache_livre_le_resultat_deja_paye(qapp):
    from suno_prompt.providers.erreurs import Annulation
    from suno_prompt.workers.tache import TacheGeneration

    def lancer(action, arret=False):
        recu = {}
        tache = TacheGeneration(action)
        tache.terminee.connect(lambda valeur: recu.setdefault("ok", valeur))
        tache.annulee.connect(lambda: recu.setdefault("annule", True))
        tache.echouee.connect(lambda message: recu.setdefault("erreur", message))
        if arret:
            tache.demander_arret()
        tache.start()
        assert _attendre(qapp, lambda: bool(recu))
        assert tache.wait(2000)
        return recu

    assert lancer(lambda etape, annule: "pret", arret=True) == {"ok": "pret"}

    def annule(_etape, _annule):
        raise Annulation()

    assert lancer(annule) == {"annule": True}

    def boom(_etape, _annule):
        raise RuntimeError("secret")

    assert lancer(boom, arret=True) == {"annule": True}
    erreur = lancer(boom)["erreur"]
    assert "RuntimeError" in erreur
    assert "secret" not in erreur


def test_prefill_affiche_son_cout(qapp, tmp_path):
    from suno_prompt.core.catalogues import obtenir_fournisseur
    from suno_prompt.core.cout import calculer_cout
    from suno_prompt.ui.apercu import formater_cout

    transport = TransportMemoire().preparer('{"theme": "pluie", "styles": ["Pop"]}')
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit")
    fenetre.compositeur.bouton_prefill.click()
    assert _attendre(qapp, lambda: "Coût" in fenetre.compositeur.banniere.text())
    cout = calculer_cout(
        obtenir_fournisseur("DeepSeek"),
        {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
    )
    assert formater_cout(cout) in fenetre.compositeur.banniere.text()
    assert "Les champs encore vides ont été complétés" in fenetre.compositeur.banniere.text()
    assert fenetre.compositeur.lire_projet().theme == "une nuit"
    assert fenetre.compositeur.lire_projet().styles == ["Pop"]
    assert len(transport.requetes) == 1
    fenetre.close()
    qapp.processEvents()


def test_prefill_nomme_un_style_hors_catalogue(qapp, tmp_path):
    transport = TransportMemoire().preparer('{"styles": ["Zzzstyle"]}')
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une note")
    fenetre.compositeur.bouton_prefill.click()
    assert _attendre(qapp, lambda: "Zzzstyle" in fenetre.compositeur.banniere.text())
    banniere = fenetre.compositeur.banniere.text()
    assert "Les champs encore vides ont été complétés" in banniere
    assert "hors catalogue : Zzzstyle" in banniere
    assert fenetre.compositeur.lire_projet().styles == ["Zzzstyle"]
    assert fenetre.compositeur.lire_projet().theme == "une note"
    fenetre.close()
    qapp.processEvents()


def test_la_generation_annonce_une_contradiction_sans_la_corriger(qapp, tmp_path):
    import inspect

    from suno_prompt.core.modeles import Section
    from suno_prompt.ui.fenetre import FenetrePrincipale
    from tests.fakes import projet_valide

    source = inspect.getsource(FenetrePrincipale.generer)
    assert "_signaler_contradictions" in source
    assert source.index("_signaler_contradictions") < source.index("self._lancer")
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    projet = projet_valide(
        structure=[Section(nom="Verse", voix=["Scream"], vocal="chuchoté")]
    )
    fenetre._signaler_contradictions(projet)
    texte = fenetre.compositeur.banniere.text()
    assert "Verse" in texte
    assert "Scream" in texte
    assert "chuchoté" in texte
    assert projet.structure[0].voix == ["Scream"]
    assert projet.structure[0].vocal == "chuchoté"
    fenetre.close()
    qapp.processEvents()


def test_la_contradiction_reste_dans_la_banniere_apres_enregistrement(qapp, tmp_path):
    from suno_prompt.core.modeles import ResultatGeneration, Section
    from suno_prompt.core.structure import avertissements_structure

    transport = TransportMemoire().preparer("[Verse]\nbonjour")
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    fenetre.compositeur.structure.definir(
        [Section(nom="Verse", voix=["Scream"], vocal="chuchoté")]
    )
    phrase = avertissements_structure(fenetre.compositeur.lire_projet().structure)[0]
    resultat = ResultatGeneration(paroles="[Verse]\nbonjour", prompt_style="hardstyle, night")
    fenetre._resultat = resultat
    fenetre._projet_genere = fenetre.compositeur.lire_projet()
    fenetre.compositeur.afficher_resultat(resultat, "Français", False)
    fenetre._enregistrer_auto(resultat)
    texte = fenetre.compositeur.banniere.text()
    assert texte.count(phrase) == 1
    assert texte.index(phrase) < texte.index("Enregistré automatiquement")
    assert fenetre.compositeur.banniere.property("genre") == "attention"

    resultat.avertissements = [phrase, "Le style a été raccourci."]
    fenetre._enregistrer_auto(resultat)
    texte = fenetre.compositeur.banniere.text()
    assert texte.count(phrase) == 1
    assert texte.index(phrase) < texte.index("Le style a été raccourci.")
    assert texte.index("Le style a été raccourci.") < texte.index("Enregistré automatiquement")

    fenetre.compositeur.bouton_paroles.click()
    assert _attendre(
        qapp,
        lambda: fenetre.compositeur.banniere.text().count("Enregistré automatiquement") == 1
        and phrase in fenetre.compositeur.banniere.text()
        and fenetre.compositeur.banniere.text() != texte,
    )
    apres = fenetre.compositeur.banniere.text()
    assert apres.count(phrase) == 1
    assert apres.index(phrase) < apres.index("Enregistré automatiquement")
    assert fenetre.compositeur.banniere.property("genre") == "attention"

    fenetre.compositeur.structure.definir([Section(nom="Verse", voix=["Femme"])])
    propre = ResultatGeneration(paroles="[Verse]\nbonjour", prompt_style="hardstyle, night")
    fenetre._projet_genere = fenetre.compositeur.lire_projet()
    fenetre._enregistrer_auto(propre)
    calme = fenetre.compositeur.banniere.text()
    assert calme.startswith("Enregistré automatiquement.")
    assert "se contredisent" not in calme
    assert fenetre.compositeur.banniere.property("genre") == "ok"
    fenetre.close()
    qapp.processEvents()
