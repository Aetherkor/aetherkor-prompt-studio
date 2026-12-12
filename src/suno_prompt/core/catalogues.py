"""Chargement des catalogues JSON livrés avec le programme."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


def dossier_catalogues() -> Path:
    """Trouve data/styles.json dans le projet, ou dans le dossier livré avec l'exécutable."""
    from ..storage.chemins import candidats_livraison

    for base in candidats_livraison():
        if (base / "data" / "styles.json").is_file():
            return base / "data"
    raise FileNotFoundError(
        "Les catalogues sont introuvables (fichier data/styles.json)."
    )


def _lire(nom: str):
    chemin = dossier_catalogues() / nom
    with chemin.open(encoding="utf-8") as fichier:
        return json.load(fichier)


def _formes_aussi(extras, forme: str) -> list[str]:
    """Autres formes anglaises, sans répéter la forme principale."""
    if isinstance(extras, str):
        brut = [extras]
    elif isinstance(extras, list):
        brut = extras
    else:
        return []
    formes: list[str] = []
    vus = {forme.casefold()} if forme else set()
    for extra in brut:
        texte = " ".join(str(extra).split())
        if not texte or texte.casefold() in vus:
            continue
        vus.add(texte.casefold())
        formes.append(texte)
    return formes


def _separer_entrees(nom: str) -> tuple[dict, dict, dict]:
    """Catégories de libellés, la forme anglaise, et les formes en plus.

    Le fichier porte ``{"nom": "...", "anglais": "..."}``. ``aussi`` est une
    liste facultative d'autres formes anglaises. ``nom`` est ce que l'écran
    affiche et ce que les chansons enregistrent.
    """
    categories: dict[str, list[str]] = {}
    anglais: dict[str, str] = {}
    aussi: dict[str, list[str]] = {}
    for categorie, items in _lire(nom).items():
        noms: list[str] = []
        for item in items:
            if isinstance(item, dict):
                label = " ".join(str(item.get("nom") or "").split())
                forme = " ".join(str(item.get("anglais") or "").split())
                extras = item.get("aussi") or []
            else:
                label = " ".join(str(item).split())
                forme = ""
                extras = []
            if not label:
                continue
            noms.append(label)
            anglais[label.casefold()] = forme
            formes = _formes_aussi(extras, forme)
            if formes:
                aussi[label.casefold()] = formes
        categories[categorie] = noms
    return categories, anglais, aussi


@lru_cache(maxsize=1)
def _styles_separes() -> tuple[dict, dict]:
    return _separer_entrees("styles.json")


@lru_cache(maxsize=1)
def _instruments_separes() -> tuple[dict, dict]:
    return _separer_entrees("instruments.json")


@lru_cache(maxsize=1)
def styles() -> dict:
    return _styles_separes()[0]


@lru_cache(maxsize=1)
def voix_types() -> dict:
    return _lire("voix_types.json")


@lru_cache(maxsize=1)
def timbres() -> dict:
    return _lire("timbres.json")


@lru_cache(maxsize=1)
def techniques() -> dict:
    return _lire("techniques.json")


@lru_cache(maxsize=1)
def effets() -> dict:
    return _lire("effets.json")


@lru_cache(maxsize=1)
def instruments() -> dict:
    return _instruments_separes()[0]


def forme_anglaise(nom: str, domaine: str) -> str:
    """Forme anglaise d'un style ou d'un instrument. Vide si le libellé est inconnu."""
    cherche = " ".join(str(nom or "").split()).casefold()
    if not cherche:
        return ""
    if domaine == "styles":
        table = _styles_separes()[1]
    elif domaine == "instruments":
        table = _instruments_separes()[1]
    else:
        return ""
    return table.get(cherche, "")


def nom_anglais_instrument(nom: str) -> str:
    """Forme anglaise de l'instrument. Le libellé affiché reste le champ « nom »."""
    return forme_anglaise(nom, "instruments")


