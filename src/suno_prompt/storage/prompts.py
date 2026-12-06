"""Fichiers saved_prompts/AAAAMMJJ_HHMMSS_microsecondes.json."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..core.catalogues import langue_connue, remplacer_libelle
from ..core.cout import arrondir_cout
from ..core.modeles import Projet, ResultatGeneration, Section, section_vers_json
from ..core.voix import assurer_modele, charger_bloc_voix, migrer_depuis_champs
from .erreurs import ErreurStockage


def _ecrire_json(chemin: Path, data: dict) -> None:
    """Écriture atomique : fichier temporaire, puis remplacement."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(chemin.name + ".tmp")
    with temporaire.open("w", encoding="utf-8") as fichier:
        json.dump(data, fichier, ensure_ascii=False, indent=2)
        fichier.write("\n")
    temporaire.replace(chemin)


def _inclure_versions(data: dict, versions, version_courante) -> None:
    """N'ajoute le champ que si l'historique contient quelque chose."""
    if not isinstance(versions, list) or not versions:
        return
    data["versions"] = versions
    if isinstance(version_courante, int) and 0 <= version_courante < len(versions):
        data["version_courante"] = version_courante
    else:
        data["version_courante"] = len(versions) - 1


def _chemin_prompt(dossier: Path, nom: str) -> Path:
    nom_seul = Path(nom).name
    if nom_seul != nom or not nom_seul.endswith(".json") or nom_seul in (".json",):
        raise ErreurStockage("Nom de fichier invalide.")
    return Path(dossier) / nom_seul


def nom_disponible(dossier: Path, moment: datetime) -> str:
    base = moment.strftime("%Y%m%d_%H%M%S_%f")
    candidat = f"{base}.json"
    numero = 2
    while (Path(dossier) / candidat).exists():
        candidat = f"{base}_{numero}.json"
        numero += 1
    return candidat


def construire_enregistrement(projet: Projet, resultat: ResultatGeneration, titre: str, moment: datetime) -> dict:
    """Champs historiques d'abord. Les champs ajoutés sont en fin d'objet."""
    assurer_modele(projet)
    if projet.instrumental:
        voix_types: list[str] = []
        voix_timbres: list[str] = []
    else:
        voix_types = list(projet.voix_types)
        voix_timbres = list(projet.voix_timbres)
    tempo_bpm = int(projet.tempo_bpm or 0)
    if projet.utiliser_fourchette_tempo:
        tempo_min = int(projet.tempo_min or 0)
        tempo_max = int(projet.tempo_max or 0)
    else:
        tempo_min = 0
        tempo_max = 0
    return {
        "titre": titre,
        "theme": resultat.theme,
        "style_musical": resultat.style_musical,
        "voix_types": voix_types,
        "voix_timbres": voix_timbres,
        "instruments": list(projet.instruments),
        "structure": [section_vers_json(section) for section in projet.structure],
        "instrumental": bool(projet.instrumental),
        "voix_sans_paroles": bool(getattr(projet, "voix_sans_paroles", False)),
        "tempo_bpm": tempo_bpm,
        "tempo_min": tempo_min,
        "tempo_max": tempo_max,
        "tonalite": projet.tonalite,
        "tonalite_libre": projet.tonalite_libre or "",
        "mode_musical": projet.mode_musical,
        "signature_rythmique": projet.signature_rythmique,
        "references_artistes": bool(projet.references_artistes),
        "enrichir_paroles_style": bool(projet.enrichir_paroles_style),
        "langue": projet.langue,
        "exclude": projet.exclude or "",
        "temperature": float(projet.temperature),
        "longueur": projet.longueur,
        "titre_chanson": resultat.titre_chanson or "",
        "paroles": resultat.paroles,
        "prompt_style": resultat.prompt_style,
        "cout_usd": arrondir_cout(resultat.cout_usd),
        "usage_tokens": resultat.usage,
        "date": moment.strftime("%Y-%m-%d %H:%M:%S"),
        "traduction": resultat.traduction or "",
        "favori": False,
        "tags": [],
        "fournisseur": resultat.fournisseur,
        "modele": resultat.modele,
        "voix": [voix.vers_dict() for voix in projet.voix],
        "ensemble": list(projet.ensemble),
        "voix_hors": list(projet.voix_hors),
    }


def sauvegarder_prompt(
    dossier,
    projet: Projet,
    resultat: ResultatGeneration,
    titre: str,
    moment: datetime | None = None,
    *,
    versions=None,
    version_courante=None,
) -> str:
    moment = moment or datetime.now()
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    nom = nom_disponible(dossier, moment)
    data = construire_enregistrement(projet, resultat, titre, moment)
    _inclure_versions(data, versions, version_courante)
    _ecrire_json(dossier / nom, data)
    return nom


def charger_prompt(dossier, nom: str) -> dict | None:
    try:
        chemin = _chemin_prompt(Path(dossier), nom)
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


def ecrire_prompt(dossier, nom: str, data: dict) -> None:
    _ecrire_json(_chemin_prompt(Path(dossier), nom), data)


def supprimer_prompt(dossier, nom: str) -> bool:
    try:
        chemin = _chemin_prompt(Path(dossier), nom)
    except ErreurStockage:
        return False
    if chemin.is_file():
        chemin.unlink()
        return True
    return False


def lister_prompts(dossier) -> tuple[list[tuple[str, dict]], list[str]]:
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    avertissements = []
    trouves = []
    def _anciennete(chemin: Path) -> float:
        try:
            return chemin.stat().st_mtime
        except OSError:
            return 0.0

    fichiers = sorted(dossier.glob("*.json"), key=_anciennete, reverse=True)
    for chemin in fichiers:
        try:
            data = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            avertissements.append(f"Fichier ignoré (illisible) : {chemin.name}")
            continue
        if not isinstance(data, dict):
            avertissements.append(f"Fichier ignoré (format inattendu) : {chemin.name}")
            continue
        trouves.append((chemin.name, data))
    return trouves, avertissements


