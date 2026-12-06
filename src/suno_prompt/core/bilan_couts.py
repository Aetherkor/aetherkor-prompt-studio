"""Totaux du journal des coûts. Lecture seule : rien n'est écrit ici.

Une ligne « liaison » n'a pas de coût. Le rattachement à une chanson prend
d'abord la liaison d'origine « chanson », puis seulement id_morceau.
Les reprises restent hors du détail par type : elles comptent dans la période.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path

COLONNES_CSV = (
    "Date",
    "Fournisseur",
    "Modèle",
    "Type",
    "Chanson",
    "Titre",
    "Statut",
    "Coût USD",
    "Jetons entrée",
    "Jetons sortie",
    "Jetons raisonnement",
    "Heure de pointe",
    "Historique",
)

_STATUTS = ("ok", "erreur", "annulé")


def copies_du_dossier(dossier) -> set[str]:
    """Noms des chansons marquées copie_de. Ne crée pas le dossier."""
    racine = Path(dossier) / "saved_prompts"
    if not racine.is_dir():
        return set()
    copies: set[str] = set()
    for chemin in racine.glob("*.json"):
        if not chemin.is_file():
            continue
        try:
            data = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and str(data.get("copie_de") or "").strip():
            copies.add(chemin.name)
    return copies


def vue(
    lignes,
    *,
    copies: set[str] | None = None,
    periode: str = "tout",
    fournisseur: str = "",
    type_appel: str = "",
    chanson: str = "",
) -> dict:
    """Totaux et lignes visibles après filtres.

    Le filtre de type ne retire pas les reprises du total de période.
    Il les retire seulement du détail et de la liste par type.
    """
    prepares = _preparer(lignes, copies or set())
    choix = _choix(prepares)
    retenues = [
        ligne
        for ligne in prepares
        if _dans_periode(ligne["moment"], periode)
        and _egal(ligne["fournisseur"], fournisseur)
        and _egal(ligne["chanson"], chanson)
    ]
    appels = [ligne for ligne in retenues if not ligne["reprise"]]
    reprises = [ligne for ligne in retenues if ligne["reprise"]]
    if type_appel:
        detail = [ligne for ligne in appels if ligne["type_appel"] == type_appel]
        historique: list[dict] = []
    else:
        detail = list(appels)
        historique = list(reprises)
    return {
        "total": _somme(retenues),
        "chiffre": any(ligne["cout"] is not None for ligne in retenues),
        "nombre_lignes": len(retenues),
        "nombre_chansons": _nombre_chansons(retenues),
        "nombre_copies": len({ligne["chanson"] for ligne in retenues if ligne["copie"] and ligne["chanson"]}),
        "statuts": {nom: _bucket(appels, nom) for nom in _STATUTS},
        "historique_total": _bucket_lignes(reprises),
        "assistant": _bucket_lignes([ligne for ligne in retenues if ligne["assistant"]]),
        "par_jour": _par_cle(retenues, "jour"),
        "par_semaine": _par_cle(retenues, "semaine"),
        "par_mois": _par_cle(retenues, "mois"),
        "par_fournisseur": _par_couple(retenues),
        "par_type": _par_type(detail),
        "par_chanson": _par_chanson(retenues),
        "detail": detail,
        "historique": historique,
        "choix": choix,
    }


def formater_montant_csv(cout) -> str:
    """Même précision que l'écran, sans dollar, avec une virgule décimale."""
    if isinstance(cout, bool) or cout is None:
        return ""
    try:
        valeur = float(cout)
    except (TypeError, ValueError):
        return ""
    if abs(valeur) < 0.00005:
        texte = f"{valeur:.8f}"
    else:
        texte = f"{valeur:.4f}"
    return texte.replace(".", ",")


def formater_csv(resultat: dict) -> str:
    """Détail affiché, puis l'historique s'il est affiché."""
    tampon = StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\n")
    ecrivain.writerow(COLONNES_CSV)
    for ligne in resultat.get("detail") or []:
        ecrivain.writerow(_rangee_csv(ligne, ""))
    for ligne in resultat.get("historique") or []:
        ecrivain.writerow(_rangee_csv(ligne, "oui"))
    return tampon.getvalue()


def ecrire_csv(chemin, resultat: dict) -> None:
    """Écrit le CSV (UTF-8 avec BOM). N'ouvre pas le journal."""
    Path(chemin).write_text(formater_csv(resultat), encoding="utf-8-sig")


