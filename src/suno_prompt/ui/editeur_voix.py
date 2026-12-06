"""Onglet Voix : une carte par voix déclarée, et les valeurs hors catalogue."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.modeles import VoixNommee
from ..core.voix import (
    categories_facon,
    categories_qui,
    categories_timbres,
    cle_disponible,
    cle_est_choeur,
    libelle_voix,
)
from .controles import ComboFixe
from .selecteur import SelecteurCategories


def _propre(valeur) -> str:
    return " ".join(str(valeur or "").split())


class ListeValeurs(QWidget):
    """Valeurs ajoutées une par une. Une virgule dans le texte ne coupe pas la valeur."""

    modifie = Signal()

    def __init__(self, categories: dict | None = None, parent=None):
        super().__init__(parent)
        self._categories = categories
        self._valeurs: list[str] = []
        self._garde = False
        self._lignes = QVBoxLayout()
        self._lignes.setContentsMargins(0, 0, 0, 0)
        self._lignes.setSpacing(4)
        self.autre = QLineEdit()
        self.autre.setPlaceholderText("Autre valeur")
        self.autre.setMinimumWidth(0)
        ajouter = QPushButton("Ajouter")
        ajouter.clicked.connect(self._ajouter_autre)
        self.autre.returnPressed.connect(self._ajouter_autre)
        ligne = QHBoxLayout()
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.addWidget(self.autre, 1)
        ligne.addWidget(ajouter)
        if categories is not None:
            choisir = QPushButton("Choisir")
            choisir.clicked.connect(self._choisir)
            ligne.addWidget(choisir)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.setSpacing(4)
        disposition.addLayout(self._lignes)
        disposition.addLayout(ligne)
        self._peindre()

    def valeurs(self) -> list[str]:
        return list(self._valeurs)

    def definir(self, valeurs) -> None:
        self._valeurs = []
        for valeur in valeurs or []:
            texte = _propre(valeur)
            if texte and texte not in self._valeurs:
                self._valeurs.append(texte)
        self._peindre()

    def _ajouter_autre(self) -> None:
        texte = _propre(self.autre.text())
        self.autre.clear()
        if not texte or texte in self._valeurs:
            return
        self._valeurs.append(texte)
        self._peindre()
        self.modifie.emit()

    def _retirer(self, valeur: str) -> None:
        self._valeurs = [item for item in self._valeurs if item != valeur]
        self._peindre()
        self.modifie.emit()

    def _peindre(self) -> None:
        while self._lignes.count():
            element = self._lignes.takeAt(0)
            widget = element.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for valeur in self._valeurs:
            ligne = QHBoxLayout()
            ligne.setContentsMargins(0, 0, 0, 0)
            etiquette = QLabel(valeur)
            etiquette.setWordWrap(True)
            etiquette.setMinimumWidth(0)
            retirer = QPushButton("Retirer")
            retirer.setToolTip("Retirer cette valeur")
            retirer.clicked.connect(lambda _coche=False, nom=valeur: self._retirer(nom))
            conteneur = QWidget()
            ligne.addWidget(etiquette, 1)
            ligne.addWidget(retirer)
            conteneur.setLayout(ligne)
            self._lignes.addWidget(conteneur)

    def _choisir(self) -> None:
        if not self._categories:
            return
        dialogue = QDialog(self)
        dialogue.setWindowTitle("Choisir")
        selecteur = SelecteurCategories(self._categories, "Ajouter des valeurs libres")
        selecteur.definir(self._valeurs)
        boutons = QHBoxLayout()
        annuler = QPushButton("Annuler")
        valider = QPushButton("Choisir")
        annuler.clicked.connect(dialogue.reject)
        valider.clicked.connect(dialogue.accept)
        boutons.addStretch(1)
        boutons.addWidget(annuler)
        boutons.addWidget(valider)
        disposition = QVBoxLayout(dialogue)
        disposition.addWidget(selecteur)
        disposition.addLayout(boutons)
        dialogue.resize(440, 520)
        if dialogue.exec() != QDialog.DialogCode.Accepted:
            return
        choisis = list(selecteur.valeurs())
        for valeur in self._valeurs:
            if "," in valeur and valeur not in choisis:
                choisis.append(valeur)
        self.definir(choisis)
        self.modifie.emit()


class CarteVoix(QFrame):
    """Une voix déclarée. La clé n'est pas affichée."""

    modifie = Signal()
    retiree = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("carte_voix")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setMinimumWidth(0)
        self.cle = ""
        self.figee = False
        self.groupe = False
        self.numero = 0
        self._balise_copiee = False
        self._garde = False

        self.titre = QLabel("Voix")
        self.titre.setObjectName("titre_section")
        self.titre.setWordWrap(True)
        self.titre.setMinimumWidth(0)
        self.sous_titre = QLabel("Voix de groupe")
        self.sous_titre.setObjectName("discret")
        self.sous_titre.setWordWrap(True)
        retirer = QPushButton("Retirer")
        retirer.clicked.connect(lambda: self.retiree.emit(self))

        self.nom = QLineEdit()
        self.nom.setPlaceholderText("Nom du personnage, facultatif")
        self.nom.setMinimumWidth(0)
        self.balise = QLineEdit()
        self.balise.setPlaceholderText("Mot court")
        self.balise.setMinimumWidth(0)
        self.qui = ComboFixe()
        self.qui.setMinimumWidth(0)
        self.qui.addItem("—", "")
        for categorie, noms in categories_qui().items():
            self.qui.addItem(categorie, "")
            entete = self.qui.model().item(self.qui.count() - 1)
            if entete is not None:
                entete.setEnabled(False)
            for nom in noms:
                self.qui.addItem(nom, nom)
        self.qui_autre = QLineEdit()
        self.qui_autre.setPlaceholderText("Autre")
        self.qui_autre.setMinimumWidth(0)
        self.facon = ListeValeurs(categories_facon())
        self.timbres = ListeValeurs(categories_timbres())
        self.techniques = ListeValeurs()
        self.effets = ListeValeurs()
        self.libre = QLineEdit()
        self.libre.setPlaceholderText("Indication libre, en anglais")
        self.libre.setMinimumWidth(0)

        entete_ligne = QHBoxLayout()
        entete_ligne.addWidget(self.titre, 1)
        entete_ligne.addWidget(retirer)
        formulaire = QFormLayout()
        formulaire.setContentsMargins(0, 0, 0, 0)
        formulaire.addRow("Nom", self.nom)
        formulaire.addRow("Balise", self.balise)
        formulaire.addRow("Qui", self.qui)
        formulaire.addRow("Autre", self.qui_autre)
        formulaire.addRow("Façon", self.facon)
        formulaire.addRow("Timbres", self.timbres)
        formulaire.addRow("Techniques", self.techniques)
        formulaire.addRow("Effets", self.effets)
        formulaire.addRow("Libre (anglais)", self.libre)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(8, 8, 8, 8)
        disposition.setSpacing(6)
        disposition.addLayout(entete_ligne)
        disposition.addWidget(self.sous_titre)
        disposition.addLayout(formulaire)

        self.nom.textChanged.connect(self._sur_nom)
        self.balise.textChanged.connect(self._sur_balise)
        self.qui.currentIndexChanged.connect(self._sur_qui_combo)
        self.qui_autre.textChanged.connect(self._sur_qui_autre)
        self.facon.modifie.connect(self.modifie.emit)
        self.timbres.modifie.connect(self.modifie.emit)
        self.techniques.modifie.connect(self.modifie.emit)
        self.effets.modifie.connect(self.modifie.emit)
        self.libre.textChanged.connect(self.modifie.emit)
        self.rafraichir_titre()

    def qui_texte(self) -> str:
        libre = _propre(self.qui_autre.text())
        if libre:
            return libre
        return _propre(self.qui.currentData() or "")

    def vers_voix(self) -> VoixNommee:
        voix = VoixNommee(
            cle=self.cle,
            nom=_propre(self.nom.text()),
            balise=_propre(self.balise.text()),
            qui=self.qui_texte(),
            facon=self.facon.valeurs(),
            timbres=self.timbres.valeurs(),
            libre=_propre(self.libre.text()),
            techniques=self.techniques.valeurs(),
            effets=self.effets.valeurs(),
            effectif="plusieurs" if self.groupe else "",
        )
        voix.numero_affiche = self.numero
        return voix

    def etat(self) -> dict:
        voix = self.vers_voix()
        return {
            "cle": self.cle,
            "nom": voix.nom,
            "qui": voix.qui,
            "balise": voix.balise,
            "facon": list(voix.facon),
            "timbres": list(voix.timbres),
            "techniques": list(voix.techniques),
            "effets": list(voix.effets),
            "libre": voix.libre,
            "effectif": voix.effectif,
            "libelle": self.libelle(),
            "groupe": self.groupe,
            "figee": self.figee,
            "numero": self.numero,
        }

    def libelle(self) -> str:
        return libelle_voix(self.vers_voix(), self.numero)

    def rafraichir_titre(self) -> None:
        self.titre.setText(self.libelle())
        montrer = self.groupe and self.libelle() != "Voix de groupe"
        self.sous_titre.setVisible(montrer)

    def remplir(self, voix: VoixNommee, *, balise_deja_posee: bool) -> None:
        self._garde = True
        try:
            self.nom.setText(voix.nom or "")
            self.balise.setText(voix.balise or "")
            self._poser_qui(voix.qui or "")
            self.facon.definir(voix.facon)
            self.timbres.definir(voix.timbres)
            self.techniques.definir(voix.techniques)
            self.effets.definir(voix.effets)
            self.libre.setText(voix.libre or "")
            self._balise_copiee = balise_deja_posee or bool(_propre(voix.balise))
        finally:
            self._garde = False
        self.rafraichir_titre()

    def definir_champs(self, *, nom=None, qui=None, balise=None) -> None:
        self._garde = True
        try:
            if nom is not None:
                self.nom.setText(nom)
            if balise is not None:
                self.balise.setText(balise)
                self._balise_copiee = True
            if qui is not None:
                self._poser_qui(qui)
        finally:
            self._garde = False
        if nom is not None:
            self._copier_balise_si_vide()
        self.rafraichir_titre()
        self.modifie.emit()

    def _poser_qui(self, valeur: str) -> None:
        texte = _propre(valeur)
        index = self.qui.findData(texte) if texte else 0
        if texte and index > 0:
            self.qui.setCurrentIndex(index)
            self.qui_autre.clear()
            return
        self.qui.setCurrentIndex(0)
        self.qui_autre.setText(texte)

    def _sur_nom(self, *_args) -> None:
        if self._garde:
            return
        self._copier_balise_si_vide()
        self.rafraichir_titre()
        self.modifie.emit()

    def _copier_balise_si_vide(self) -> None:
        nom = _propre(self.nom.text())
        if not nom or self._balise_copiee or _propre(self.balise.text()):
            return
        self._garde = True
        self.balise.setText(nom)
        self._garde = False
        self._balise_copiee = True

    def _sur_balise(self, *_args) -> None:
        if self._garde:
            return
        self._balise_copiee = True
        self.modifie.emit()

    def _sur_qui_combo(self, *_args) -> None:
        if self._garde:
            return
        if _propre(self.qui.currentData() or ""):
            self._garde = True
            self.qui_autre.clear()
            self._garde = False
        self.rafraichir_titre()
        self.modifie.emit()

    def _sur_qui_autre(self, *_args) -> None:
        if self._garde:
            return
        if _propre(self.qui_autre.text()):
            self._garde = True
            self.qui.setCurrentIndex(0)
            self._garde = False
        self.rafraichir_titre()
        self.modifie.emit()