def _poser_versions(data: dict, versions, version_courante) -> None:
    if versions is None:
        return
    if isinstance(versions, list) and versions:
        _inclure_versions(data, versions, version_courante)
        return
    data.pop("versions", None)
    data.pop("version_courante", None)


def mettre_a_jour_prompt(
    dossier,
    nom: str,
    projet,
    resultat: ResultatGeneration,
    titre: str,
    moment: datetime | None = None,
    *,
    versions=None,
    version_courante=None,
) -> str:
    """Réécrit le même fichier. Favori et tags restent. Sinon, crée une nouvelle sauvegarde."""
    moment = moment or datetime.now()
    data = charger_prompt(dossier, nom)
    if data is None:
        return sauvegarder_prompt(
            dossier,
            projet,
            resultat,
            titre,
            moment=moment,
            versions=versions,
            version_courante=version_courante,
        )
    frais = construire_enregistrement(projet, resultat, titre, moment)
    favori = bool(data.get("favori"))
    tags = data.get("tags") if isinstance(data.get("tags"), list) else []
    data.update(frais)
    data["favori"] = favori
    data["tags"] = tags
    _poser_versions(data, versions, version_courante)
    ecrire_prompt(dossier, nom, data)
    return nom


def sauvegarder_manuel(
    dossier,
    projet,
    resultat: ResultatGeneration,
    titre: str,
    nom_auto: str | None,
    signature_auto,
    moment: datetime | None = None,
    *,
    versions=None,
    version_courante=None,
) -> str:
    """Même chanson : met à jour ce fichier, y compris les réglages musicaux. Favori et tags restent."""
    moment = moment or datetime.now()
    if nom_auto and resultat.signature() == tuple(signature_auto):
        return mettre_a_jour_prompt(
            dossier,
            nom_auto,
            projet,
            resultat,
            titre,
            moment=moment,
            versions=versions,
            version_courante=version_courante,
        )
    return sauvegarder_prompt(
        dossier,
        projet,
        resultat,
        titre,
        moment=moment,
        versions=versions,
        version_courante=version_courante,
    )


def _entier(valeur) -> int:
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return 0


def projet_depuis_enregistrement(data: dict) -> Projet:
    """Recharge un ancien JSON, y compris une structure qui n'est qu'une liste de noms."""
    style = data.get("style_musical") or ""
    styles = [
        remplacer_libelle(part.strip(), "styles")
        for part in str(style).split(",")
        if part.strip()
    ]
    sections = []
    for item in data.get("structure") or []:
        if isinstance(item, str) and item.strip():
            sections.append(Section.depuis(item))
        elif isinstance(item, dict) and item.get("nom"):
            sections.append(Section.depuis(item))
    tempo_min = _entier(data.get("tempo_min"))
    tempo_max = _entier(data.get("tempo_max"))
    langue = data.get("langue") or "Français"
    try:
        temperature = float(data.get("temperature"))
    except (TypeError, ValueError):
        temperature = 0.7
    projet = Projet(
        theme=data.get("theme") or "",
        langue=langue,
        langue_personnalisee=bool(langue) and not langue_connue(langue),
        instrumental=bool(data.get("instrumental")),
        voix_sans_paroles=bool(data.get("voix_sans_paroles")),
        longueur=data.get("longueur") or "Moyenne",
        temperature=temperature,
        generer_titre=bool(data.get("titre_chanson")),
        enrichir_paroles_style=bool(data.get("enrichir_paroles_style", True)),
        styles=styles,
        exclude=data.get("exclude") or "",
        references_artistes=bool(data.get("references_artistes")),
        instruments=[
            remplacer_libelle(str(nom), "instruments")
            for nom in (data.get("instruments") or [])
            if str(nom).strip()
        ],
        voix_types=[
            remplacer_libelle(str(nom), "voix")
            for nom in (data.get("voix_types") or [])
            if str(nom).strip()
        ],
        voix_timbres=list(data.get("voix_timbres") or []),
        tempo_bpm=_entier(data.get("tempo_bpm")),
        tempo_min=tempo_min,
        tempo_max=tempo_max,
        utiliser_fourchette_tempo=bool(tempo_min and tempo_max),
        tonalite=data.get("tonalite") or "Auto",
        tonalite_libre=data.get("tonalite_libre") or "",
        mode_musical=data.get("mode_musical") or "Auto",
        signature_rythmique=data.get("signature_rythmique") or "Auto",
        structure=sections,
        fournisseur=data.get("fournisseur") or "DeepSeek",
    )
    if "voix" in data:
        charger_bloc_voix(projet, data)
    else:
        migrer_depuis_champs(projet)
    return projet


def resultat_depuis_enregistrement(data: dict) -> ResultatGeneration:
    usage = data.get("usage_tokens")
    if not isinstance(usage, dict):
        usage = None
    cout = data.get("cout_usd")
    return ResultatGeneration(
        paroles=data.get("paroles") or "",
        prompt_style=data.get("prompt_style") or "",
        traduction=data.get("traduction") or "",
        titre_chanson=data.get("titre_chanson") or "",
        theme=data.get("theme") or "",
        style_musical=data.get("style_musical") or "",
        usage=usage,
        cout_usd=cout if isinstance(cout, (int, float)) else None,
        fournisseur=data.get("fournisseur") or "",
        modele=data.get("modele") or "",
    )
