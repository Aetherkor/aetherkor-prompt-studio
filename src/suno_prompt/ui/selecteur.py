"""Cases à cocher par élément. Le titre d'une catégorie ne coche rien."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QLabel,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.catalogues import aplatir
from .controles import proteger_defilement


class SelecteurCategories(QWidget):
    modifie = Signal()

    def __init__(self, categories: dict, libelle_libre: str):
        super().__init__()
        self._connus = set(aplatir(categories))
        self._garde = False
        self.filtre = QLineEdit()
        self.filtre.setPlaceholderText("Chercher…")
        self.arbre = QTreeWidget()
        self.arbre.setHeaderHidden(True)
        self.arbre.setMinimumHeight(180)
        self.arbre.setMaximumHeight(260)
        self.arbre.setUniformRowHeights(True)
        self.arbre.setDragEnabled(False)
        self.arbre.setAcceptDrops(False)
        proteger_defilement(self.arbre)
        for categorie, options in categories.items():
            parent = QTreeWidgetItem([categorie])
            parent.setData(0, Qt.ItemDataRole.UserRole, categorie)
            parent.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            for option in options:
                enfant = QTreeWidgetItem([option])
                enfant.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                enfant.setCheckState(0, Qt.CheckState.Unchecked)
                parent.addChild(enfant)
            self.arbre.addTopLevelItem(parent)
        self.arbre.itemChanged.connect(self._sur_item)
        self.libre_coche = QCheckBox(libelle_libre)
        self.libre = QLineEdit()
        self.libre.setPlaceholderText("Plusieurs valeurs, séparées par des virgules")
        self.libre.setVisible(False)
        self.libre_coche.toggled.connect(self.libre.setVisible)
        self.libre.textChanged.connect(self._sur_libre)
        self.libre_coche.toggled.connect(self._sur_libre)
        self.filtre.textChanged.connect(self._filtrer)
        note = QLabel("Cochez chaque élément. Le titre de la catégorie ne sélectionne rien.")
        note.setObjectName("discret")
        note.setWordWrap(True)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(self.filtre)
        disposition.addWidget(note)
        disposition.addWidget(self.arbre)
        disposition.addWidget(self.libre_coche)
        disposition.addWidget(self.libre)

    def valeurs(self) -> list[str]:
        choisis = []
        for i in range(self.arbre.topLevelItemCount()):
            parent = self.arbre.topLevelItem(i)
            for j in range(parent.childCount()):
                enfant = parent.child(j)
                if enfant.checkState(0) == Qt.CheckState.Checked:
                    choisis.append(enfant.text(0))
        if self.libre_coche.isChecked():
            for part in self.libre.text().split(","):
                texte = part.strip()
                if texte and texte not in choisis:
                    choisis.append(texte)
        return choisis

    def definir(self, valeurs: list[str]) -> None:
        voulus = []
        for valeur in valeurs or []:
            texte = str(valeur).strip()
            if texte and texte not in voulus:
                voulus.append(texte)
        autres = [valeur for valeur in voulus if valeur not in self._connus]
        self._garde = True
        try:
            for i in range(self.arbre.topLevelItemCount()):
                parent = self.arbre.topLevelItem(i)
                for j in range(parent.childCount()):
                    enfant = parent.child(j)
                    etat = (
                        Qt.CheckState.Checked
                        if enfant.text(0) in voulus
                        else Qt.CheckState.Unchecked
                    )
                    enfant.setCheckState(0, etat)
                self._maj_compteur(parent)
            self.libre_coche.setChecked(bool(autres))
            self.libre.setText(", ".join(autres))
        finally:
            self._garde = False
        self.modifie.emit()

    def vider(self) -> None:
        self.definir([])
        self.filtre.clear()

    def _sur_libre(self, *_args) -> None:
        if not self._garde:
            self.modifie.emit()

    def _sur_item(self, item: QTreeWidgetItem, _colonne: int) -> None:
        if self._garde or item.parent() is None:
            return
        self._garde = True
        try:
            self._maj_compteur(item.parent())
        finally:
            self._garde = False
        self.modifie.emit()

    def _maj_compteur(self, parent: QTreeWidgetItem) -> None:
        nom = str(parent.data(0, Qt.ItemDataRole.UserRole) or parent.text(0))
        nombre = 0
        for i in range(parent.childCount()):
            if parent.child(i).checkState(0) == Qt.CheckState.Checked:
                nombre += 1
        parent.setText(0, nom if nombre == 0 else f"{nom} ({nombre})")
        if nombre:
            parent.setExpanded(True)

    def _filtrer(self, texte: str) -> None:
        cherche = texte.strip().lower()
        for i in range(self.arbre.topLevelItemCount()):
            parent = self.arbre.topLevelItem(i)
            nom = str(parent.data(0, Qt.ItemDataRole.UserRole) or "").lower()
            categorie_ok = bool(cherche) and cherche in nom
            visible = False
            for j in range(parent.childCount()):
                enfant = parent.child(j)
                ok = (not cherche) or categorie_ok or cherche in enfant.text(0).lower()
                enfant.setHidden(not ok)
                visible = visible or ok
            parent.setHidden(not visible)
            if cherche and visible:
                parent.setExpanded(True)
