"""Résultats : titre, paroles, traduction, style, copies et compteur 1000."""

from __future__ import annotations

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.catalogues import max_caracteres_style
from ..core.modeles import ResultatGeneration
from .apercu import formater_usage, paquet_suno
from .theme import couleur_compteur


class DialogueVersions(QDialog):
    """Choisir une version pour la restaurer ou la comparer à la courante."""

    def __init__(self, historique, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Versions")
        self._historique = historique
        self.action = None
        self.liste = QListWidget()
        for index, version in enumerate(historique.versions):
            marque = " · courante" if index == historique.curseur else ""
            self.liste.addItem(f"{version.date} — {version.libelle}{marque}")
        if historique.curseur >= 0:
            self.liste.setCurrentRow(historique.curseur)
        restaurer = QPushButton("Restaurer")
        comparer = QPushButton("Comparer")
        fermer = QPushButton("Fermer")
        restaurer.clicked.connect(self._restaurer)
        comparer.clicked.connect(self._comparer)
        fermer.clicked.connect(self.reject)
        boutons = QHBoxLayout()
        boutons.addWidget(restaurer)
        boutons.addWidget(comparer)
        boutons.addStretch(1)
        boutons.addWidget(fermer)
        disposition = QVBoxLayout(self)
        disposition.addWidget(QLabel("Choisis une version de ce morceau."))
        disposition.addWidget(self.liste, 1)
        disposition.addLayout(boutons)
        self.resize(520, 360)

    def _index(self) -> int:
        return self.liste.currentRow()

    def _restaurer(self) -> None:
        index = self._index()
        if index < 0:
            return
        self.action = ("restaurer", index)
        self.accept()

    def _comparer(self) -> None:
        index = self._index()
        if index < 0 or index >= len(self._historique.versions):
            return
        choisi = self._historique.versions[index]
        courant = self._historique.courante()
        dialogue = QDialog(self)
        dialogue.setWindowTitle("Comparer")
        gauche = QPlainTextEdit()
        droite = QPlainTextEdit()
        gauche.setReadOnly(True)
        droite.setReadOnly(True)
        gauche.setPlainText(_texte_version(choisi))
        droite.setPlainText(_texte_version(courant) if courant is not None else "")
        ligne = QHBoxLayout()
        colonne_gauche = QVBoxLayout()
        colonne_droite = QVBoxLayout()
        colonne_gauche.addWidget(QLabel(choisi.libelle or "Version choisie"))
        colonne_gauche.addWidget(gauche)
        colonne_droite.addWidget(QLabel("Version courante"))
        colonne_droite.addWidget(droite)
        ligne.addLayout(colonne_gauche)
        ligne.addLayout(colonne_droite)
        fermer = QPushButton("Fermer")
        fermer.clicked.connect(dialogue.accept)
        disposition = QVBoxLayout(dialogue)
        disposition.addLayout(ligne)
        disposition.addWidget(fermer)
        dialogue.resize(760, 480)
        dialogue.exec()


def _texte_version(version) -> str:
    if version is None:
        return ""
    return (
        "Style :\n"
        + (version.prompt_style or "")
        + "\n\nParoles :\n"
        + (version.paroles or "")
    )


class ZoneGrandissante(QPlainTextEdit):
    """Le texte grandit avec la fenêtre au lieu d'imposer sa propre hauteur."""

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(48)

    def sizeHint(self) -> QSize:
        return QSize(240, 72)

    def minimumSizeHint(self) -> QSize:
        return QSize(80, 48)


class PanneauResultats(QWidget):
    annuler_version = Signal()
    retablir_version = Signal()
    ouvrir_versions = Signal()

    def __init__(self):
        super().__init__()
        self._peut_annuler = False
        self._peut_retablir = False
        self._occupe = False
        self.titre = QLineEdit()
        self.titre.setPlaceholderText("Titre de la chanson")
        self.paroles = ZoneGrandissante()
        self.paroles.setPlaceholderText("Les paroles s'afficheront ici.")
        self.traduction = ZoneGrandissante()
        self.traduction.setPlaceholderText("Traduction française.")
        self.traduction.setMinimumHeight(36)
        self.style = ZoneGrandissante()
        self.style.setPlaceholderText("Le prompt de style Suno s'affichera ici.")
        self.style.setMinimumHeight(40)
        self.compteur = QLabel("0 / 1000")
        self.compteur.setObjectName("compteur_style")
        self.compte_paroles = QLabel("0 caractère")
        self.compte_traduction = QLabel("0 caractère")
        self.usage = QLabel(formater_usage(None, None))
        self.usage.setWordWrap(True)
        self.titre_sauvegarde = QLineEdit()
        self.titre_sauvegarde.setPlaceholderText("Titre de la sauvegarde")
        self.style.textChanged.connect(self._maj_style)
        self.paroles.textChanged.connect(
            lambda: self._maj_compte(self.paroles, self.compte_paroles)
        )
        self.traduction.textChanged.connect(
            lambda: self._maj_compte(self.traduction, self.compte_traduction)
        )

        self.bouton_tout = QPushButton("Tout copier pour Suno")
        self.bouton_tout.clicked.connect(self.copier_tout)
        self.copie = None

        self.copier_titre = QPushButton("Copier")
        self.copier_titre.setObjectName("copier_titre")
        self.copier_paroles = QPushButton("Copier")
        self.copier_paroles.setObjectName("copier_paroles")
        self.copier_style = QPushButton("Copier le prompt de style")
        self.copier_style.setObjectName("copier_style")

        self.bouton_annuler_version = QPushButton("Version précédente")
        self.bouton_annuler_version.setObjectName("bouton_annuler_version")
        self.bouton_annuler_version.setToolTip(
            "Revenir à la version précédente de ce morceau."
        )
        self.bouton_retablir_version = QPushButton("Rétablir la version")
        self.bouton_retablir_version.setObjectName("bouton_retablir_version")
        self.bouton_retablir_version.setToolTip("Rétablir la version qui vient d'être annulée.")
        self.bouton_versions = QPushButton("Versions…")
        self.bouton_versions.setObjectName("bouton_versions")
        self.bouton_annuler_version.clicked.connect(self.annuler_version.emit)
        self.bouton_retablir_version.clicked.connect(self.retablir_version.emit)
        self.bouton_versions.clicked.connect(self.ouvrir_versions.emit)
        self.bouton_annuler_version.setEnabled(False)
        self.bouton_retablir_version.setEnabled(False)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.setSpacing(4)
        ligne_versions = QHBoxLayout()
        ligne_versions.addWidget(self.bouton_annuler_version)
        ligne_versions.addWidget(self.bouton_retablir_version)
        ligne_versions.addWidget(self.bouton_versions)
        ligne_versions.addStretch(1)
        disposition.addLayout(ligne_versions)
        disposition.addLayout(self._ligne("Titre", self.titre, self.titre.text, self.copier_titre))
        note_titre = QLabel("C'est le titre copié dans Suno.")
        note_titre.setObjectName("discret")
        note_titre.setWordWrap(True)
        disposition.addWidget(note_titre)
        self.label_paroles = QLabel("Paroles")
        disposition.addWidget(self.label_paroles)
        disposition.addWidget(self.paroles, 3)
        disposition.addLayout(self._barre(self.compte_paroles, self.paroles, self.copier_paroles))
        self.bloc_traduction = QWidget()
        trad = QVBoxLayout(self.bloc_traduction)
        trad.setContentsMargins(0, 0, 0, 0)
        trad.setSpacing(4)
        trad.addWidget(QLabel("Traduction française"))
        trad.addWidget(self.traduction, 1)
        trad.addLayout(self._barre(self.compte_traduction, self.traduction))
        self.bloc_traduction.setVisible(False)
        disposition.addWidget(self.bloc_traduction, 2)
        disposition.addWidget(QLabel("Prompt de style"))
        disposition.addWidget(self.style, 2)
        ligne_style = QHBoxLayout()
        ligne_style.addWidget(self.compteur)
        ligne_style.addStretch(1)
        self.copier_style.clicked.connect(
            lambda: self._copier(self.style.toPlainText(), "Prompt de style")
        )
        ligne_style.addWidget(self.copier_style)
        disposition.addLayout(ligne_style)
        note_style = QLabel("Dans le texte copié pour Suno, ce bloc s'appelle Style.")
        note_style.setObjectName("discret")
        note_style.setWordWrap(True)
        disposition.addWidget(note_style)
        disposition.addWidget(self.usage)
        disposition.addWidget(self.bouton_tout)
        formulaire = QFormLayout()
        formulaire.addRow("Titre de la sauvegarde", self.titre_sauvegarde)
        disposition.addLayout(formulaire)
        note_sauvegarde = QLabel("C'est le nom de cette chanson dans la bibliothèque.")
        note_sauvegarde.setObjectName("discret")
        note_sauvegarde.setWordWrap(True)
        disposition.addWidget(note_sauvegarde)
        self._maj_style()

    def _ligne(self, libelle, widget, lecteur, bouton):
        ligne = QHBoxLayout()
        ligne.addWidget(QLabel(libelle))
        ligne.addWidget(widget, 1)
        bouton.clicked.connect(lambda: self._copier(lecteur(), libelle))
        ligne.addWidget(bouton)
        return ligne

    def _barre(self, compteur, zone, bouton=None):
        ligne = QHBoxLayout()
        ligne.addWidget(compteur)
        ligne.addStretch(1)
        if bouton is None:
            bouton = QPushButton("Copier")
        bouton.clicked.connect(lambda: self._copier(zone.toPlainText(), "Texte"))
        ligne.addWidget(bouton)
        return ligne

    def definir_historique(self, peut_annuler: bool, peut_retablir: bool) -> None:
        self._peut_annuler = bool(peut_annuler)
        self._peut_retablir = bool(peut_retablir)
        self._appliquer_historique()

    def definir_occupe(self, occupe: bool) -> None:
        self._occupe = bool(occupe)
        self._appliquer_historique()

    def _appliquer_historique(self) -> None:
        libre = not self._occupe
        self.bouton_annuler_version.setEnabled(self._peut_annuler and libre)
        self.bouton_retablir_version.setEnabled(self._peut_retablir and libre)
        self.bouton_versions.setEnabled(libre)

    def definir_instrumental(self, instrumental: bool) -> None:
        if instrumental:
            self.label_paroles.setText("Structure instrumentale")
            self.paroles.setPlaceholderText("La structure instrumentale s'affichera ici.")
        else:
            self.label_paroles.setText("Paroles")
            self.paroles.setPlaceholderText("Les paroles s'afficheront ici.")

    def afficher(
        self,
        resultat: ResultatGeneration,
        langue: str,
        montrer_traduction: bool | None = None,
    ) -> None:
        self.titre.setText(resultat.titre_chanson or "")
        self.paroles.setPlainText(resultat.paroles or "")
        self.traduction.setPlainText(resultat.traduction or "")
        self.style.setPlainText(resultat.prompt_style or "")
        self.usage.setText(formater_usage(resultat.usage, resultat.cout_usd))
        if montrer_traduction is None:
            montrer_traduction = (langue or "Français").strip() != "Français"
        self.bloc_traduction.setVisible(bool(montrer_traduction))
        self._maj_style()
        self._maj_compte(self.paroles, self.compte_paroles)
        self._maj_compte(self.traduction, self.compte_traduction)

    def vider(self) -> None:
        self.afficher(ResultatGeneration(), "Français")
        self.titre_sauvegarde.clear()

    def etat_compteur(self) -> str:
        nombre = len(self.style.toPlainText())
        limite = max_caracteres_style()
        if nombre > limite:
            return "depasse"
        if nombre >= int(limite * 0.85):
            return "attention"
        return "ok"

    def _maj_style(self) -> None:
        nombre = len(self.style.toPlainText())
        limite = max_caracteres_style()
        self.compteur.setText(f"{nombre} / {limite}")
        self.compteur.setStyleSheet(
            f"color: {couleur_compteur(nombre, limite)}; font-weight: 700; background: transparent;"
        )

    def _maj_compte(self, zone: QPlainTextEdit, label: QLabel) -> None:
        nombre = len(zone.toPlainText())
        label.setText(f"{nombre} caractère" if nombre <= 1 else f"{nombre} caractères")

    def _copier(self, texte: str, libelle: str) -> None:
        QApplication.clipboard().setText(texte or "")
        if self.copie is not None:
            self.copie(f"{libelle} copié dans le presse-papiers.")

    def copier_tout(self) -> None:
        texte = paquet_suno(
            self.titre.text(),
            self.style.toPlainText(),
            self.paroles.toPlainText(),
        )
        self._copier(texte, "Titre, style et paroles")