def formes_anglaises(nom: str, domaine: str) -> list[str]:
    """Forme anglaise principale, puis les formes en plus. Vide si le libellé est inconnu."""
    cherche = " ".join(str(nom or "").split()).casefold()
    if not cherche:
        return []
    if domaine == "styles":
        separes = _styles_separes()
    elif domaine == "instruments":
        separes = _instruments_separes()
    else:
        return []
    if cherche not in separes[1] and cherche not in separes[2]:
        return []
    resultat: list[str] = []
    primaire = separes[1].get(cherche, "")
    if primaire:
        resultat.append(primaire)
    for extra in separes[2].get(cherche, []):
        if extra.casefold() not in {forme.casefold() for forme in resultat}:
            resultat.append(extra)
    return resultat


def recherches_catalogue(domaine: str) -> dict[str, list[str]]:
    """Formes anglaises à retrouver dans le filtre, pour chaque libellé."""
    if domaine == "styles":
        noms = aplatir(styles())
    elif domaine == "instruments":
        noms = aplatir(instruments())
    else:
        return {}
    table: dict[str, list[str]] = {}
    for nom in noms:
        formes = formes_anglaises(nom, domaine)
        if formes:
            table[nom] = formes
    return table


def variantes_de_nombre(forme: str) -> list[str]:
    """Singulier ou pluriel simple du dernier mot. « bagpipes » donne « bagpipe ».

    Un mot en « ss », ou trop court, reste tel quel.
    """
    mots = " ".join(str(forme or "").split()).split()
    if not mots:
        return []
    dernier = mots[-1]
    bas = dernier.casefold()
    if bas.endswith("ss") or len(bas) < 4:
        return []
    if bas.endswith("s"):
        autre = dernier[:-1]
    else:
        autre = dernier + "s"
    if len(autre) < 3 or autre.casefold() == bas:
        return []
    return [" ".join(mots[:-1] + [autre])]


@lru_cache(maxsize=1)
def langues() -> dict:
    return _lire("langues.json")


@lru_cache(maxsize=1)
def structure_catalogue() -> dict:
    return _lire("structure.json")


@lru_cache(maxsize=1)
def musique() -> dict:
    return _lire("musique.json")


@lru_cache(maxsize=1)
def fournisseurs() -> dict:
    return _lire("fournisseurs.json")


@lru_cache(maxsize=1)
def correspondances() -> dict:
    """Anciens libellés relus à l'ouverture. Le fichier enregistré n'est pas réécrit."""
    return _lire("correspondances.json")


def remplacer_libelle(valeur: str, domaine: str) -> str:
    """Remplace un ancien libellé connu. Une valeur inconnue reste telle quelle."""
    propre = " ".join(str(valeur or "").split())
    table = correspondances().get(domaine) or {}
    if not isinstance(table, dict) or propre not in table:
        return propre
    return " ".join(str(table[propre]).split())


def recharger() -> None:
    """Vide le cache après une modification des fichiers JSON."""
    for fonction in (
        styles,
        _styles_separes,
        voix_types,
        timbres,
        techniques,
        effets,
        instruments,
        _instruments_separes,
        langues,
        structure_catalogue,
        musique,
        fournisseurs,
        correspondances,
    ):
        fonction.cache_clear()


def aplatir(categories: dict) -> list[str]:
    return [option for options in categories.values() for option in options]


def auto() -> str:
    return musique()["auto"]


def tonalite_autre() -> str:
    return musique()["tonalite_autre"]


def langue_autre() -> str:
    return musique()["langue_autre"]


def max_caracteres_style() -> int:
    return int(musique()["max_caracteres_style"])


def cible_caracteres_style() -> tuple[int, int]:
    """Fourchette visée pour un style court. La limite dure reste à part."""
    donnees = musique()
    bas = int(donnees.get("cible_caracteres_style_min", 300))
    haut = int(donnees.get("cible_caracteres_style_max", 500))
    return bas, haut


def longueurs() -> dict:
    return musique()["longueurs"]


def max_tokens_longueur(longueur: str) -> int:
    info = longueurs().get(longueur) or longueurs()["Moyenne"]
    return int(info["max_tokens"])


def liste_langues() -> list[str]:
    return aplatir(langues())


def langue_connue(langue: str) -> bool:
    return langue in liste_langues()


def obtenir_fournisseur(nom: str) -> dict:
    """Retourne une copie : modifier le modèle ne change pas le catalogue."""
    tous = fournisseurs()
    if nom not in tous:
        connus = ", ".join(tous)
        raise KeyError(f"Fournisseur « {nom} » inconnu. Fournisseurs : {connus}.")
    return dict(tous[nom])
