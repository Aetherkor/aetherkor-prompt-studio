"""Recherche, totaux, export et mises à jour des chansons enregistrées."""

from __future__ import annotations

from datetime import datetime

from .erreurs import ErreurStockage
from .prompts import charger_prompt, ecrire_prompt, nom_disponible

CHAMPS_MODIFIABLES = {
    "titre",
    "titre_chanson",
    "paroles",
    "prompt_style",
    "traduction",
    "favori",
    "tags",
}


def mots_cles(valeur) -> list[str]:
    if isinstance(valeur, str):
        brut = valeur.split(",")
    elif isinstance(valeur, list):
        brut = valeur
    else:
        brut = []
    resultat = []
    for element in brut:
        texte = str(element).strip()
        if texte and texte not in resultat:
            resultat.append(texte)
    return resultat


def _moment(data: dict) -> datetime | None:
    try:
        return datetime.strptime(str(data.get("date") or "")[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _cout(data: dict) -> float | None:
    valeur = data.get("cout_usd")
    if isinstance(valeur, (int, float)):
        return float(valeur)
    return None


def _blob(data: dict) -> str:
    tags = mots_cles(data.get("tags"))
    morceaux = [
        data.get("titre"),
        data.get("titre_chanson"),
        data.get("theme"),
        data.get("paroles"),
        data.get("prompt_style"),
        data.get("style_musical"),
        data.get("traduction"),
        " ".join(tags),
    ]
    return "\n".join(str(morceau or "") for morceau in morceaux).casefold()


def filtrer_prompts(entrees, texte="", langue="", fournisseur="", favoris=False, periode="", maintenant=None):
    """`entrees` est une liste de couples (nom de fichier, dictionnaire)."""
    cherche = (texte or "").strip().casefold()
    langue = (langue or "").strip()
    fournisseur = (fournisseur or "").strip()
    maintenant = maintenant or datetime.now()
    resultat = []
    for nom, data in entrees:
        if not isinstance(data, dict):
            continue
        if cherche and cherche not in _blob(data):
            continue
        if langue and str(data.get("langue") or "") != langue:
            continue
        if fournisseur and str(data.get("fournisseur") or "") != fournisseur:
            continue
        if favoris and not data.get("favori"):
            continue
        moment = _moment(data)
        if periode == "mois":
            if moment is None or (moment.year, moment.month) != (maintenant.year, maintenant.month):
                continue
        elif periode == "annee":
            if moment is None or moment.year != maintenant.year:
                continue
        resultat.append((nom, data))
    return resultat


def trier_prompts(entrees, tri: str = "recent"):
    if tri == "ancien":
        return sorted(entrees, key=lambda couple: str(couple[1].get("date") or ""))
    if tri == "titre":
        return sorted(entrees, key=lambda couple: str(couple[1].get("titre") or "").casefold())
    if tri == "cout":
        return sorted(entrees, key=lambda couple: _cout(couple[1]) or 0, reverse=True)
    return sorted(entrees, key=lambda couple: str(couple[1].get("date") or ""), reverse=True)


def _est_une_copie(data: dict) -> bool:
    """Une copie garde son coût sur la fiche, mais ne s'ajoute pas au total."""
    return bool(str(data.get("copie_de") or "").strip())


def agreger_couts(entrees) -> dict:
    """Totaux sur les chansons, pas seulement la liste filtrée.

    Une copie (champ copie_de) est ignorée : son coût est déjà celui de l'original.
    """
    mois: dict[str, dict] = {}
    total = 0.0
    nombre = 0
    for _nom, data in entrees:
        if not isinstance(data, dict) or _est_une_copie(data):
            continue
        nombre += 1
        cout = _cout(data) or 0.0
        total += cout
        moment = _moment(data)
        cle = moment.strftime("%Y-%m") if moment else "date inconnue"
        bloc = mois.setdefault(cle, {"total": 0.0, "nombre": 0, "fournisseurs": {}})
        bloc["total"] += cout
        bloc["nombre"] += 1
        fournisseur = str(data.get("fournisseur") or "").strip() or "non précisé"
        bloc["fournisseurs"][fournisseur] = bloc["fournisseurs"].get(fournisseur, 0.0) + cout
    return {"total": total, "nombre": nombre, "mois": mois}


def formater_export(data: dict, markdown: bool = False) -> str:
    """Titre, style Suno, paroles, et la traduction si elle existe."""
    titre = (data.get("titre_chanson") or "").strip() or (data.get("titre") or "").strip()
    style = data.get("prompt_style") or ""
    paroles = data.get("paroles") or ""
    traduction = (data.get("traduction") or "").strip()
    if markdown:
        blocs = [f"# {titre or 'Sans titre'}", "", "## Style", "", style.strip(), "", "## Paroles", "", paroles.strip()]
        if traduction:
            blocs.extend(["", "## Traduction", "", traduction])
        return "\n".join(blocs).rstrip() + "\n"
    blocs = [f"Titre :\n{titre}", f"Style :\n{style.strip()}", f"Paroles :\n{paroles.strip()}"]
    if traduction:
        blocs.append(f"Traduction :\n{traduction}")
    return "\n\n".join(blocs).rstrip() + "\n"


_NOMS_RESERVES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{numero}" for numero in range(1, 10)),
    *(f"lpt{numero}" for numero in range(1, 10)),
}


def nom_export(data: dict, extension: str) -> str:
    titre = (data.get("titre_chanson") or "").strip() or (data.get("titre") or "").strip() or "chanson"
    interdit = '<>:"/\\|?*\n\r\t'
    propre = "".join(caractere for caractere in titre if caractere not in interdit)
    propre = propre.strip().rstrip(". ")
    # Windows refuse CON, NUL.txt, etc. : le nom avant le premier point.
    base = propre.split(".", 1)[0].casefold()
    if not propre or base in _NOMS_RESERVES:
        propre = "chanson"
    return propre[:80] + extension


def mettre_a_jour_prompt(dossier, nom: str, champs: dict, moment: datetime | None = None) -> dict:
    data = charger_prompt(dossier, nom)
    if data is None:
        raise ErreurStockage("Cette chanson est introuvable.")
    moment = moment or datetime.now()
    for cle, valeur in champs.items():
        if cle not in CHAMPS_MODIFIABLES:
            continue
        if cle == "favori":
            data[cle] = bool(valeur)
        elif cle == "tags":
            data[cle] = mots_cles(valeur)
        else:
            data[cle] = "" if valeur is None else str(valeur)
    data["date"] = moment.strftime("%Y-%m-%d %H:%M:%S")
    ecrire_prompt(dossier, nom, data)
    return data


def dupliquer_prompt(dossier, nom: str, moment: datetime | None = None) -> str:
    data = charger_prompt(dossier, nom)
    if data is None:
        raise ErreurStockage("Cette chanson est introuvable.")
    moment = moment or datetime.now()
    copie = dict(data)
    titre = str(data.get("titre") or "Sans titre").strip() or "Sans titre"
    copie["titre"] = f"Copie — {titre}"
    copie["date"] = moment.strftime("%Y-%m-%d %H:%M:%S")
    copie["favori"] = False
    copie["copie_de"] = nom
    nouveau = nom_disponible(dossier, moment)
    ecrire_prompt(dossier, nouveau, copie)
    return nouveau
