"""Historique des versions d'un morceau. Sans Qt, sans fichier, sans clé."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime

from .modeles import Section, VoixNommee
from .voix import voix_depuis_liste

MAX_VERSIONS = 15

_CHAMPS_PROJET = (
    "theme",
    "styles",
    "instruments",
    "voix_types",
    "voix_timbres",
    "voix",
    "ensemble",
    "voix_hors",
    "instrumental",
    "voix_sans_paroles",
    "audace",
    "langue",
    "exclude",
    "longueur",
    "tempo_bpm",
    "tonalite",
    "mode_musical",
    "signature_rythmique",
)


def maintenant() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def instantane_projet(projet) -> dict:
    """Réglages utiles du morceau. Jamais de clé, de jeton ni d'en-tête."""
    data: dict = {}
    for champ in _CHAMPS_PROJET:
        valeur = getattr(projet, champ, None)
        if champ == "voix":
            data["voix"] = [
                item.vers_dict()
                for item in (valeur or [])
                if isinstance(item, VoixNommee)
            ]
            continue
        if isinstance(valeur, list):
            data[champ] = list(valeur)
        elif isinstance(valeur, bool):
            data[champ] = valeur
        else:
            data[champ] = "" if valeur is None else valeur
    data["structure"] = [
        section.vers_dict() for section in (getattr(projet, "structure", None) or [])
    ]
    return data


def appliquer_instantane(projet, data: dict) -> None:
    """Remet les réglages d'un instantané. Un champ absent est laissé tel quel."""
    if not isinstance(data, dict) or projet is None:
        return
    for champ in _CHAMPS_PROJET:
        if champ not in data:
            continue
        valeur = data[champ]
        if champ == "voix":
            projet.voix = voix_depuis_liste(valeur)
            continue
        actuel = getattr(projet, champ, None)
        if isinstance(actuel, list):
            setattr(projet, champ, list(valeur or []))
        elif isinstance(actuel, bool):
            setattr(projet, champ, bool(valeur))
        else:
            setattr(projet, champ, valeur)
    if isinstance(data.get("structure"), list):
        projet.structure = [Section.depuis(item) for item in data["structure"]]


@dataclass
class VersionMorceau:
    date: str
    origine: str
    libelle: str
    paroles: str
    prompt_style: str
    traduction: str
    titre_chanson: str
    projet: dict

    def vers_dict(self) -> dict:
        projet = self.projet if isinstance(self.projet, dict) else {}
        return {
            "date": self.date,
            "origine": self.origine,
            "libelle": self.libelle,
            "paroles": self.paroles or "",
            "prompt_style": self.prompt_style or "",
            "traduction": self.traduction or "",
            "titre_chanson": self.titre_chanson or "",
            "projet": copy.deepcopy(projet),
        }


def version_depuis(data: dict) -> VersionMorceau | None:
    if not isinstance(data, dict):
        return None
    projet = data.get("projet") if isinstance(data.get("projet"), dict) else {}
    return VersionMorceau(
        date=str(data.get("date") or ""),
        origine=str(data.get("origine") or ""),
        libelle=str(data.get("libelle") or ""),
        paroles=str(data.get("paroles") or ""),
        prompt_style=str(data.get("prompt_style") or ""),
        traduction=str(data.get("traduction") or ""),
        titre_chanson=str(data.get("titre_chanson") or ""),
        projet=copy.deepcopy(projet),
    )


class HistoriqueVersions:
    """Pile bornée à 15. La première génération reste si elle est encore en tête."""

    def __init__(self):
        self.versions: list[VersionMorceau] = []
        self.curseur = -1

    def courante(self) -> VersionMorceau | None:
        if 0 <= self.curseur < len(self.versions):
            return self.versions[self.curseur]
        return None

    def peut_annuler(self) -> bool:
        return self.curseur > 0

    def peut_retablir(self) -> bool:
        return 0 <= self.curseur < len(self.versions) - 1

    def enregistrer(self, version: VersionMorceau) -> None:
        if self.curseur < len(self.versions) - 1:
            del self.versions[self.curseur + 1 :]
        self.versions.append(version)
        self._borner()
        self.curseur = len(self.versions) - 1

    def _borner(self) -> None:
        while len(self.versions) > MAX_VERSIONS:
            if (
                len(self.versions) > 1
                and self.versions[0].origine == "generation"
            ):
                del self.versions[1]
            else:
                del self.versions[0]

    def annuler(self) -> VersionMorceau | None:
        if not self.peut_annuler():
            return None
        self.curseur -= 1
        return self.versions[self.curseur]

    def retablir(self) -> VersionMorceau | None:
        if not self.peut_retablir():
            return None
        self.curseur += 1
        return self.versions[self.curseur]

    def restaurer(self, index: int) -> VersionMorceau | None:
        """La version choisie devient la courante. L'état actuel reste dans la pile."""
        if not isinstance(index, int) or not (0 <= index < len(self.versions)):
            return None
        if index == self.curseur:
            return self.versions[self.curseur]
        choisi = self.versions[index]
        self.enregistrer(
            VersionMorceau(
                date=maintenant(),
                origine="restauration",
                libelle=f"Restauration : {choisi.libelle}",
                paroles=choisi.paroles,
                prompt_style=choisi.prompt_style,
                traduction=choisi.traduction,
                titre_chanson=choisi.titre_chanson,
                projet=copy.deepcopy(choisi.projet),
            )
        )
        return self.courante()

    def vers_dicts(self) -> list[dict]:
        return [version.vers_dict() for version in self.versions]


def historique_depuis(liste, index=None) -> HistoriqueVersions:
    """Une sauvegarde sans `versions` donne un historique vide."""
    historique = HistoriqueVersions()
    if not isinstance(liste, list):
        return historique
    for item in liste:
        version = version_depuis(item)
        if version is not None:
            historique.versions.append(version)
    if not historique.versions:
        return historique
    if isinstance(index, int) and 0 <= index < len(historique.versions):
        historique.curseur = index
    else:
        historique.curseur = len(historique.versions) - 1
    return historique
