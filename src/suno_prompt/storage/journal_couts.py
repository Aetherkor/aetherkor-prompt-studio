"""Journal des coûts : une ligne JSON par appel, jamais réécrite.

Aucune clé API et aucun texte de prompt n'y entre. Une erreur d'écriture
reste silencieuse pour l'utilisateur et va au plus dans journal.log.
L'heure de pointe reste « inconnu » tant qu'une source fiable n'est pas connue.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path

from ..core.cout import arrondir_cout, calculer_cout, date_tarifs
from .journal import journaliser

_VERROUS: dict[str, threading.Lock] = {}
_GARDE = threading.Lock()


def chemin_journal_couts(dossier) -> Path:
    return Path(dossier) / "couts" / "journal_couts.jsonl"


def _verrou_de(dossier) -> threading.Lock:
    cle = str(Path(dossier).resolve())
    with _GARDE:
        verrou = _VERROUS.get(cle)
        if verrou is None:
            verrou = threading.Lock()
            _VERROUS[cle] = verrou
        return verrou


def _maintenant() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _prix(config: dict, cle: str):
    if not isinstance(config, dict):
        return None
    valeur = config.get(cle)
    if valeur is None or valeur == "":
        return None
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return None


def _jetons(usage, cle: str) -> int:
    if not isinstance(usage, dict):
        return 0
    try:
        return int(usage.get(cle) or 0)
    except (TypeError, ValueError):
        return 0


def _nombre(valeur):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    return float(valeur)


def lire_journal_couts(dossier) -> list[dict]:
    chemin = chemin_journal_couts(dossier)
    if not chemin.is_file():
        return []
    try:
        texte = chemin.read_text(encoding="utf-8")
    except OSError:
        return []
    lignes = []
    for brut in texte.splitlines():
        brut = brut.strip()
        if not brut:
            continue
        try:
            data = json.loads(brut)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            lignes.append(data)
    return lignes


def _ecrire_lignes(dossier, lignes: list[dict]) -> bool:
    if not lignes:
        return True
    try:
        payload = "".join(
            json.dumps(ligne, ensure_ascii=False) + "\n" for ligne in lignes
        )
    except (TypeError, ValueError):
        journaliser(dossier, "Journal des coûts : ligne illisible, non écrite.")
        return False
    chemin = chemin_journal_couts(dossier)
    try:
        with _verrou_de(dossier):
            chemin.parent.mkdir(parents=True, exist_ok=True)
            with chemin.open("a", encoding="utf-8") as fichier:
                fichier.write(payload)
                fichier.flush()
    except OSError:
        journaliser(dossier, "Journal des coûts : écriture impossible.")
        return False
    return True


class JournalCouts:
    """Reçoit les appels d'un même geste de l'utilisateur."""

    def __init__(
        self,
        dossier,
        *,
        id_generation: str = "",
        source_tarif: str = "catalogue",
        date_tarifs: str = "",
        titre: str = "",
        id_morceau: str = "",
    ):
        self.dossier = Path(dossier)
        self.id_generation = (id_generation or "").strip() or uuid.uuid4().hex
        self.source_tarif = source_tarif if source_tarif in ("catalogue", "parametres") else "catalogue"
        self.date_tarifs = date_tarifs or ""
        self.titre = titre or ""
        self.id_morceau = id_morceau or ""

    def _date_ligne(self, config) -> str:
        """Le catalogue donne sa date. Des prix modifiés laissent la date vide."""
        if self.date_tarifs or self.source_tarif != "catalogue":
            return self.date_tarifs
        connue = date_tarifs(config if isinstance(config, dict) else None)
        if connue:
            self.date_tarifs = connue
        return self.date_tarifs

    def noter_appel(
        self,
        *,
        type_appel: str,
        fournisseur: str,
        modele: str,
        usage,
        config: dict,
        issue: str,
    ) -> None:
        try:
            if issue == "ok":
                cout = arrondir_cout(calculer_cout(config if isinstance(config, dict) else {}, usage))
                jetons = usage if isinstance(usage, dict) else None
            else:
                cout = None
                jetons = None
            ligne = {
                "date": _maintenant(),
                "id_generation": self.id_generation,
                "fournisseur": fournisseur or "",
                "modele": modele or "",
                "type_appel": type_appel or "",
                "jetons_entree": _jetons(jetons, "prompt_tokens"),
                "jetons_sortie": _jetons(jetons, "completion_tokens"),
                "jetons_raisonnement": _jetons(jetons, "reasoning_tokens"),
                "prix_prompt": _prix(config, "prix_prompt"),
                "prix_completion": _prix(config, "prix_completion"),
                "source_tarif": self.source_tarif,
                "date_tarifs": self._date_ligne(config),
                "cout_usd": cout,
                "heure_pointe": "inconnu",
                "issue": issue,
                "titre": self.titre,
                "id_morceau": self.id_morceau,
            }
        except Exception:
            journaliser(self.dossier, "Journal des coûts : ligne illisible, non écrite.")
            return
        _ecrire_lignes(self.dossier, [ligne])

    def lier(self, fichier: str, titre: str) -> bool:
        """Ajoute le lien entre ce geste et le fichier. Les lignes déjà écrites restent."""
        if titre:
            self.titre = str(titre)
        nom = str(fichier or "")
        if nom:
            self.id_morceau = nom
        return _ecrire_lignes(
            self.dossier,
            [
                {
                    "date": _maintenant(),
                    "id_generation": self.id_generation,
                    "type_appel": "liaison",
                    "origine": "chanson",
                    "fichier": nom,
                    "titre": str(titre or ""),
                    "id_morceau": nom,
                    "heure_pointe": "inconnu",
                    "issue": "ok",
                    "source_tarif": self.source_tarif,
                    "date_tarifs": self.date_tarifs,
                }
            ],
        )

    def marquer_message(self, fichier: str, index: int) -> None:
        """Marque un message d'assistant déjà payé, pour que la reprise ne le reprenne pas."""
        _ecrire_lignes(
            self.dossier,
            [
                {
                    "date": _maintenant(),
                    "id_generation": self.id_generation,
                    "type_appel": "liaison",
                    "origine": "assistant",
                    "fichier": str(fichier or ""),
                    "index": int(index),
                    "heure_pointe": "inconnu",
                    "issue": "ok",
                }
            ],
        )


