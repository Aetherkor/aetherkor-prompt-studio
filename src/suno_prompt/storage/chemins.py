"""Où vivent les données : dossier Windows, ou à côté du programme en mode portable."""

from __future__ import annotations

import os
import sys
from pathlib import Path

NOM_APPLICATION = "SunoPromptGenerator"


def candidats_livraison() -> list[Path]:
    """Dossiers où peuvent se trouver data/ et assets/ : paquet gelé, puis sources."""
    vus: list[Path] = []

    def ajouter(chemin) -> None:
        candidat = Path(chemin)
        if candidat not in vus:
            vus.append(candidat)

    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            ajouter(meipass)
        ajouter(Path(sys.executable).resolve().parent)
    ici = Path(__file__).resolve()
    for parent in ici.parents:
        ajouter(parent)
    return vus


def dossier_programme() -> Path:
    """Dossier visible : à côté de l'exécutable, ou la racine du projet en développement."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    for base in candidats_livraison():
        if (base / "data" / "styles.json").is_file():
            return base
    return Path.cwd()


def dossier_donnees(racine: Path | None = None) -> Path:
    """SUNO_DATA_DIR si défini, sinon user_data à côté du programme quand portable.flag existe.

    Sinon %APPDATA%\\SunoPromptGenerator.
    """
    force = os.environ.get("SUNO_DATA_DIR")
    if force:
        return Path(force)
    if racine is None:
        racine = dossier_programme()
    if (Path(racine) / "portable.flag").is_file():
        return Path(racine) / "user_data"
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / NOM_APPLICATION
    return Path.home() / "AppData" / "Roaming" / NOM_APPLICATION


def dossier_prompts(racine: Path | None = None) -> Path:
    return dossier_donnees(racine) / "saved_prompts"


def dossier_structures(racine: Path | None = None) -> Path:
    return dossier_donnees(racine) / "saved_structures"
