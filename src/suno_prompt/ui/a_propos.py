"""Texte du menu Aide → À propos. Aucune clé n'y figure."""

from __future__ import annotations

from pathlib import Path

from .. import __version__


def texte_a_propos(dossier: Path | str) -> str:
    return (
        "Aetherkor Prompt Studio\n"
        f"Version {__version__}\n\n"
        "Les chansons sont enregistrées dans :\n"
        f"{dossier}\n\n"
        "Les clés restent dans le coffre Windows, "
        "ou dans un fichier .env à côté du programme."
    )