def _est_une_copie(data: dict) -> bool:
    return bool(str(data.get("copie_de") or "").strip())


def _lire_json(chemin: Path) -> dict | None:
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _fichiers_json(dossier: Path) -> list[Path]:
    if not dossier.is_dir():
        return []
    return sorted(chemin for chemin in dossier.glob("*.json") if chemin.is_file())


def _deja_repris(lignes: list[dict]) -> tuple[set[str], set[str], set[tuple[str, int]]]:
    cles: set[str] = set()
    chansons: set[str] = set()
    messages: set[tuple[str, int]] = set()
    for ligne in lignes:
        cle = ligne.get("cle_reprise")
        if isinstance(cle, str) and cle:
            cles.add(cle)
        origine = ligne.get("origine")
        fichier = ligne.get("fichier")
        if isinstance(fichier, str) and fichier and origine != "assistant":
            chansons.add(fichier)
        id_morceau = ligne.get("id_morceau")
        if isinstance(id_morceau, str) and id_morceau:
            chansons.add(id_morceau)
        if origine == "assistant" and isinstance(fichier, str) and fichier and "index" in ligne:
            try:
                messages.add((fichier, int(ligne["index"])))
            except (TypeError, ValueError):
                continue
    return cles, chansons, messages


def _ligne_reprise_chanson(nom: str, data: dict, cle: str) -> dict:
    usage = data.get("usage_tokens")
    titre = str(data.get("titre_chanson") or "").strip() or str(data.get("titre") or "").strip()
    return {
        "date": str(data.get("date") or ""),
        "id_generation": "",
        "fournisseur": str(data.get("fournisseur") or ""),
        "modele": str(data.get("modele") or ""),
        "type_appel": "reprise",
        "reprise": True,
        "origine": "chanson",
        "fichier": nom,
        "cle_reprise": cle,
        "jetons_entree": _jetons(usage, "prompt_tokens"),
        "jetons_sortie": _jetons(usage, "completion_tokens"),
        "jetons_raisonnement": _jetons(usage, "reasoning_tokens"),
        "cout_usd": _nombre(data.get("cout_usd")),
        "heure_pointe": "inconnu",
        "issue": "reprise",
        "titre": titre,
        "id_morceau": nom,
    }


