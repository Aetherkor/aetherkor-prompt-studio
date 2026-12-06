"""Une seule correspondance français ↔ anglais des noms de section affichés."""

from __future__ import annotations

import re
import unicodedata

# Affichage français, valeur stockée = balise Suno (anglais).
SECTIONS_AFFICHEES = {
    "Intro": "Intro",
    "Verse": "Couplet",
    "Verse 1": "Couplet 1",
    "Verse 2": "Couplet 2",
    "Verse 3": "Couplet 3",
    "Pre-chorus": "Pré-refrain",
    "Pre-chorus 1": "Pré-refrain 1",
    "Pre-chorus 2": "Pré-refrain 2",
    "Chorus": "Refrain",
    "Post-chorus": "Après-refrain",
    "Post-chorus 1": "Après-refrain 1",
    "Post-chorus 2": "Après-refrain 2",
    "Bridge": "Pont",
    "Bridge 1": "Pont 1",
    "Bridge 2": "Pont 2",
    "Drop": "Drop",
    "Drop 1": "Drop 1",
    "Drop 2": "Drop 2",
    "Build-up": "Montée",
    "Build-up 1": "Montée 1",
    "Build-up 2": "Montée 2",
    "Breakdown": "Rupture",
    "Solo": "Solo",
    "Hook": "Accroche",
    "Outro": "Fin",
    "Interlude": "Entracte",
    "Coda": "Coda",
    "Spoken Word": "Texte parlé",
    "Instrumental Break": "Passage instrumental",
    "Final Chorus": "Refrain final",
}


def _plier(nom: str) -> str:
    """Casse, accents, tirets et espaces ne comptent pas."""
    texte = unicodedata.normalize("NFD", " ".join((nom or "").split()).casefold())
    texte = "".join(caractere for caractere in texte if unicodedata.category(caractere) != "Mn")
    return re.sub(r"[\s\-–—]+", "", texte)


def _formes() -> frozenset[str]:
    formes: set[str] = set()
    for anglais, francais in SECTIONS_AFFICHEES.items():
        for nom in (anglais, francais):
            plie = _plier(nom)
            if plie:
                formes.add(plie)
    return frozenset(formes)


_FORMES = _formes()


def est_nom_affiche(nom: str) -> bool:
    """Vrai pour un libellé de l'interface, avec ou sans numéro."""
    plie = _plier(nom)
    if len(plie) < 2:
        return False
    if plie in _FORMES:
        return True
    base = re.sub(r"\d+$", "", plie)
    return bool(base) and base != plie and base in _FORMES
