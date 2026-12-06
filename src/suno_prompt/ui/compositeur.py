"""Formulaire de la chanson, aperçu des prompts et barre d'actions."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.catalogues import (
    fournisseurs,
    instruments,
    langue_autre,
    langues,
    langue_connue,
    longueurs,
    musique,
    obtenir_fournisseur,
    styles,
)
from ..core.cout import date_tarifs
from ..core.estimation import estimer_generation
from ..core.modeles import Projet, ResultatGeneration, niveau_audace
from ..core.voix import ajuster_ensemble, migrer_depuis_champs, poser_champs_derives
from ..core.sortie import avertissements_sens_ambigu
from ..core.structure import citations_instrument
from .apercu import formater_cout, texte_apercu
from .assistant import PanneauAssistant
from .bilan import PanneauBilan
from .controles import (
    ComboFixe,
    CurseurFixe,
    SpinFixe,
    choisir_combo,
    confirmer,
    lire_combo,
    remplir_combo,
)
from .libelles import libelle_reglage
from .resultats import PanneauResultats
from .editeur_voix import EditeurVoix
from .selecteur import SelecteurCategories
from .structure_editeur import EditeurStructure

_HAUTEUR_THEME_MIN = 80
_HAUTEUR_THEME_MAX = 200


class ChampTheme(QPlainTextEdit):
    """Grandit avec le texte, puis défile, et revient à sa hauteur de départ."""

    def __init__(self):
        super().__init__()
        self._ajuste = False
        self.setObjectName("champ_theme")
        self.setPlaceholderText("De quoi parle la chanson ?")
        self.setMinimumHeight(_HAUTEUR_THEME_MIN)
        self.setMaximumHeight(_HAUTEUR_THEME_MAX)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.textChanged.connect(self.ajuster_hauteur)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.ajuster_hauteur()

    def _hauteur_contenu(self) -> int:
        """Hauteur réelle du texte. document().size() ne compte pas les lignes hors écran."""
        document = self.document()
        disposition = document.documentLayout()
        hauteur = 0.0
        bloc = document.firstBlock()
        while bloc.isValid():
            hauteur += disposition.blockBoundingRect(bloc).height()
            bloc = bloc.next()
        marge = document.documentMargin()
        return int(hauteur + marge * 2) + self.frameWidth() * 2 + 10

    def ajuster_hauteur(self) -> None:
        if self._ajuste:
            return
        largeur = self.viewport().width()
        if largeur < 40:
            return
        self.document().setTextWidth(largeur)
        cible = max(_HAUTEUR_THEME_MIN, min(self._hauteur_contenu(), _HAUTEUR_THEME_MAX))
        if self.minimumHeight() == cible and self.maximumHeight() == cible:
            return
        self._ajuste = True
        try:
            self.setFixedHeight(cible)
        finally:
            self._ajuste = False


class ZoneRepliable(QWidget):
    """Bloc fermé au départ. Le contenu ne s'affiche qu'après un clic."""

    def __init__(self, titre: str, contenu: QWidget):
        super().__init__()
        self._titre = titre
        self.bascule = QPushButton(f"▸  {titre}")
        self.bascule.setCheckable(True)
        self.bascule.setChecked(False)
        self.contenu = contenu
        self.contenu.setVisible(False)
        self.bascule.toggled.connect(self._basculer)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(self.bascule)
        disposition.addWidget(contenu)

    def _basculer(self, ouvert: bool) -> None:
        self.contenu.setVisible(ouvert)
        fleche = "▾" if ouvert else "▸"
        self.bascule.setText(f"{fleche}  {self._titre}")


class EtiquetteLien(QLabel):
    """Texte cliquable seulement quand il est actif."""

    cliquee = Signal()

    def __init__(self, texte: str = ""):
        super().__init__(texte)
        self._actif = False

    def definir_actif(self, actif: bool) -> None:
        self._actif = bool(actif)
        if self._actif:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, event) -> None:
        if self._actif and event.button() == Qt.MouseButton.LeftButton:
            self.cliquee.emit()
        super().mouseReleaseEvent(event)


class Compositeur(QWidget):
    demander_generation = Signal()
    demander_annulation = Signal()
    demander_paroles = Signal()
    demander_style = Signal()
    demander_prefill = Signal()
    demander_enregistrement = Signal()
    demander_nouveau = Signal()
    demander_parametres = Signal()
    fournisseur_change = Signal(str)
    demander_message_assistant = Signal(str)
    demander_ecrire_maintenant = Signal(str)
    demander_autres_questions = Signal(str)
    demander_nouvelle_discussion = Signal()
    appliquer_proposition = Signal(object)
    ignorer_proposition = Signal()
    demander_retouche = Signal(object)
    annuler_version = Signal()
    retablir_version = Signal()
    ouvrir_versions = Signal()

    def __init__(self, dossier_structures):
        super().__init__()
        self._a_resultat = False
        self._occupe = False
        self._cle_presente = False
        self._ratio_gauche = 0.4
        self._en_application = False
        self._en_affichage = False
        self.mots_uses = ""
        self._config_estimation = None
        self._estimation_en_cours = False
        self.champ_theme = ChampTheme()
        self.brief = QPlainTextEdit()
        self.brief.setPlaceholderText(
            "Par exemple : ballade au piano, triste, en français. Sert à proposer les réglages."
        )
        self.brief.setMinimumHeight(60)
        self.bouton_prefill = QPushButton("Proposer les réglages")
        self.bouton_prefill.clicked.connect(self.demander_prefill.emit)
        self.note_prefill = QLabel(
            "Cet appel utilise votre clé et compte des jetons. "
            "Sa température reste basse pour un réglage stable."
        )
        self.note_prefill.setWordWrap(True)
        self.note_prefill.setObjectName("discret")

        self.region = ComboFixe()
        self.region.addItems(list(langues()) + [langue_autre()])
        self.langue = ComboFixe()
        self.langue_libre = QLineEdit()
        self.langue_libre.setPlaceholderText("Langue des paroles")
        self.region.currentTextChanged.connect(lambda _t: self._remplir_langues())
        self.instrumental = QCheckBox("Musique instrumentale (sans paroles, sans chant)")
        self.voix_sans_paroles = QCheckBox(
            "Voix sans paroles (la voix chante des sons, pas des mots)"
        )
        self.voix_sans_paroles.setObjectName("voix_sans_paroles")
        self.note_instrumental = QLabel("Les voix sont ignorées pour un instrumental.")
        self.note_instrumental.setWordWrap(True)
        self.note_instrumental.setObjectName("discret")
        self.note_instrumental.setVisible(False)
        self.longueur = ComboFixe()
        for nom, info in longueurs().items():
            self.longueur.addItem(f"{nom} ({info.get('duree', '')})", nom)
        self.temperature = CurseurFixe(Qt.Orientation.Horizontal)
        self.temperature.setRange(0, 150)
        self.temperature.setValue(70)
        self.label_temperature = QLabel("0.70")
        self.note_temperature = QLabel()
        self.note_temperature.setWordWrap(True)
        self.note_temperature.setObjectName("discret")
        self.note_temperature.setVisible(False)
        self.aide_temperature = QLabel(
            "0,70 est un bon départ. Plus bas, le résultat est plus stable. Plus haut, il varie davantage."
        )
        self.aide_temperature.setWordWrap(True)
        self.aide_temperature.setObjectName("discret")
        self.temperature.valueChanged.connect(self._maj_temperature)
        self.audace = ComboFixe()
        self.audace.addItem("Sobre", "sobre")
        self.audace.addItem("Équilibrée", "équilibrée")
        self.audace.addItem("Inventive", "inventive")
        self.audace.setCurrentIndex(1)
        self.audace.setToolTip(
            "Jusqu'où l'IA peut prendre des initiatives : ad-libs, voix d'appui, "
            "contrastes, détails de production. Tes réglages restent toujours respectés."
        )
        self.generer_titre = QCheckBox("Générer un titre")
        self.generer_titre.setToolTip(
            "Si cette case est cochée, « Générer les prompts » demande aussi un titre."
        )
        self.enrichir = QCheckBox("Enrichir les paroles avec le prompt de style")
        self.enrichir.setChecked(True)

        self.styles = SelecteurCategories(styles(), "Ajouter des styles libres")
        self.exclude = QLineEdit()
        self.exclude.setPlaceholderText("Par exemple : voix criée, guitare saturée")
        self.references = QCheckBox("Inclure des références d'artistes")
        self.instruments = SelecteurCategories(instruments(), "Ajouter des instruments libres")
        self._silence_instruments = False
        self._instruments_vus: list[str] = []
        self.note_instruments = QLabel()
        self.note_instruments.setWordWrap(True)
        self.note_instruments.setObjectName("discret")
        self.note_instruments.setVisible(False)
        self.instruments.modifie.connect(self._signaler_instruments_retires)
        self.editeur_voix = EditeurVoix()

        self.bpm = SpinFixe()
        self.bpm.setRange(0, 300)
        self.bpm.setSpecialValueText("non précisé")
        self.fourchette = QCheckBox("Entre un minimum et un maximum")
        self.tempo_min = SpinFixe()
        self.tempo_min.setRange(0, 300)
        self.tempo_max = SpinFixe()
        self.tempo_max.setRange(0, 300)
        self.tempo_min.setEnabled(False)
        self.tempo_max.setEnabled(False)
        self.note_tempo = QLabel()
        self.note_tempo.setWordWrap(True)
        self.note_tempo.setObjectName("discret")
        self.note_tempo.setVisible(False)
        self.fourchette.toggled.connect(self.tempo_min.setEnabled)
        self.fourchette.toggled.connect(self.tempo_max.setEnabled)
        self.fourchette.toggled.connect(self._maj_tempo)
        self.bpm.valueChanged.connect(self._maj_tempo)
        self.tempo_min.valueChanged.connect(self._maj_tempo)
        self.tempo_max.valueChanged.connect(self._maj_tempo)
        donnees = musique()
        self.tonalite = ComboFixe()
        remplir_combo(
            self.tonalite,
            [donnees["auto"], *donnees["tonalites"], donnees["tonalite_autre"]],
            libelle_reglage,
        )
        self.tonalite_libre = QLineEdit()
        self.tonalite_libre.setPlaceholderText("Tonalité libre")
        self.tonalite_libre.setVisible(False)
        self.tonalite.currentTextChanged.connect(self._maj_tonalite_libre)
        self.mode = ComboFixe()
        remplir_combo(self.mode, donnees["modes"], libelle_reglage)
        self.signature = ComboFixe()
        remplir_combo(self.signature, donnees["signatures"], libelle_reglage)
        self.signature.setToolTip("Nombre de temps par mesure, par exemple 4/4.")
        self.structure = EditeurStructure(dossier_structures)
        self.structure.message.connect(self.definir_banniere)

        self.banniere = QLabel()
        self.banniere.setObjectName("banniere")
        self.banniere.setWordWrap(True)
        self.banniere.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.banniere.setVisible(False)
        self.note_copie = QLabel()
        self.note_copie.setObjectName("discret")
        self.note_copie.setWordWrap(True)
        self.note_copie.setVisible(False)
        self.resultats = PanneauResultats()
        self.resultats.copie = self._noter_copie
        self.choix_apercu = ComboFixe()
        self.choix_apercu.addItem("Prompt de style", "style")
        self.choix_apercu.addItem("Paroles", "paroles")
        self.choix_apercu.addItem("Titre", "titre")
        self.zone_apercu = QPlainTextEdit()
        self.zone_apercu.setReadOnly(True)
        self.bouton_apercu = QPushButton("Actualiser l'aperçu")
        self.bouton_apercu.clicked.connect(self.actualiser_apercu)
        self.choix_apercu.currentTextChanged.connect(lambda _t: self.actualiser_apercu())

        self.combo_fournisseur = ComboFixe()
        self.combo_fournisseur.addItems(list(fournisseurs()))
        self.combo_fournisseur.setToolTip(
            "Fournisseur utilisé pour générer les prompts de ce morceau."
        )
        self.cle = EtiquetteLien("Clé")
        self.cle.cliquee.connect(self.demander_parametres.emit)
        self.note_prix = QLabel(self)
        self.note_prix.setWordWrap(True)
        self.note_prix.setObjectName("discret")
        self.note_prix.setVisible(False)
        self.cout_estime = QLabel("Prévision : —")
        self.cout_estime.setObjectName("cout_estime")
        self.etape = QLabel("")
        self.etape.setObjectName("etape")
        self.etape.setVisible(False)
        self.combo_fournisseur.currentTextChanged.connect(lambda _t: self._maj_note_fournisseur())
        self.assistant = PanneauAssistant()
        self.assistant.envoyer.connect(self.demander_message_assistant.emit)
        self.assistant.ecrire_maintenant.connect(self.demander_ecrire_maintenant.emit)
        self.assistant.demander_autres_questions.connect(self.demander_autres_questions.emit)
        self.assistant.nouvelle.connect(self.demander_nouvelle_discussion.emit)
        self.assistant.appliquer.connect(self.appliquer_proposition.emit)
        self.assistant.ignorer.connect(self.ignorer_proposition.emit)
        self.assistant.lancer_retouche.connect(self.demander_retouche.emit)
        self.resultats.annuler_version.connect(self.annuler_version.emit)
        self.resultats.retablir_version.connect(self.retablir_version.emit)
        self.resultats.ouvrir_versions.connect(self.ouvrir_versions.emit)
        self.plafond = QLineEdit()
        self.plafond.setObjectName("plafond_morceau")
        self.plafond.setPlaceholderText("vide = pas de plafond")
        self.cout_morceau = QLabel()
        self.cout_morceau.setObjectName("discret")
        self.cout_morceau.setWordWrap(False)
        self.cout_morceau.setVisible(False)

        self.bouton_nouveau = QPushButton("Nouveau projet")
        self.bouton_generer = QPushButton("Générer les prompts")
        self.bouton_generer.setObjectName("principal")
        self.bouton_generer.setToolTip("Ctrl+Entrée : générer")
        self.bouton_annuler = QPushButton("Arrêter la génération")
        self.bouton_annuler.setToolTip("Arrête l'appel en cours. Les textes affichés ne changent pas.")
        self.bouton_paroles = QPushButton("Régénérer les paroles")
        self.bouton_style = QPushButton("Régénérer le style")
        self.bouton_enregistrer = QPushButton("Enregistrer")
        self.bouton_enregistrer.setToolTip("Ctrl+S : enregistrer")
        self.bouton_nouveau.clicked.connect(self.demander_nouveau.emit)
        self.bouton_generer.clicked.connect(self.demander_generation.emit)
        self.bouton_annuler.clicked.connect(self.demander_annulation.emit)
        self.bouton_paroles.clicked.connect(self.demander_paroles.emit)
        self.bouton_style.clicked.connect(self.demander_style.emit)
        self.bouton_enregistrer.clicked.connect(self.demander_enregistrement.emit)

        self.instrumental.toggled.connect(self._basculer_instrumental)
        self.voix_sans_paroles.toggled.connect(self._basculer_voix_sans_paroles)
        self._remplir_langues()
        self._poser_region_francais()
        self._construire()
        self.definir_occupe(False)
        self._maj_note_fournisseur()

    def _construire(self) -> None:
        theme = QWidget()
        theme_layout = QVBoxLayout(theme)
        theme_layout.setContentsMargins(0, 0, 0, 0)
        theme_layout.addWidget(QLabel("Thème de la chanson"))
        theme_layout.addWidget(self.champ_theme)

        consigne = QWidget()
        consigne_layout = QVBoxLayout(consigne)
        consigne_layout.setContentsMargins(0, 0, 0, 0)
        consigne_layout.addWidget(QLabel("Consigne libre"))
        consigne_layout.addWidget(self.brief)
        consigne_layout.addWidget(self.bouton_prefill)
        consigne_layout.addWidget(self.note_prefill)
        self.zone_consigne = ZoneRepliable("Consigne libre", consigne)
        self.zone_consigne.setObjectName("zone_consigne")
        self.zone_consigne.bascule.setObjectName("bascule_consigne")
        self.zone_consigne.bascule.setToolTip(
            "Consigne libre, puis « Proposer les réglages ». "
            "Cet appel utilise la clé et compte des jetons."
        )

        langue = QWidget()
        langue_layout = QVBoxLayout(langue)
        langue_layout.setContentsMargins(0, 0, 0, 0)
        langue_layout.addWidget(QLabel("Région"))
        langue_layout.addWidget(self.region)
        langue_layout.addWidget(QLabel("Langue des paroles"))
        langue_layout.addWidget(self.langue)
        langue_layout.addWidget(self.langue_libre)
        langue_layout.addWidget(self.instrumental)
        langue_layout.addWidget(self.voix_sans_paroles)
        ligne_longueur = QHBoxLayout()
        ligne_longueur.addWidget(QLabel("Longueur"))
        ligne_longueur.addWidget(self.longueur, 1)
        langue_layout.addLayout(ligne_longueur)
        ligne_temp = QHBoxLayout()
        ligne_temp.addWidget(QLabel("Température"))
        ligne_temp.addWidget(self.temperature, 1)
        ligne_temp.addWidget(self.label_temperature)
        ligne_temp.addWidget(QLabel("Audace"))
        ligne_temp.addWidget(self.audace)
        langue_layout.addLayout(ligne_temp)
        langue_layout.addWidget(self.note_temperature)
        langue_layout.addWidget(self.aide_temperature)
        langue_layout.addWidget(self.enrichir)

        styles = QWidget()
        styles_layout = QVBoxLayout(styles)
        styles_layout.setContentsMargins(0, 0, 0, 0)
        styles_layout.addWidget(self.styles)
        styles_layout.addWidget(QLabel("À éviter"))
        styles_layout.addWidget(self.exclude)
        self.note_sens = QLabel()
        self.note_sens.setObjectName("note_sens_ambigu")
        self.note_sens.setWordWrap(True)
        self.note_sens.setMinimumWidth(0)
        self.note_sens.setVisible(False)
        self.exclude.textChanged.connect(self._maj_sens_ambigu)
        styles_layout.addWidget(self.note_sens)
        styles_layout.addWidget(self.references)

        voix = QWidget()
        voix_layout = QVBoxLayout(voix)
        voix_layout.setContentsMargins(0, 0, 0, 0)
        voix_layout.addWidget(self.editeur_voix)
        self.groupe_voix = self._groupe(
            "Voix",
            voix,
            self._reset_voix,
            self.editeur_voix.est_vide,
        )

        musique_widget = QWidget()
        musique_layout = QVBoxLayout(musique_widget)
        musique_layout.setContentsMargins(0, 0, 0, 0)
        ligne_bpm = QHBoxLayout()
        ligne_bpm.addWidget(QLabel("Tempo (BPM)"))
        ligne_bpm.addWidget(self.bpm)
        ligne_bpm.addStretch(1)
        musique_layout.addLayout(ligne_bpm)
        ligne_fourchette = QHBoxLayout()
        ligne_fourchette.addWidget(self.fourchette)
        ligne_fourchette.addWidget(QLabel("minimum"))
        ligne_fourchette.addWidget(self.tempo_min)
        ligne_fourchette.addWidget(QLabel("maximum"))
        ligne_fourchette.addWidget(self.tempo_max)
        ligne_fourchette.addStretch(1)
        musique_layout.addLayout(ligne_fourchette)
        musique_layout.addWidget(self.note_tempo)
        ligne_ton = QHBoxLayout()
        ligne_ton.addWidget(QLabel("Tonalité"))
        ligne_ton.addWidget(self.tonalite)
        ligne_ton.addWidget(self.tonalite_libre, 1)
        musique_layout.addLayout(ligne_ton)
        ligne_mode = QHBoxLayout()
        ligne_mode.addWidget(QLabel("Mode"))
        ligne_mode.addWidget(self.mode)
        ligne_mode.addWidget(QLabel("Mesure"))
        ligne_mode.addWidget(self.signature)
        ligne_mode.addStretch(1)
        musique_layout.addLayout(ligne_mode)

        plafond = QWidget()
        plafond_layout = QVBoxLayout(plafond)
        plafond_layout.setContentsMargins(0, 0, 0, 0)
        plafond_layout.addWidget(QLabel("Plafond de coût par morceau ($)"))
        plafond_layout.addWidget(self.plafond)
        note_plafond = QLabel(
            "Vide : aucun contrôle. Cela concerne la génération de ce morceau, pas la discussion."
        )
        note_plafond.setWordWrap(True)
        note_plafond.setObjectName("discret")
        plafond_layout.addWidget(note_plafond)
        page_theme = self._empiler(
            self._groupe(
                "Thème",
                theme,
                self._reset_theme,
                lambda: not self.champ_theme.toPlainText().strip() and not self.brief.toPlainText().strip(),
            ),
            self._groupe("Langue et format", langue, self._reset_langue, self._langue_par_defaut),
            self.zone_consigne,
            plafond,
        )
        page_style = self._empiler(
            self._groupe(
                "Styles",
                styles,
                self._reset_styles,
                lambda: not self.styles.valeurs()
                and not self.exclude.text().strip()
                and not self.references.isChecked(),
            )
        )
        page_instruments = self._empiler(
            self._groupe(
                "Instruments",
                self.instruments,
                self.instruments.vider,
                lambda: not self.instruments.valeurs(),
            ),
            self.note_instruments,
        )
        page_voix = self._empiler(self.note_instrumental, self.groupe_voix)
        page_musique = self._empiler(
            self._groupe("Musique", musique_widget, self._reset_musique, self._musique_par_defaut)
        )
        page_structure = self._empiler(
            self._groupe(
                "Structure",
                self.structure,
                self.structure.vider,
                lambda: not self.structure.sections(),
            )
        )
        self.onglets_forme = QTabWidget()
        self.onglets_forme.setUsesScrollButtons(True)
        self.onglets_forme.addTab(self._zone_defilante(self.assistant), "Assistant")
        self.onglets_forme.addTab(self._zone_defilante(page_theme), "Thème")
        self.onglets_forme.addTab(self._zone_defilante(page_style), "Style")
        self.onglets_forme.addTab(self._zone_defilante(page_instruments), "Instruments")
        self.onglets_forme.addTab(self._zone_defilante(page_voix), "Voix")
        self.onglets_forme.addTab(self._zone_defilante(page_musique), "Musique")
        self.onglets_forme.addTab(self._zone_defilante(page_structure), "Structure")
        self.bilan = PanneauBilan()
        self.bilan.ouvrir_onglet.connect(self._ouvrir_onglet_forme)
        self.onglets_forme.addTab(self._zone_defilante(self.bilan), "Bilan")
        self.onglets_forme.currentChanged.connect(self._sur_onglet_forme)

        apercu = QWidget()
        apercu_layout = QVBoxLayout(apercu)
        ligne_apercu = QHBoxLayout()
        ligne_apercu.addWidget(self.choix_apercu)
        ligne_apercu.addWidget(self.bouton_apercu)
        apercu_layout.addLayout(ligne_apercu)
        apercu_layout.addWidget(self.zone_apercu)
        scroll_resultats = QScrollArea()
        scroll_resultats.setObjectName("scroll_resultats")
        scroll_resultats.setWidgetResizable(True)
        scroll_resultats.setFrameShape(QFrame.Shape.NoFrame)
        scroll_resultats.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_resultats.setWidget(self.resultats)
        self.pages = QTabWidget()
        self.pages.addTab(scroll_resultats, "Résultats")
        self.pages.addTab(apercu, "Aperçu des prompts")

        droite = QWidget()
        droite_layout = QVBoxLayout(droite)
        droite_layout.setContentsMargins(0, 0, 0, 0)
        droite_layout.addWidget(self.banniere)
        droite_layout.addWidget(self.note_copie)
        droite_layout.addWidget(self.pages, 1)

        self.separateur = QSplitter()
        self.separateur.setObjectName("separateur_compositeur")
        self.separateur.setChildrenCollapsible(False)
        self.separateur.addWidget(self.onglets_forme)
        self.separateur.addWidget(droite)
        self.separateur.setStretchFactor(0, 2)
        self.separateur.setStretchFactor(1, 3)
        self.separateur.splitterMoved.connect(self._sur_separateur)

        barre = QVBoxLayout()
        ligne_fournisseur = QHBoxLayout()
        ligne_fournisseur.addWidget(QLabel("Fournisseur"))
        ligne_fournisseur.addWidget(self.combo_fournisseur)
        ligne_fournisseur.addWidget(self.cle)
        ligne_fournisseur.addWidget(self.cout_estime)
        ligne_fournisseur.addWidget(self.cout_morceau)
        ligne_fournisseur.addStretch(1)
        ligne_boutons = QHBoxLayout()
        ligne_boutons.addWidget(self.bouton_nouveau)
        ligne_boutons.addWidget(self.bouton_generer)
        ligne_boutons.addWidget(self.generer_titre)
        for bouton in (
            self.bouton_annuler,
            self.bouton_paroles,
            self.bouton_style,
            self.bouton_enregistrer,
        ):
            ligne_boutons.addWidget(bouton)
        ligne_boutons.addStretch(1)
        barre.addLayout(ligne_fournisseur)
        barre.addWidget(self.etape)
        barre.addLayout(ligne_boutons)

        disposition = QVBoxLayout(self)
        disposition.addWidget(self.separateur, 1)
        disposition.addLayout(barre)
        self._basculer_instrumental(self.instrumental.isChecked())
        self._relier_estimation()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._appliquer_ratio)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._en_application:
            return
        QTimer.singleShot(0, self._appliquer_ratio)

    def definir_ratio_gauche(self, ratio: float) -> None:
        try:
            nombre = float(ratio)
        except (TypeError, ValueError):
            return
        if not 0.15 <= nombre <= 0.8:
            return
        self._ratio_gauche = nombre
        self._appliquer_ratio()

    def ratio_gauche(self) -> float:
        if not self._en_application:
            tailles = self.separateur.sizes()
            total = sum(tailles)
            if total > 0:
                return tailles[0] / total
        return self._ratio_gauche

    def _sur_separateur(self, _position: int, _index: int) -> None:
        if self._en_application:
            return
        tailles = self.separateur.sizes()
        total = sum(tailles)
        if total <= 0:
            return
        self._ratio_gauche = tailles[0] / total

    def _appliquer_ratio(self) -> None:
        if self._en_application:
            return
        largeur = self.separateur.width()
        if largeur < 280:
            return
        tailles = self.separateur.sizes()
        total = sum(tailles)
        if total > 0 and abs((tailles[0] / total) - self._ratio_gauche) <= 0.02:
            return
        gauche = int(round(largeur * self._ratio_gauche))
        gauche = max(160, min(gauche, largeur - 160))
        self._en_application = True
        try:
            self.separateur.setSizes([gauche, largeur - gauche])
        finally:
            self._en_application = False

    def _relier_estimation(self) -> None:
        self.champ_theme.textChanged.connect(self._maj_cout_estime)
        self.brief.textChanged.connect(self._maj_cout_estime)
        self.exclude.textChanged.connect(self._maj_cout_estime)
        self.langue_libre.textChanged.connect(self._maj_cout_estime)
        self.instrumental.toggled.connect(self._maj_cout_estime)
        self.voix_sans_paroles.toggled.connect(self._maj_cout_estime)
        self.generer_titre.toggled.connect(self._maj_cout_estime)
        self.enrichir.toggled.connect(self._maj_cout_estime)
        self.longueur.currentIndexChanged.connect(self._maj_cout_estime)
        self.langue.currentTextChanged.connect(self._maj_cout_estime)
        self.region.currentTextChanged.connect(self._maj_cout_estime)
        self.audace.currentIndexChanged.connect(self._maj_cout_estime)
        self.references.toggled.connect(self._maj_cout_estime)
        self.fourchette.toggled.connect(self._maj_cout_estime)
        self.bpm.valueChanged.connect(self._maj_cout_estime)
        self.tempo_min.valueChanged.connect(self._maj_cout_estime)
        self.tempo_max.valueChanged.connect(self._maj_cout_estime)
        self.tonalite.currentTextChanged.connect(self._maj_cout_estime)
        self.tonalite_libre.textChanged.connect(self._maj_cout_estime)
        self.mode.currentTextChanged.connect(self._maj_cout_estime)
        self.signature.currentTextChanged.connect(self._maj_cout_estime)
        for selecteur in (self.styles, self.instruments):
            selecteur.modifie.connect(self._maj_cout_estime)
        self.editeur_voix.modifie.connect(self._sur_voix)
        self.structure.modifie.connect(self._sur_structure)

    def definir_config_estimation(self, fourniture) -> None:
        """fourniture() renvoie les prix réellement utilisés, surcharge comprise."""
        self._config_estimation = fourniture
        self._maj_cout_estime()

    def _config_pour_estimation(self) -> dict:
        fourniture = self._config_estimation
        if fourniture is not None:
            try:
                config = fourniture()
            except Exception:
                config = None
            if isinstance(config, dict):
                return config
        nom = self.fournisseur()
        try:
            return obtenir_fournisseur(nom) if nom in fournisseurs() else {}
        except KeyError:
            return {}

    def _estimer_generation(self) -> float:
        return estimer_generation(self.lire_projet(), self._config_pour_estimation())

    def _maj_cout_estime(self, *_args) -> None:
        if self._estimation_en_cours:
            return
        self._estimation_en_cours = True
        try:
            self.cout_estime.setText(f"Prévision : {formater_cout(self._estimer_generation())}")
            note = self.note_prix.text().strip()
            morceaux = ["Coût estimé pour Générer les prompts, avant l'appel."]
            if note:
                morceaux.append(note)
            self.cout_estime.setToolTip("\n".join(morceaux))
        finally:
            self._estimation_en_cours = False

    def _empiler(self, *parties: QWidget) -> QWidget:
        page = QWidget()
        disposition = QVBoxLayout(page)
        disposition.setContentsMargins(8, 12, 8, 8)
        disposition.setSpacing(12)
        for partie in parties:
            disposition.addWidget(partie)
        disposition.addStretch(1)
        return page

    def _zone_defilante(self, contenu: QWidget) -> QScrollArea:
        zone = QScrollArea()
        zone.setWidgetResizable(True)
        zone.setFrameShape(QFrame.Shape.NoFrame)
        zone.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        zone.setWidget(contenu)
        return zone

    def _groupe(self, titre: str, contenu: QWidget, reset, est_vide) -> QGroupBox:
        groupe = QGroupBox(titre)
        groupe.setProperty("section", True)
        disposition = QVBoxLayout(groupe)
        entete = QHBoxLayout()
        libelle = QLabel(titre)
        libelle.setObjectName("titre_section")
        entete.addWidget(libelle)
        entete.addStretch(1)
        bouton = QPushButton("Réinitialiser")

        def _au_clic(_coche=False, action=reset, vide=est_vide) -> None:
            self._demander_reinitialisation(action, vide)

        bouton.clicked.connect(_au_clic)
        entete.addWidget(bouton)
        disposition.addLayout(entete)
        disposition.addWidget(contenu)
        return groupe

    def _demander_reinitialisation(self, reset, est_vide) -> None:
        if not est_vide():
            if not confirmer(
                self,
                "Réinitialiser",
                "Effacer cette partie du formulaire ?",
                "Effacer",
                "Annuler",
            ):
                return
        reset()

    def _langue_par_defaut(self) -> bool:
        return (
            not self.instrumental.isChecked()
            and not self.voix_sans_paroles.isChecked()
            and not self.langue_libre.text().strip()
            and self.langue.currentText() == "Français"
            and self.longueur.currentData() == "Moyenne"
            and self.temperature.value() == 70
            and not self.generer_titre.isChecked()
            and self.enrichir.isChecked()
        )

    def _musique_par_defaut(self) -> bool:
        return (
            self.bpm.value() == 0
            and not self.fourchette.isChecked()
            and self.tempo_min.value() == 0
            and self.tempo_max.value() == 0
            and not self.tonalite_libre.text().strip()
            and lire_combo(self.tonalite) in ("", "Auto")
            and lire_combo(self.mode) in ("", "Auto")
            and lire_combo(self.signature) in ("", "Auto")
        )

    def montrer_saisie_a_corriger(self, projet) -> None:
        """Ouvre l'onglet qui contient la première information manquante."""
        if not (projet.theme or "").strip() or (
            projet.langue_personnalisee and not (projet.langue or "").strip()
        ):
            self._ouvrir_onglet_forme("Thème")
            return
        if not projet.style_musical().strip():
            self._ouvrir_onglet_forme("Style")

    def _ouvrir_onglet_forme(self, titre: str) -> None:
        for index in range(self.onglets_forme.count()):
            if self.onglets_forme.tabText(index) == titre:
                self.onglets_forme.setCurrentIndex(index)
                return

    def montrer_resultats(self) -> None:
        self.pages.setCurrentIndex(0)

    def _noter_copie(self, texte: str) -> None:
        self.note_copie.setText(texte or "")
        self.note_copie.setVisible(bool(texte))

    def fournisseur(self) -> str:
        return self.combo_fournisseur.currentText()

    def definir_fournisseur(self, nom: str) -> None:
        index = self.combo_fournisseur.findText(nom)
        if index >= 0:
            self.combo_fournisseur.setCurrentIndex(index)

    def brief_texte(self) -> str:
        return self.brief.toPlainText()

    def lire_projet(self) -> Projet:
        personnalisee = self.region.currentText() == langue_autre()
        langue = self.langue_libre.text().strip() if personnalisee else self.langue.currentText()
        index = self.longueur.currentIndex()
        longueur = self.longueur.itemData(index) or "Moyenne"
        projet = Projet(
            theme=self.champ_theme.toPlainText().strip(),
            brief=self.brief.toPlainText().strip(),
            langue=langue,
            langue_personnalisee=personnalisee,
            instrumental=self.instrumental.isChecked(),
            voix_sans_paroles=self.voix_sans_paroles.isChecked(),
            longueur=str(longueur),
            temperature=self.temperature.value() / 100,
            generer_titre=self.generer_titre.isChecked(),
            enrichir_paroles_style=self.enrichir.isChecked(),
            styles=self.styles.valeurs(),
            exclude=self.exclude.text().strip(),
            references_artistes=self.references.isChecked(),
            instruments=self.instruments.valeurs(),
            voix=self.editeur_voix.voix(),
            ensemble=ajuster_ensemble(self.editeur_voix.ensemble(), self.editeur_voix.voix()),
            voix_hors=self.editeur_voix.hors(),
            tempo_bpm=int(self.bpm.value()),
            tempo_min=int(self.tempo_min.value()) if self.fourchette.isChecked() else 0,
            tempo_max=int(self.tempo_max.value()) if self.fourchette.isChecked() else 0,
            utiliser_fourchette_tempo=self.fourchette.isChecked(),
            tonalite=lire_combo(self.tonalite) or "Auto",
            tonalite_libre=self.tonalite_libre.text().strip(),
            mode_musical=lire_combo(self.mode) or "Auto",
            signature_rythmique=lire_combo(self.signature) or "Auto",
            structure=self.structure.sections(),
            fournisseur=self.fournisseur() or "DeepSeek",
            audace=self.audace.currentData() or "équilibrée",
            mots_uses=self.mots_uses,
        )
        poser_champs_derives(projet, forcer=True)
        if not projet.voix:
            projet.voix_timbres = []
        return projet

    def afficher_projet(
        self,
        projet: Projet,
        brief: str | None = None,
        *,
        raccorder_souvenir: bool = False,
    ) -> None:
        self._en_affichage = True
        try:
            self._afficher_projet(projet, brief, raccorder_souvenir=raccorder_souvenir)
        finally:
            self._en_affichage = False

    def _afficher_projet(
        self,
        projet: Projet,
        brief: str | None,
        raccorder_souvenir: bool = False,
    ) -> None:
        if not (projet.voix or projet.ensemble or projet.voix_hors):
            migrer_depuis_champs(projet)
        projet.ensemble = ajuster_ensemble(projet.ensemble, projet.voix)
        poser_champs_derives(projet, forcer=True)
        self.champ_theme.setPlainText(projet.theme or "")
        if brief is not None:
            self.brief.setPlainText(brief)
        self.styles.definir(projet.styles)
        self.exclude.setText(projet.exclude or "")
        self.references.setChecked(bool(projet.references_artistes))
        self._silence_instruments = True
        try:
            self.instruments.definir(projet.instruments)
        finally:
            self._silence_instruments = False
        self.editeur_voix.afficher(
            projet.voix,
            ajuster_ensemble(projet.ensemble, projet.voix),
            projet.voix_hors,
            figer=True,
        )
        self.structure.definir_voix(
            self.editeur_voix.cartes(),
            self.editeur_voix.ensemble(),
        )
        self.bpm.setValue(int(projet.tempo_bpm or 0))
        self.fourchette.setChecked(bool(projet.utiliser_fourchette_tempo))
        self.tempo_min.setValue(int(projet.tempo_min or 0))
        self.tempo_max.setValue(int(projet.tempo_max or 0))
        choisir_combo(self.tonalite, projet.tonalite or "Auto", libelle_reglage)
        self.tonalite_libre.setText(projet.tonalite_libre or "")
        choisir_combo(self.mode, projet.mode_musical or "Auto", libelle_reglage)
        choisir_combo(self.signature, projet.signature_rythmique or "Auto", libelle_reglage)
        self.structure.definir(projet.structure, raccorder_souvenir=raccorder_souvenir)
        instrumental = bool(projet.instrumental)
        vocalises = bool(getattr(projet, "voix_sans_paroles", False)) and not instrumental
        self.instrumental.blockSignals(True)
        self.voix_sans_paroles.blockSignals(True)
        self.instrumental.setChecked(instrumental)
        self.voix_sans_paroles.setChecked(vocalises)
        self.instrumental.blockSignals(False)
        self.voix_sans_paroles.blockSignals(False)
        self._basculer_instrumental(instrumental)
        self.generer_titre.setChecked(bool(projet.generer_titre))
        self.enrichir.setChecked(bool(projet.enrichir_paroles_style))
        self.temperature.setValue(int(round(float(projet.temperature) * 100)))
        self._afficher_audace(projet.audace)
        self._choisir_longueur(projet.longueur or "Moyenne")
        self._afficher_langue(projet)
        self.combo_fournisseur.blockSignals(True)
        self.definir_fournisseur(projet.fournisseur)
        self.combo_fournisseur.blockSignals(False)
        self._maj_note_fournisseur()
        self._rafraichir_bilan_si_visible()

    def afficher_resultat(
        self,
        resultat: ResultatGeneration,
        langue: str,
        montrer_traduction: bool | None = None,
    ) -> None:
        self.resultats.afficher(resultat, langue, montrer_traduction)
        self._maj_cout_morceau(resultat)
        self._a_resultat = True
        self.definir_occupe(self._occupe)

    def resultat_edite(self, resultat: ResultatGeneration) -> ResultatGeneration:
        return ResultatGeneration(
            paroles=self.resultats.paroles.toPlainText(),
            prompt_style=self.resultats.style.toPlainText(),
            traduction=self.resultats.traduction.toPlainText(),
            titre_chanson=self.resultats.titre.text().strip(),
            theme=resultat.theme,
            style_musical=resultat.style_musical,
            usage=resultat.usage,
            cout_usd=resultat.cout_usd,
            avertissements=list(resultat.avertissements),
            etapes_tronquees=list(resultat.etapes_tronquees),
            fournisseur=resultat.fournisseur,
            modele=resultat.modele,
            fichier_auto=resultat.fichier_auto,
        )

    def definir_titre_sauvegarde(self, titre: str) -> None:
        if not self.resultats.titre_sauvegarde.text().strip():
            self.resultats.titre_sauvegarde.setText(titre)

    def definir_banniere(self, texte: str, genre: str = "ok") -> None:
        self.banniere.setText(texte or "")
        self.banniere.setVisible(bool(texte))
        self.banniere.setProperty("genre", genre or "ok")
        self.banniere.style().unpolish(self.banniere)
        self.banniere.style().polish(self.banniere)
        self.note_copie.clear()
        self.note_copie.setVisible(False)

    def definir_etape(self, texte: str) -> None:
        self.etape.setText(texte or "")
        self.etape.setVisible(bool(texte))

    def definir_cle(self, presente: bool) -> None:
        self._cle_presente = bool(presente)
        if presente:
            self.cle.setText("Clé présente")
            self.cle.setStyleSheet("color: #3cba7a; background: transparent; font-weight: 600;")
            self.cle.definir_actif(False)
        else:
            self.cle.setText("Clé absente — ouvrez Paramètres")
            self.cle.setStyleSheet(
                "color: #e0a84a; background: transparent; font-weight: 600; text-decoration: underline;"
            )
            self.cle.definir_actif(True)
        self._rafraichir_bilan_si_visible()

    def actualiser_bilan(self) -> None:
        self.bilan.afficher(self.lire_projet(), self._cle_presente)

    def _sur_onglet_forme(self, index: int) -> None:
        if index < 0:
            return
        if self.onglets_forme.tabText(index) == "Bilan":
            self.actualiser_bilan()

    def _rafraichir_bilan_si_visible(self) -> None:
        onglets = getattr(self, "onglets_forme", None)
        if onglets is None or onglets.currentIndex() < 0:
            return
        if onglets.tabText(onglets.currentIndex()) == "Bilan":
            self.actualiser_bilan()

    def definir_occupe(self, occupe: bool) -> None:
        self._occupe = occupe
        self.bouton_generer.setEnabled(not occupe)
        self.bouton_prefill.setEnabled(not occupe)
        self.bouton_nouveau.setEnabled(not occupe)
        self.bouton_enregistrer.setEnabled(not occupe)
        self.bouton_paroles.setEnabled((not occupe) and self._a_resultat)
        self.bouton_style.setEnabled((not occupe) and self._a_resultat)
        self.bouton_annuler.setEnabled(occupe)
        if getattr(self, "assistant", None) is not None:
            self.assistant.definir_occupe(occupe)
        if getattr(self, "resultats", None) is not None:
            self.resultats.definir_occupe(occupe)

    def actualiser_apercu(self) -> None:
        partie = self.choix_apercu.currentData() or "style"
        self.zone_apercu.setPlainText(
            texte_apercu(self.lire_projet(), partie, self.resultats.style.toPlainText())
        )

    def vider(self) -> None:
        self.champ_theme.clear()
        self.brief.clear()
        self._reset_langue()
        self.instrumental.setChecked(False)
        self._choisir_longueur("Moyenne")
        self.temperature.setValue(70)
        self.generer_titre.setChecked(False)
        self.enrichir.setChecked(True)
        self._reset_styles()
        self._silence_instruments = True
        try:
            self.instruments.vider()
        finally:
            self._silence_instruments = False
        self._reset_voix()
        self._reset_musique()
        self.structure.vider()
        self.resultats.vider()
        self._a_resultat = False
        self._maj_cout_morceau(ResultatGeneration())
        self.definir_banniere("")
        self.definir_etape("")
        self.definir_occupe(False)

    def _signaler_instruments_retires(self) -> None:
        actuels = list(self.instruments.valeurs())
        if self._silence_instruments:
            self._instruments_vus = actuels
            self.note_instruments.clear()
            self.note_instruments.setVisible(False)
            return
        presents = set(actuels)
        retires = [nom for nom in self._instruments_vus if nom not in presents]
        self._instruments_vus = actuels
        editeur = getattr(self, "structure", None)
        if editeur is None:
            return
        lignes = []
        for nom in retires:
            cites = citations_instrument(editeur.sections(), nom)
            if cites["ambiance"]:
                lignes.append(
                    f"« {nom} » est encore cité dans l'ambiance de : {', '.join(cites['ambiance'])}."
                )
            if cites["interpretation"]:
                lignes.append(
                    f"« {nom} » est encore cité dans l'interprétation de : {', '.join(cites['interpretation'])}."
                )
        self.note_instruments.setText("\n".join(lignes))
        self.note_instruments.setVisible(bool(lignes))

    def _reset_theme(self) -> None:
        self.champ_theme.clear()
        self.brief.clear()

    def _reset_langue(self) -> None:
        self._poser_region_francais()
        self.langue_libre.clear()
        self.instrumental.setChecked(False)
        self.voix_sans_paroles.setChecked(False)
        self._choisir_longueur("Moyenne")
        self.temperature.setValue(70)
        self.generer_titre.setChecked(False)
        self.enrichir.setChecked(True)

    def _reset_styles(self) -> None:
        self.styles.vider()
        self.exclude.clear()
        self.references.setChecked(False)

    def _reset_voix(self) -> None:
        self.editeur_voix.vider()

    def _sur_voix(self) -> None:
        if self._en_affichage:
            return
        self.structure.oublier_cles_absentes(self.editeur_voix.cles())
        self.editeur_voix.definir_ensemble(
            ajuster_ensemble(self.editeur_voix.ensemble(), self.editeur_voix.voix())
        )
        self.structure.definir_voix(self.editeur_voix.cartes(), self.editeur_voix.ensemble())
        self._maj_cout_estime()

    def _sur_structure(self) -> None:
        self.editeur_voix.figer_cles(self.structure.cles_citees())
        self._maj_cout_estime()

    def _reset_musique(self) -> None:
        self.bpm.setValue(0)
        self.fourchette.setChecked(False)
        self.tempo_min.setValue(0)
        self.tempo_max.setValue(0)
        choisir_combo(self.tonalite, "Auto", libelle_reglage)
        self.tonalite_libre.clear()
        choisir_combo(self.mode, "Auto", libelle_reglage)
        choisir_combo(self.signature, "Auto", libelle_reglage)
        self._maj_tempo()

    def _poser_region_francais(self) -> None:
        self.region.setCurrentText(self._region_de("Français"))
        self._remplir_langues()
        self.langue.setCurrentText("Français")

    def _afficher_langue(self, projet: Projet) -> None:
        if projet.langue_personnalisee or not langue_connue(projet.langue or ""):
            self.region.setCurrentText(langue_autre())
            self._remplir_langues()
            self.langue_libre.setText(projet.langue or "")
            return
        self.region.setCurrentText(self._region_de(projet.langue))
        self._remplir_langues()
        self.langue.setCurrentText(projet.langue)

    def _region_de(self, langue: str) -> str:
        for region, noms in langues().items():
            if langue in noms:
                return region
        return langue_autre()

    def _remplir_langues(self) -> None:
        region = self.region.currentText()
        libre = region == langue_autre()
        self.langue.setVisible(not libre)
        self.langue_libre.setVisible(libre)
        if libre:
            return
        courant = self.langue.currentText()
        self.langue.blockSignals(True)
        self.langue.clear()
        self.langue.addItems(langues().get(region) or [])
        if courant:
            self.langue.setCurrentText(courant)
        self.langue.blockSignals(False)

    def _choisir_longueur(self, nom: str) -> None:
        for index in range(self.longueur.count()):
            if self.longueur.itemData(index) == nom:
                self.longueur.setCurrentIndex(index)
                return

    def _maj_sens_ambigu(self, *_args) -> None:
        notes = avertissements_sens_ambigu(self.exclude.text())
        self.note_sens.setText("\n".join(notes))
        self.note_sens.setVisible(bool(notes))

    def _maj_temperature(self) -> None:
        self.label_temperature.setText(f"{self.temperature.value() / 100:.2f}")
        self._maj_avertissement_temperature()

    def _maj_tonalite_libre(self, texte: str) -> None:
        autre = musique()["tonalite_autre"]
        self.tonalite_libre.setVisible(lire_combo(self.tonalite) == autre or texte == autre)

    def _maj_tempo(self, *_args) -> None:
        if not self.fourchette.isChecked():
            self.note_tempo.clear()
            self.note_tempo.setVisible(False)
            return
        mini = int(self.tempo_min.value())
        maxi = int(self.tempo_max.value())
        if int(self.bpm.value()) <= 0:
            texte = "Indiquez un BPM. Sans tempo, la fourchette n'est pas utilisée."
        elif mini <= 0 or maxi <= 0:
            texte = "Indiquez le tempo minimum et le tempo maximum."
        elif mini > maxi:
            texte = "Le minimum est plus grand que le maximum."
        else:
            texte = ""
        self.note_tempo.setText(texte)
        self.note_tempo.setVisible(bool(texte))

    def _afficher_audace(self, valeur: str) -> None:
        index = self.audace.findData(niveau_audace(valeur))
        if index >= 0:
            self.audace.setCurrentIndex(index)

    def _basculer_voix_sans_paroles(self, coche: bool) -> None:
        if coche and self.instrumental.isChecked():
            self.instrumental.setChecked(False)

    def _basculer_instrumental(self, coche: bool) -> None:
        if coche and self.voix_sans_paroles.isChecked():
            self.voix_sans_paroles.blockSignals(True)
            self.voix_sans_paroles.setChecked(False)
            self.voix_sans_paroles.blockSignals(False)
        self.groupe_voix.setVisible(not coche)
        self.note_instrumental.setVisible(coche)
        self.structure.definir_instrumental(coche)
        self.bouton_paroles.setText(
            "Régénérer la structure" if coche else "Régénérer les paroles"
        )
        index = self.choix_apercu.findData("paroles")
        if index >= 0:
            self.choix_apercu.setItemText(
                index,
                "Structure instrumentale" if coche else "Paroles",
            )
        self.resultats.definir_instrumental(coche)
        if self.choix_apercu.currentData() == "paroles":
            self.actualiser_apercu()

    def _maj_cout_morceau(self, resultat: ResultatGeneration) -> None:
        cout = resultat.cout_usd
        if cout is None:
            self.cout_morceau.clear()
            self.cout_morceau.setToolTip("")
            self.cout_morceau.setVisible(False)
            return
        nom = resultat.fournisseur or self.fournisseur()
        self.cout_morceau.setText(f"Coût réel : {formater_cout(cout)} · {nom}")
        self.cout_morceau.setVisible(True)
        config = {}
        if nom in fournisseurs():
            try:
                config = obtenir_fournisseur(nom)
            except KeyError:
                config = {}
        morceaux = []
        if config.get("note_prix"):
            morceaux.append(str(config["note_prix"]))
        date = date_tarifs(config)
        if date:
            morceaux.append(f"Tarifs du {date}")
        self.cout_morceau.setToolTip("\n".join(morceaux))

    def _maj_note_fournisseur(self) -> None:
        nom = self.fournisseur()
        note = ""
        if nom in fournisseurs():
            note = obtenir_fournisseur(nom).get("note_prix") or ""
        self.note_prix.setText(note)
        self.note_prix.setVisible(False)
        self.note_prix.setToolTip(note)
        self._maj_cout_estime()
        self._maj_avertissement_temperature()
        self.fournisseur_change.emit(nom)

    def _maj_avertissement_temperature(self) -> None:
        if self.fournisseur() == "xAI" and self.temperature.value() > 100:
            self.note_temperature.setText(
                "Pour xAI, la température envoyée sera ramenée à 1,00. Le curseur ne change pas."
            )
            self.note_temperature.setVisible(True)
        else:
            self.note_temperature.clear()
            self.note_temperature.setVisible(False)
