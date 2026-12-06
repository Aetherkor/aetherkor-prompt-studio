"""Journal local. Il ne reçoit jamais une clé API."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

_SECRET = re.compile(r"(?i)(sk-|xai-|gsk_|bearer\s+)[a-z0-9_\-]{6,}")


def _masquer(message: str) -> str:
    return _SECRET.sub("[clé masquée]", message or "")


def chemin_journal(dossier) -> Path:
    return Path(dossier) / "journal.log"


def journaliser(dossier, message: str) -> None:
    propre = _masquer(message).replace("\r", " ").replace("\n", " ").strip()
    if not propre:
        return
    if len(propre) > 500:
        propre = propre[:500] + "…"
    ligne = datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "  " + propre
    chemin = chemin_journal(dossier)
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        if chemin.is_file() and chemin.stat().st_size > 300_000:
            ancien = chemin.read_text(encoding="utf-8", errors="replace").splitlines()[-1500:]
            chemin.write_text("\n".join(ancien) + "\n", encoding="utf-8")
        with chemin.open("a", encoding="utf-8") as fichier:
            fichier.write(ligne + "\n")
    except OSError:
        return


def lire_journal(dossier, lignes: int = 200) -> str:
    chemin = chemin_journal(dossier)
    if not chemin.is_file():
        return "Le journal est vide."
    try:
        contenu = chemin.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "Le journal est illisible."
    contenu = [ligne for ligne in contenu if ligne.strip()]
    if not contenu:
        return "Le journal est vide."
    return "\n".join(contenu[-lignes:])


def effacer_journal(dossier) -> None:
    chemin = chemin_journal(dossier)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("", encoding="utf-8")