def _ligne_reprise_message(nom: str, data: dict, index: int, message: dict, cle: str) -> dict:
    usage = message.get("usage")
    return {
        "date": str(message.get("date") or ""),
        "id_generation": "",
        "fournisseur": str(data.get("fournisseur") or ""),
        "modele": "",
        "type_appel": "reprise",
        "reprise": True,
        "origine": "assistant",
        "fichier": nom,
        "index": index,
        "cle_reprise": cle,
        "jetons_entree": _jetons(usage, "prompt_tokens"),
        "jetons_sortie": _jetons(usage, "completion_tokens"),
        "jetons_raisonnement": _jetons(usage, "reasoning_tokens"),
        "cout_usd": _nombre(message.get("cout_usd")),
        "heure_pointe": "inconnu",
        "issue": "reprise",
        "titre": "",
        "id_morceau": "",
    }


def _message_a_reprendre(message: dict) -> bool:
    if _nombre(message.get("cout_usd")) is not None:
        return True
    usage = message.get("usage")
    return isinstance(usage, dict) and bool(usage)


def _ids_generation(lignes: list[dict]) -> set[str]:
    ids: set[str] = set()
    for ligne in lignes:
        identifiant = ligne.get("id_generation")
        if isinstance(identifiant, str) and identifiant.strip():
            ids.add(identifiant.strip())
    return ids


def reprendre_historique(dossier) -> int:
    """Reprend les coûts déjà enregistrés. Un second appel n'ajoute rien.

    Les copies (copie_de) sont ignorées. Le détail par type d'appel n'est pas reconstruit.
    Une chanson dont l'id_generation est déjà dans le journal n'est pas reprise,
    même si la ligne de liaison n'a pas pu être écrite.
    """
    dossier = Path(dossier)
    existantes = lire_journal_couts(dossier)
    cles, chansons, messages = _deja_repris(existantes)
    ids = _ids_generation(existantes)
    nouvelles: list[dict] = []
    for chemin in _fichiers_json(dossier / "saved_prompts"):
        data = _lire_json(chemin)
        if data is None or _est_une_copie(data):
            continue
        identifiant = str(data.get("id_generation") or "").strip()
        if identifiant and identifiant in ids:
            continue
        if chemin.name in chansons:
            continue
        date = str(data.get("date") or "")
        cle = f"chanson:{chemin.name}:{date}"
        if cle in cles:
            continue
        nouvelles.append(_ligne_reprise_chanson(chemin.name, data, cle))
        cles.add(cle)
        chansons.add(chemin.name)
    for chemin in _fichiers_json(dossier / "conversations"):
        data = _lire_json(chemin)
        if data is None:
            continue
        brut = data.get("messages")
        if not isinstance(brut, list):
            continue
        for index, message in enumerate(brut):
            if not isinstance(message, dict) or not _message_a_reprendre(message):
                continue
            if (chemin.name, index) in messages:
                continue
            date = str(message.get("date") or "")
            cle = f"assistant:{chemin.name}:{index}:{date}"
            if cle in cles:
                continue
            nouvelles.append(_ligne_reprise_message(chemin.name, data, index, message, cle))
            cles.add(cle)
            messages.add((chemin.name, index))
    if not nouvelles:
        return 0
    if not _ecrire_lignes(dossier, nouvelles):
        return 0
    return len(nouvelles)