class EditeurVoix(QWidget):
    """Liste des voix déclarées. L'écran est la source du modèle."""

    modifie = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("editeur_voix")
        self.setMinimumWidth(0)
        self._cartes: list[CarteVoix] = []
        self._ensemble: list[str] = []
        self._hors: list[str] = []
        self._prochain_numero = 1
        self._silence = False

        self.bouton_voix = QPushButton("Ajouter une voix")
        self.bouton_groupe = QPushButton("Ajouter une voix de groupe")
        self.bouton_voix.clicked.connect(lambda: self.ajouter_voix())
        self.bouton_groupe.clicked.connect(lambda: self.ajouter_voix(groupe=True))
        self.plusieurs = QLabel("Plusieurs voix")
        self.plusieurs.setObjectName("plusieurs_voix")
        self.plusieurs.setVisible(False)
        self.vide = QLabel("Aucune voix déclarée.")
        self.vide.setObjectName("discret")
        self.vide.setWordWrap(True)
        self._zone_cartes = QVBoxLayout()
        self._zone_cartes.setContentsMargins(0, 0, 0, 0)
        self._zone_cartes.setSpacing(8)
        self.titre_hors = QLabel("Hors catalogue")
        self.titre_hors.setObjectName("titre_section")
        self._zone_hors = QVBoxLayout()
        self._zone_hors.setContentsMargins(0, 0, 0, 0)
        self._zone_hors.setSpacing(4)

        boutons = QHBoxLayout()
        boutons.addWidget(self.bouton_voix)
        boutons.addWidget(self.bouton_groupe)
        boutons.addStretch(1)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.setSpacing(8)
        disposition.addLayout(boutons)
        disposition.addWidget(self.plusieurs)
        disposition.addWidget(self.vide)
        disposition.addLayout(self._zone_cartes)
        disposition.addWidget(self.titre_hors)
        disposition.addLayout(self._zone_hors)
        self._maj_chrome()

    def est_vide(self) -> bool:
        return not self._cartes and not self._hors

    def cartes(self) -> list[dict]:
        return [carte.etat() for carte in self._cartes]

    def cles(self) -> set[str]:
        return {carte.cle for carte in self._cartes if carte.cle}

    def voix(self) -> list[VoixNommee]:
        return [carte.vers_voix() for carte in self._cartes]

    def ensemble(self) -> list[str]:
        return list(self._ensemble)

    def hors(self) -> list[str]:
        return list(self._hors)

    def definir_ensemble(self, ensemble: list[str]) -> None:
        self._ensemble = list(ensemble or [])
        self._maj_chrome()

    def ajouter_voix(self, nom: str = "", qui: str = "", balise: str = "", groupe: bool = False) -> str:
        """Ajoute une voix et renvoie sa clé. Une voix de groupe déjà là n'est pas dupliquée."""
        if groupe and any(carte.groupe for carte in self._cartes):
            return next(carte.cle for carte in self._cartes if carte.groupe)
        carte = CarteVoix()
        carte.groupe = groupe
        carte.numero = 0 if groupe else self._prendre_numero()
        carte.remplir(
            VoixNommee(
                nom=_propre(nom),
                qui=_propre(qui),
                balise=_propre(balise),
                effectif="plusieurs" if groupe else "",
            ),
            balise_deja_posee=bool(_propre(balise)),
        )
        if _propre(nom) and not _propre(balise):
            carte._copier_balise_si_vide()
        self._brancher(carte)
        self._cartes.append(carte)
        self._zone_cartes.addWidget(carte)
        self._recalculer_cles()
        self._maj_chrome()
        self._emettre()
        return carte.cle

    def definir_carte(self, cle: str, *, nom=None, qui=None, balise=None) -> None:
        """Modifie une carte déjà affichée. La clé ne change que si elle n'est pas figée."""
        for carte in self._cartes:
            if carte.cle == cle:
                carte.definir_champs(nom=nom, qui=qui, balise=balise)
                return

    def retirer_voix(self, cle: str) -> None:
        for carte in list(self._cartes):
            if carte.cle == cle:
                self._retirer_carte(carte)
                return

    def retirer_hors(self, valeur: str) -> None:
        self._hors = [item for item in self._hors if item != valeur]
        self._peindre_hors()
        self._emettre()

    def figer_cles(self, cles: set[str]) -> None:
        """Une clé citée le reste, même si on la décoche ensuite."""
        for carte in self._cartes:
            if carte.cle and carte.cle in cles:
                carte.figee = True

    def afficher(self, voix, ensemble, hors, *, figer: bool = True) -> None:
        self._silence = True
        try:
            self._vider_cartes()
            self._prochain_numero = 1
            self._ensemble = list(ensemble or [])
            self._hors = [_propre(item) for item in hors or [] if _propre(item)]
            for personne in voix or []:
                carte = CarteVoix()
                carte.groupe = personne.effectif == "plusieurs"
                carte.figee = figer
                carte.cle = personne.cle
                carte.numero = 0 if carte.groupe else self._prendre_numero()
                carte.remplir(personne, balise_deja_posee=bool(_propre(personne.balise)))
                self._brancher(carte)
                self._cartes.append(carte)
                self._zone_cartes.addWidget(carte)
            self._recalculer_cles()
            self._peindre_hors()
            self._maj_chrome()
        finally:
            self._silence = False
        self._emettre()

    def vider(self) -> None:
        self._silence = True
        try:
            self._vider_cartes()
            self._ensemble = []
            self._hors = []
            self._prochain_numero = 1
            self._peindre_hors()
            self._maj_chrome()
        finally:
            self._silence = False
        self._emettre()

    def _brancher(self, carte: CarteVoix) -> None:
        carte.modifie.connect(self._sur_carte)
        carte.retiree.connect(self._retirer_carte)

    def _prendre_numero(self) -> int:
        numero = self._prochain_numero
        self._prochain_numero += 1
        return numero

    def _vider_cartes(self) -> None:
        for carte in self._cartes:
            carte.setParent(None)
            carte.deleteLater()
        self._cartes = []

    def _retirer_carte(self, carte: CarteVoix) -> None:
        if carte not in self._cartes:
            return
        self._cartes.remove(carte)
        carte.setParent(None)
        carte.deleteLater()
        self._recalculer_cles()
        self._maj_chrome()
        self._emettre()

    def _sur_carte(self) -> None:
        self._recalculer_cles()
        for carte in self._cartes:
            carte.rafraichir_titre()
        self._maj_chrome()
        self._emettre()

    def _recalculer_cles(self) -> None:
        prises = {carte.cle for carte in self._cartes if carte.figee and carte.cle}
        ordre = list(enumerate(self._cartes))

        def priorite(paire):
            index, carte = paire
            if carte.figee:
                return (4, index)
            if carte.groupe:
                return (0, index)
            if _propre(carte.nom.text()):
                return (1, index)
            if carte.qui_texte():
                return (2, index)
            return (3, index)

        for _index, carte in sorted(ordre, key=priorite):
            if carte.figee and carte.cle:
                continue
            if carte.groupe:
                carte.cle = cle_disponible("choeur", prises)
            else:
                souhait = _propre(carte.nom.text()) or carte.qui_texte() or "voix"
                bloquees = set(prises)
                if cle_est_choeur(souhait):
                    bloquees.add(souhait)
                    bloquees.add("choeur")
                carte.cle = cle_disponible(souhait, bloquees)
            prises.add(carte.cle)

    def _maj_chrome(self) -> None:
        solistes = [carte for carte in self._cartes if not carte.groupe]
        self.plusieurs.setVisible(len(solistes) >= 2)
        self.vide.setVisible(not self._cartes)
        self.bouton_groupe.setEnabled(not any(carte.groupe for carte in self._cartes))
        self.titre_hors.setVisible(bool(self._hors))

    def _peindre_hors(self) -> None:
        while self._zone_hors.count():
            element = self._zone_hors.takeAt(0)
            widget = element.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for valeur in self._hors:
            ligne = QHBoxLayout()
            etiquette = QLabel(valeur)
            etiquette.setWordWrap(True)
            etiquette.setMinimumWidth(0)
            retirer = QPushButton("Retirer")
            retirer.clicked.connect(lambda _coche=False, nom=valeur: self.retirer_hors(nom))
            conteneur = QWidget()
            ligne.addWidget(etiquette, 1)
            ligne.addWidget(retirer)
            conteneur.setLayout(ligne)
            self._zone_hors.addWidget(conteneur)
        self.titre_hors.setVisible(bool(self._hors))

    def _emettre(self) -> None:
        if not self._silence:
            self.modifie.emit()
