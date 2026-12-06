"""Images qui reviennent dans les paroles déjà enregistrées. Rien n'est envoyé à l'IA."""

from __future__ import annotations

import re

from .sortie import _plier

CONSEIL_MOTS_USES = "Tu peux les ajouter aux mots usés si tu veux les éviter."

_MOT = re.compile(r"[^\W\d_]+", re.UNICODE)
_CROCHETS = re.compile(r"\[[^\]\n]*\]")

# Mots grammaticaux et noms de sections. Pas une liste d'images.
_VIDES = frozenset(
    {
        "the", "and", "for", "with", "from", "that", "this", "your", "you", "are",
        "was", "were", "have", "has", "had", "not", "but", "all", "can", "will",
        "just", "like", "when", "what", "how", "our", "out", "into", "over",
        "then", "than", "too", "very", "also", "there", "here", "they", "them",
        "she", "her", "his", "him", "its", "who", "why", "where", "which",
        "would", "could", "should", "about", "after", "before", "again", "still",
        "only", "more", "most", "some", "any", "yes", "hey", "yeah", "whoa",
        "ooh", "hmm", "ahh", "aha",
        "les", "des", "une", "est", "sont", "dans", "pour", "avec", "sans",
        "sur", "sous", "par", "que", "qui", "quoi", "dont", "pas", "plus",
        "moins", "tres", "tout", "toute", "tous", "toutes", "mon", "ton", "son",
        "mes", "tes", "ses", "notre", "votre", "leur", "leurs", "nous", "vous",
        "ils", "elles", "elle", "moi", "toi", "lui", "eux", "cette", "ces",
        "cet", "comme", "quand", "alors", "puis", "encore", "deja", "bien",
        "aussi", "meme", "autre", "autres", "fait", "faire", "etre", "ete",
        "suis", "es", "aux", "du", "au", "en", "ne", "se", "ce", "ca", "sa",
        "ma", "ta", "un", "de", "le", "la", "et", "ou", "je", "tu", "il", "on",
        "me", "te", "y", "mais", "donc", "car", "ni", "or", "si", "oh", "ah",
        "ha", "na", "hey",
        "intro", "verse", "verses", "chorus", "prechorus", "bridge", "outro",
        "drop", "breakdown", "buildup", "build", "solo", "hook", "refrain",
        "couplet", "pont", "instrumental", "break", "interlude", "ending",
        "final", "postchorus",
    }
)


def images_frequentes(
    paroles: list[str], *, minimum: int = 2, plafond: int = 12
) -> list[tuple[str, int]]:
    """Mots de contenu présents dans au moins `minimum` textes. Un texte compte une fois."""
    comptes: dict[str, int] = {}
    surfaces: dict[str, dict[str, int]] = {}
    for texte in paroles:
        sans_tags = _CROCHETS.sub(" ", texte or "")
        vus: dict[str, str] = {}
        for mot in _MOT.findall(sans_tags):
            plie = _plier(mot)
            if len(plie) < 3 or plie in _VIDES or plie in vus:
                continue
            vus[plie] = mot
        for plie, surface in vus.items():
            comptes[plie] = comptes.get(plie, 0) + 1
            par_forme = surfaces.setdefault(plie, {})
            par_forme[surface] = par_forme.get(surface, 0) + 1
    retenus = [(plie, nombre) for plie, nombre in comptes.items() if nombre >= minimum]
    retenus.sort(key=lambda item: (-item[1], item[0]))
    resultat = []
    for plie, nombre in retenus[:plafond]:
        formes = surfaces[plie]
        affichage = sorted(formes, key=lambda forme: (-formes[forme], forme))[0]
        resultat.append((affichage, nombre))
    return resultat


def formuler_images(images: list[tuple[str, int]]) -> str:
    if not images:
        return (
            "Aucune image répétée dans les 20 derniers morceaux. "
            + CONSEIL_MOTS_USES
        )
    lignes = [f"{mot} — {nombre} morceaux" for mot, nombre in images]
    lignes.append(CONSEIL_MOTS_USES)
    return "\n".join(lignes)
