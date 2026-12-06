"""Discussions de l'assistant. Une discussion, un fichier. Aucune clé API."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..core.cout import ajouter_couts, arrondir_cout
from .erreurs import ErreurStockage

_USAGE = ("prompt_tokens", "completion_tokens", "total_tokens", "reasoning_tokens")


def _dossier(dossier) -> Path:
    if dossier is None:
        from .chemins import dossier_donnees

        return dossier_donnees() / "conversations"
    return Path(dossier)


def _ecrire(chemin: Path, data: dict) -> None:
    """Écriture atomique : fichier temporaire, puis remplacement."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(chemin.name + ".tmp")
    with temporaire.open("w", encoding="utf-8") as fichier:
        json.dump(data, fichier, ensure_ascii=False, indent=2)
        fichier.write("\n")
    temporaire.replace(chemin)


def _chemin(dossier: Path, nom: str) -> Path:
    nom_seul = Path(nom).name
    if nom_seul != nom or not nom_seul.endswith(".json") or nom_seul == ".json":
        raise ErreurStockage("Nom de fichier invalide.")
    return dossier / nom_seul


def _nom_libre(dossier: Path, moment: datetime) -> str:
    base = moment.strftime("%Y-%m-%d_%H-%M-%S")
    candidat = f"{base}.json"
    numero = 2
    while (dossier / candidat).exists():
        candidat = f"{base}_{numero}.json"
        numero += 1
    return candidat


def _usage_propre(usage) -> dict | None:
    if not isinstance(usage, dict):
        return None
    propre = {}
    for cle in _USAGE:
        if cle in usage:
            propre[cle] = usage[cle]
    return propre or None


def _cout_propre(cout):
    if cout is None or cout == "":
        return None
    try:
        return arrondir_cout(float(cout))
    except (TypeError, ValueError):
        return None


def _message_propre(message: dict, moment: datetime) -> dict:
    role = message.get("role")
    if role not in ("user", "assistant"):
        role = "user"
    date = message.get("date")
    if not isinstance(date, str) or not date.strip():
        date = moment.strftime("%Y-%m-%d %H:%M:%S")
    propre = {
        "role": role,
        "texte": str(message.get("texte") if message.get("texte") is not None else message.get("content") or ""),
        "json_brut": str(message.get("json_brut") or ""),
        "cout_usd": _cout_propre(message.get("cout_usd")),
        "usage": _usage_propre(message.get("usage")),
        "date": date,
    }
    if role == "assistant" and message.get("tour_supplementaire") is True:
        propre["tour_supplementaire"] = True
    return propre


def _total(messages: list[dict]):
    total = None
    for message in messages:
        total = ajouter_couts(total, message.get("cout_usd"))
    return total


def nouvelle_conversation(dossier=None, fournisseur: str = "DeepSeek", moment: datetime | None = None):
    """Crée une discussion vide. Retourne (nom de fichier, contenu)."""
    moment = moment or datetime.now()
    racine = _dossier(dossier)
    racine.mkdir(parents=True, exist_ok=True)
    nom = _nom_libre(racine, moment)
    horodatage = moment.strftime("%Y-%m-%d %H:%M:%S")
    data = {
        "version": 1,
        "cree_le": horodatage,
        "modifie_le": horodatage,
        "fournisseur": str(fournisseur or "DeepSeek"),
        "cout_total_usd": None,
        "messages": [],
    }
    _ecrire(_chemin(racine, nom), data)
    return nom, data


def ajouter_message(dossier, nom: str, message: dict, moment: datetime | None = None) -> dict:
    """Ajoute un message et réécrit le fichier. Les champs inconnus sont ignorés."""
    if not isinstance(message, dict):
        raise ErreurStockage("Message de discussion invalide.")
    moment = moment or datetime.now()
    racine = _dossier(dossier)
    data = charger_conversation(racine, nom)
    if not isinstance(data, dict):
        raise ErreurStockage("Discussion introuvable.")
    messages = data.get("messages")
    if not isinstance(messages, list):
        messages = []
    propre = _message_propre(message, moment)
    messages.append(propre)
    data["messages"] = messages
    data["modifie_le"] = propre["date"]
    data["cout_total_usd"] = _total(messages)
    data["version"] = 1
    _ecrire(_chemin(racine, nom), data)
    return data


def charger_conversation(dossier, nom: str) -> dict | None:
    try:
        chemin = _chemin(_dossier(dossier), nom)
    except ErreurStockage:
        return None
    if not chemin.is_file():
        return None
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def derniere_conversation(dossier=None):
    """La discussion la plus récente, ou None si le dossier est vide."""
    racine = _dossier(dossier)
    if not racine.is_dir():
        return None
    noms = sorted(chemin.name for chemin in racine.glob("*.json") if chemin.is_file())
    for nom in reversed(noms):
        data = charger_conversation(racine, nom)
        if isinstance(data, dict):
            return nom, data
    return None
