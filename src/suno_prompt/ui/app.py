"""Démarrage de la fenêtre. Charge le .env sans écraser une variable déjà présente."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from .. import __version__
from ..providers.secrets import appliquer_env, lire_fichier_env
from ..storage.chemins import dossier_donnees, dossier_programme
from ..storage.migration import migrer_donnees
from .fenetre import FenetrePrincipale
from .icone import appliquer_icone


def charger_environnement() -> None:
    """Lit le .env à côté du programme, puis le dossier courant, puis le dossier de données."""
    racine = dossier_programme()
    vus = set()
    for chemin in (racine / ".env", Path.cwd() / ".env", dossier_donnees(racine) / ".env"):
        resolu = str(Path(chemin).resolve()) if Path(chemin).exists() else str(chemin)
        if resolu in vus:
            continue
        vus.add(resolu)
        appliquer_env(lire_fichier_env(chemin))


def _identite_windows() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "SunoPromptGenerator"
        )
    except Exception:
        return


def lancer() -> int:
    message = migrer_donnees()
    charger_environnement()
    _identite_windows()
    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("Aetherkor Prompt Studio")
    application.setOrganizationName("SunoPromptGenerator")
    application.setApplicationVersion(__version__)
    application.setStyle("Fusion")
    appliquer_icone(application)
    fenetre = FenetrePrincipale()
    fenetre.show()
    if message:
        QMessageBox.warning(fenetre, "Aetherkor Prompt Studio", message)
    return application.exec()