def _rangee_csv(ligne: dict, historique: str) -> list[str]:
    return [
        ligne["date"],
        ligne["fournisseur"],
        ligne["modele"],
        ligne["type_appel"],
        ligne["chanson"],
        ligne["titre"],
        ligne["issue"],
        formater_montant_csv(ligne["cout"]),
        str(ligne["jetons_entree"]),
        str(ligne["jetons_sortie"]),
        str(ligne["jetons_raisonnement"]),
        ligne["heure_pointe"],
        historique,
    ]


def _preparer(lignes, copies: set[str]) -> list[dict]:
    liens = _liens_chanson(lignes)
    prepares = []
    for index, brut in enumerate(lignes or []):
        if not isinstance(brut, dict) or _est_liaison(brut):
            continue
        identifiant = str(brut.get("id_generation") or "").strip()
        titre_ligne = str(brut.get("titre") or "").strip()
        if identifiant and identifiant in liens:
            fichier_lien, titre_lien = liens[identifiant]
            fichier = fichier_lien or str(brut.get("id_morceau") or "").strip()
            titre = titre_lien or titre_ligne
        else:
            fichier = str(brut.get("id_morceau") or "").strip()
            titre = titre_ligne
        reprise = _est_reprise(brut)
        date = str(brut.get("date") or "")
        moment = _moment(date)
        prepares.append(
            {
                "ordre": index,
                "date": date,
                "moment": moment,
                "jour": moment.strftime("%Y-%m-%d") if moment else "",
                "semaine": _lundi(moment) if moment else "",
                "mois": moment.strftime("%Y-%m") if moment else "",
                "fournisseur": str(brut.get("fournisseur") or "").strip(),
                "modele": str(brut.get("modele") or "").strip(),
                "type_appel": str(brut.get("type_appel") or "").strip(),
                "chanson": fichier,
                "titre": titre,
                "issue": str(brut.get("issue") or "").strip(),
                "cout": _montant(brut.get("cout_usd")),
                "jetons_entree": _entier(brut.get("jetons_entree")),
                "jetons_sortie": _entier(brut.get("jetons_sortie")),
                "jetons_raisonnement": _entier(brut.get("jetons_raisonnement")),
                "heure_pointe": str(brut.get("heure_pointe") or "") or "inconnu",
                "reprise": reprise,
                "copie": bool(fichier) and fichier in copies,
                "assistant": _est_assistant(brut, reprise),
                "origine": str(brut.get("origine") or ""),
            }
        )
    prepares.sort(key=lambda ligne: (ligne["date"], ligne["ordre"]))
    return prepares


def _liens_chanson(lignes) -> dict[str, tuple[str, str]]:
    liens: dict[str, tuple[str, str]] = {}
    for brut in lignes or []:
        if not isinstance(brut, dict) or not _est_liaison(brut):
            continue
        if str(brut.get("origine") or "") != "chanson":
            continue
        identifiant = str(brut.get("id_generation") or "").strip()
        if not identifiant:
            continue
        liens[identifiant] = (
            str(brut.get("fichier") or "").strip(),
            str(brut.get("titre") or "").strip(),
        )
    return liens


def _est_liaison(ligne: dict) -> bool:
    return str(ligne.get("type_appel") or "") == "liaison"


def _est_reprise(ligne: dict) -> bool:
    if ligne.get("reprise") is True:
        return True
    if str(ligne.get("type_appel") or "") == "reprise":
        return True
    return str(ligne.get("issue") or "") == "reprise"


def _est_assistant(ligne: dict, reprise: bool) -> bool:
    if str(ligne.get("type_appel") or "") == "assistant":
        return True
    return reprise and str(ligne.get("origine") or "") == "assistant"


