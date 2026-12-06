"""Où vivent les données : dossier Windows, ou à côté du programme en mode portable."""

from __future__ import annotations

import os
import sys
from pathlib import Path

NOM_APPLICATION = "AetherkorPromptStudio"
NOM_ANCIEN_DOSSIER = "SunoPromptGenerator"
NOM_COPIE_TRAVAIL = "AetherkorPromptStudio.copie"
NOM_MARQUEUR_COFFRE = "AetherkorPromptStudio.coffre-migre"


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


def est_lien(chemin: Path) -> bool:
    """Vrai pour un raccourci de dossier. On ne le suit pas."""
    try:
        if chemin.is_symlink():
            return True
    except OSError:
        return False
    detecter = getattr(chemin, "is_junction", None)
    if detecter is None:
        return False
    try:
        return bool(detecter())
    except OSError:
        return False


def est_dossier_reel(chemin: Path) -> bool:
    try:
        return chemin.is_dir() and not est_lien(chemin)
    except OSError:
        return False


def dossier_appdata(nom: str, appdata: Path | None = None) -> Path:
    if appdata is not None:
        return Path(appdata) / nom
    valeur = os.environ.get("APPDATA")
    if valeur:
        return Path(valeur) / nom
    return Path.home() / "AppData" / "Roaming" / nom


def dossier_donnees(racine: Path | None = None) -> Path:
    """SUNO_DATA_DIR si défini, sinon user_data à côté du programme quand portable.flag existe.

    Sinon %APPDATA%\\AetherkorPromptStudio. Tant que ce dossier n'existe pas et que
    l'ancien %APPDATA%\\SunoPromptGenerator est là, c'est l'ancien qui est lu.
    """
    force = os.environ.get("SUNO_DATA_DIR")
    if force:
        return Path(force)
    if racine is None:
        racine = dossier_programme()
    if (Path(racine) / "portable.flag").is_file():
        return Path(racine) / "user_data"
    nouveau = dossier_appdata(NOM_APPLICATION)
    ancien = dossier_appdata(NOM_ANCIEN_DOSSIER)
    if est_dossier_reel(nouveau):
        return nouveau
    if est_dossier_reel(ancien):
        return ancien
    return nouveau


def dossier_prompts(racine: Path | None = None) -> Path:
    return dossier_donnees(racine) / "saved_prompts"


def dossier_structures(racine: Path | None = None) -> Path:
    return dossier_donnees(racine) / "saved_structures"
