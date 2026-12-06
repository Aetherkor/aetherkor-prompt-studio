"""Contrôles qui laissent défiler la page, et boîtes de confirmation en français."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QMessageBox,
    QScrollArea,
    QSlider,
    QSpinBox,
    QWidget,
)


def _transmettre_molette(widget: QWidget, event) -> None:
    """Ignore la molette sur le contrôle et la donne à la zone de défilement.

    Sans cela, Qt change la valeur du menu, du nombre ou du curseur
    qui se trouve sous la souris pendant que l'on descend la page.
    """
    event.ignore()
    parent = widget.parentWidget()
    zone = None
    while parent is not None:
        if isinstance(parent, QScrollArea):
            zone = parent
            break
        parent = parent.parentWidget()
    if zone is None:
        return
    cible = zone.viewport()
    if cible is None or cible is widget:
        return
    QApplication.sendEvent(cible, event)


class FiltreDefilement(QObject):
    """Une liste ne garde la molette que si elle a elle-même quelque chose à défiler."""

    def __init__(self, zone: QAbstractScrollArea):
        super().__init__(zone)
        self.zone = zone

    def eventFilter(self, obj, event) -> bool:
        if event.type() != QEvent.Type.Wheel or obj is not self.zone.viewport():
            return False
        barre = self.zone.verticalScrollBar()
        avant = barre.value()
        QAbstractScrollArea.wheelEvent(self.zone, event)
        if barre.value() != avant:
            return True
        _transmettre_molette(self.zone, event)
        return True


def proteger_defilement(zone: QAbstractScrollArea) -> None:
    if getattr(zone, "_filtre_defilement", None) is not None:
        return
    filtre = FiltreDefilement(zone)
    zone._filtre_defilement = filtre
    zone.viewport().installEventFilter(filtre)


class FiltreMolette(QObject):
    """La ligne d'édition interne d'un menu ou d'un nombre reçoit parfois la molette."""

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Wheel and isinstance(obj, QWidget):
            _transmettre_molette(obj, event)
            return True
        return False


def _proteger_ligne(widget) -> None:
    ligne = widget.lineEdit() if hasattr(widget, "lineEdit") else None
    if ligne is None or getattr(widget, "_ligne_protegee", None) is ligne:
        return
    filtre = getattr(widget, "_filtre_molette", None)
    if filtre is None:
        filtre = FiltreMolette(widget)
        widget._filtre_molette = filtre
    ligne.installEventFilter(filtre)
    widget._ligne_protegee = ligne


class ComboFixe(QComboBox):
    def setEditable(self, editable: bool) -> None:
        super().setEditable(editable)
        _proteger_ligne(self)

    def showEvent(self, event) -> None:
        _proteger_ligne(self)
        super().showEvent(event)

    def wheelEvent(self, event) -> None:
        _transmettre_molette(self, event)


class SpinFixe(QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        _proteger_ligne(self)

    def showEvent(self, event) -> None:
        _proteger_ligne(self)
        super().showEvent(event)

    def wheelEvent(self, event) -> None:
        _transmettre_molette(self, event)


class SpinDoubleFixe(QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        _proteger_ligne(self)

    def showEvent(self, event) -> None:
        _proteger_ligne(self)
        super().showEvent(event)

    def wheelEvent(self, event) -> None:
        _transmettre_molette(self, event)


class CurseurFixe(QSlider):
    def wheelEvent(self, event) -> None:
        _transmettre_molette(self, event)


def remplir_combo(combo: QComboBox, valeurs, libelle) -> None:
    combo.clear()
    for valeur in valeurs:
        texte = "" if valeur is None else str(valeur)
        combo.addItem(libelle(texte), texte)


def lire_combo(combo: QComboBox) -> str:
    """Valeur stockée. Le texte affiché peut être une traduction."""
    texte = combo.currentText()
    index = combo.currentIndex()
    if index >= 0 and combo.itemText(index) == texte:
        data = combo.itemData(index)
        if isinstance(data, str) and data != "":
            return data
    return texte.strip()


_ROLE_HORS_LISTE = Qt.ItemDataRole.UserRole + 1


def _retirer_hors_liste(combo: QComboBox, garder: str | None) -> None:
    """Retire les ajouts hors liste, sauf la valeur gardée. Les signaux restent bloqués."""
    combo.blockSignals(True)
    try:
        index = combo.count() - 1
        while index >= 0:
            if combo.itemData(index, _ROLE_HORS_LISTE) and combo.itemData(index) != garder:
                if combo.currentIndex() == index:
                    combo.setCurrentIndex(-1)
                combo.removeItem(index)
            index -= 1
    finally:
        combo.blockSignals(False)


def choisir_combo(combo: QComboBox, valeur: str, libelle=None) -> None:
    valeur = "" if valeur is None else str(valeur)
    if not valeur:
        combo.setCurrentIndex(-1)
        if combo.isEditable():
            combo.setEditText("")
        return
    for i in range(combo.count()):
        if combo.itemData(i) == valeur or combo.itemText(i) == valeur:
            _retirer_hors_liste(combo, garder=valeur)
            for j in range(combo.count()):
                if combo.itemData(j) == valeur or combo.itemText(j) == valeur:
                    combo.setCurrentIndex(j)
                    return
            return
    _retirer_hors_liste(combo, garder=None)
    affiche = libelle(valeur) if libelle else valeur
    combo.addItem(affiche, valeur)
    index = combo.count() - 1
    combo.setItemData(index, True, _ROLE_HORS_LISTE)
    combo.setCurrentIndex(index)


def confirmer(parent, titre: str, texte: str, oui: str = "Oui", non: str = "Non") -> bool:
    """Question en français. Échap et la touche Entrée choisissent l'annulation."""
    boite = QMessageBox(parent)
    boite.setIcon(QMessageBox.Icon.Question)
    boite.setWindowTitle(titre)
    boite.setText(texte)
    bouton_oui = boite.addButton(oui, QMessageBox.ButtonRole.YesRole)
    bouton_non = boite.addButton(non, QMessageBox.ButtonRole.RejectRole)
    boite.setDefaultButton(bouton_non)
    boite.setEscapeButton(bouton_non)
    boite.exec()
    return boite.clickedButton() is bouton_oui
