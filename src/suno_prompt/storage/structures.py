"""Structures de chanson personnelles : saved_structures/structures.json."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..core.modeles import section_vers_json
from .erreurs import ErreurStockage


def _chemin(dossier: Path) -> Path:
    return Path(dossier) / "structures.json"


def _ecrire(dossier: Path, data: dict) -> None:
    chemin = _chemin(dossier)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8") as fichier:
        json.dump(data, fichier, ensure_ascii=False, indent=2)
        fichier.write("\n")


def charger_structures(dossier) -> tuple[dict, list[str]]:
    chemin = _chemin(Path(dossier))
    if not chemin.is_file():
        return {}, []
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, [f"Fichier illisible : {chemin.name}"]
    if not isinstance(data, dict):
        return {}, [f"Format inattendu : {chemin.name}"]
    return _correspondre(data), []


def _correspondre(data: dict) -> dict:
    """Relit les anciens libellés. Le fichier sur disque n'est pas modifié."""
    from ..core.catalogues import remplacer_libelle

    resultat = {}
    for nom, contenu in data.items():
        if not isinstance(contenu, dict):
            resultat[nom] = contenu
            continue
        copie = dict(contenu)
        structure = copie.get("structure")
        if isinstance(structure, list):
            neuf = []
            for item in structure:
                if not isinstance(item, dict):
                    neuf.append(item)
                    continue
                ligne = dict(item)
                voix = ligne.get("voix")
                if isinstance(voix, list):
                    ligne["voix"] = [
                        remplacer_libelle(str(valeur), "voix") for valeur in voix
                    ]
                neuf.append(ligne)
            copie["structure"] = neuf
        resultat[nom] = copie
    return resultat


def enregistrer_structure(dossier, nom: str, structure, moment: datetime | None = None) -> None:
    nom = (nom or "").strip()
    if not nom:
        raise ErreurStockage("Donnez un nom à la structure.")
    data, erreurs = charger_structures(dossier)
    if erreurs and _chemin(Path(dossier)).is_file():
        raise ErreurStockage(
            "Le fichier de structures est illisible. Il n'a pas été modifié."
        )
    moment = moment or datetime.now()
    data[nom] = {
        "structure": [section_vers_json(section) for section in (structure or [])],
        "date": moment.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _ecrire(Path(dossier), data)


def supprimer_structure(dossier, nom: str) -> bool:
    data, erreurs = charger_structures(dossier)
    if erreurs and _chemin(Path(dossier)).is_file():
        raise ErreurStockage(
            "Le fichier de structures est illisible. Il n'a pas été modifié."
        )
    if nom not in data:
        return False
    del data[nom]
    _ecrire(Path(dossier), data)
    return True
