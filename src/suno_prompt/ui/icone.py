"""Icône de la fenêtre. Le fichier png est préféré, puis le fichier ico."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QIcon

from ..storage.chemins import candidats_livraison


def chemin_icone() -> Path | None:
    for base in candidats_livraison():
        for nom in ("icone.png", "icone.ico"):
            candidat = base / "assets" / nom
            if candidat.is_file():
                return candidat
    return None


def appliquer_icone(cible) -> None:
    chemin = chemin_icone()
    if chemin is None:
        return
    icone = QIcon(str(chemin))
    if icone.isNull():
        return
    cible.setWindowIcon(icone)