def _moment(date: str) -> datetime | None:
    brut = (date or "").strip()
    if len(brut) >= 19:
        try:
            return datetime.strptime(brut[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    if len(brut) >= 10:
        try:
            return datetime.strptime(brut[:10], "%Y-%m-%d")
        except ValueError:
            return None
    return None


def _lundi(moment: datetime) -> str:
    return (moment.date() - timedelta(days=moment.weekday())).isoformat()


def _dans_periode(moment: datetime | None, filtre: str) -> bool:
    filtre = (filtre or "tout").strip()
    if filtre in ("", "tout"):
        return True
    if moment is None:
        return False
    if filtre.startswith("jour:"):
        return moment.strftime("%Y-%m-%d") == filtre[5:]
    if filtre.startswith("semaine:"):
        return _lundi(moment) == filtre[8:]
    if filtre.startswith("mois:"):
        return moment.strftime("%Y-%m") == filtre[5:]
    return False


def _egal(valeur: str, filtre: str) -> bool:
    return not filtre or valeur == filtre


def _montant(valeur):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    return float(valeur)


def _entier(valeur) -> int:
    if isinstance(valeur, bool) or valeur is None:
        return 0
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return 0


def _somme(lignes) -> float:
    return sum(ligne["cout"] or 0.0 for ligne in lignes)


def _nombre_chansons(lignes) -> int:
    return len({ligne["chanson"] for ligne in lignes if ligne["chanson"] and not ligne["copie"]})


def _bucket(lignes, issue: str) -> dict:
    return _bucket_lignes([ligne for ligne in lignes if ligne["issue"] == issue])


def _bucket_lignes(lignes) -> dict:
    return {
        "nombre": len(lignes),
        "cout": _somme(lignes),
        "chiffre": any(ligne["cout"] is not None for ligne in lignes),
    }


def _par_cle(lignes, champ: str) -> dict[str, dict]:
    groupes: dict[str, list] = {}
    for ligne in lignes:
        cle = ligne[champ]
        if not cle:
            continue
        groupes.setdefault(cle, []).append(ligne)
    return {cle: _bucket_lignes(groupes[cle]) for cle in sorted(groupes)}


def _par_couple(lignes) -> list[dict]:
    groupes: dict[tuple[str, str], list] = {}
    for ligne in lignes:
        groupes.setdefault((ligne["fournisseur"], ligne["modele"]), []).append(ligne)
    resultat = []
    for fournisseur, modele in sorted(groupes):
        bloc = _bucket_lignes(groupes[(fournisseur, modele)])
        resultat.append({"fournisseur": fournisseur, "modele": modele, **bloc})
    return resultat


def _par_type(lignes) -> list[dict]:
    groupes: dict[str, list] = {}
    for ligne in lignes:
        if ligne["reprise"]:
            continue
        groupes.setdefault(ligne["type_appel"], []).append(ligne)
    resultat = []
    for nom in sorted(groupes):
        bloc = _bucket_lignes(groupes[nom])
        resultat.append({"type": nom, **bloc})
    return resultat


def _par_chanson(lignes) -> list[dict]:
    groupes: dict[str, list] = {}
    titres: dict[str, str] = {}
    copies: dict[str, bool] = {}
    for ligne in lignes:
        groupes.setdefault(ligne["chanson"], []).append(ligne)
        if ligne["titre"]:
            titres[ligne["chanson"]] = ligne["titre"]
        copies[ligne["chanson"]] = copies.get(ligne["chanson"], False) or ligne["copie"]
    resultat = []
    for chanson in sorted(groupes, key=lambda nom: (titres.get(nom, "").casefold(), nom)):
        bloc = _bucket_lignes(groupes[chanson])
        resultat.append(
            {
                "chanson": chanson,
                "titre": titres.get(chanson, ""),
                "copie": copies.get(chanson, False),
                **bloc,
            }
        )
    return resultat


def _choix(lignes) -> dict:
    jours = sorted({ligne["jour"] for ligne in lignes if ligne["jour"]})
    semaines = sorted({ligne["semaine"] for ligne in lignes if ligne["semaine"]})
    mois = sorted({ligne["mois"] for ligne in lignes if ligne["mois"]})
    fournisseurs = sorted({ligne["fournisseur"] for ligne in lignes if ligne["fournisseur"]})
    types = sorted({ligne["type_appel"] for ligne in lignes if ligne["type_appel"] and not ligne["reprise"]})
    vues: dict[str, str] = {}
    copies: dict[str, bool] = {}
    for ligne in lignes:
        if not ligne["chanson"]:
            continue
        if ligne["titre"]:
            vues[ligne["chanson"]] = ligne["titre"]
        else:
            vues.setdefault(ligne["chanson"], "")
        copies[ligne["chanson"]] = copies.get(ligne["chanson"], False) or ligne["copie"]
    chansons = [
        {"chanson": nom, "titre": vues[nom], "copie": copies.get(nom, False)}
        for nom in sorted(vues, key=lambda nom: ((vues[nom] or nom).casefold(), nom))
    ]
    return {
        "jours": jours,
        "semaines": semaines,
        "mois": mois,
        "fournisseurs": fournisseurs,
        "types": types,
        "chansons": chansons,
    }
