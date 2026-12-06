"""Copie d'un ancien dossier saved_prompts / saved_structures."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .structures import charger_structures


@dataclass
class RapportImport:
    prompts_copies: int = 0
    prompts_ignores: int = 0
    prompts_deja_presents: int = 0
    structures_ajoutees: int = 0
    avertissements: list[str] = field(default_factory=list)


def _origine_prompts(source: Path) -> Path:
    if (source / "saved_prompts").is_dir():
        return source / "saved_prompts"
    return source


def _origine_structures(source: Path) -> Path | None:
    candidats = [
        source / "saved_structures" / "structures.json",
        source / "structures.json",
    ]
    for candidat in candidats:
        if candidat.is_file():
            return candidat
    return None


def importer_dossier(source, dossier_prompts, dossier_structures) -> RapportImport:
    source = Path(source)
    rapport = RapportImport()
    if not source.is_dir():
        rapport.avertissements.append("Le dossier choisi est introuvable.")
        return rapport

    destination = Path(dossier_prompts)
    destination.mkdir(parents=True, exist_ok=True)
    for chemin in sorted(_origine_prompts(source).glob("*.json")):
        try:
            data = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            rapport.prompts_ignores += 1
            rapport.avertissements.append(f"Fichier ignoré (illisible) : {chemin.name}")
            continue
        if not isinstance(data, dict):
            rapport.prompts_ignores += 1
            rapport.avertissements.append(f"Fichier ignoré (format inattendu) : {chemin.name}")
            continue
        cible = destination / chemin.name
        if cible.exists():
            rapport.prompts_deja_presents += 1
            continue
        cible.write_text(chemin.read_text(encoding="utf-8"), encoding="utf-8")
        rapport.prompts_copies += 1

    origine = _origine_structures(source)
    if origine is None:
        return rapport
    try:
        brut = json.loads(origine.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        rapport.avertissements.append("structures.json est illisible. Il n'a pas été importé.")
        return rapport
    if not isinstance(brut, dict):
        rapport.avertissements.append("structures.json n'a pas le format attendu.")
        return rapport

    existantes, erreurs = charger_structures(dossier_structures)
    if erreurs:
        rapport.avertissements.append(
            "Le fichier de structures actuel est illisible. "
            "L'import des structures est annulé pour ne pas l'écraser."
        )
        return rapport
    for nom, valeur in brut.items():
        if nom in existantes:
            continue
        existantes[nom] = valeur
        rapport.structures_ajoutees += 1
    if rapport.structures_ajoutees:
        from .structures import _ecrire

        _ecrire(Path(dossier_structures), existantes)
    return rapport
