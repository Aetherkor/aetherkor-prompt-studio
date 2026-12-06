"""Textes affichés à l'écran. Les valeurs enregistrées restent celles du catalogue."""

from __future__ import annotations

from ..core.noms_sections import SECTIONS_AFFICHEES as _SECTIONS

_REGLAGES = {
    "auto": "automatique",
    "Auto": "Automatique",
    "paroles": "paroles chantées",
    "vocalises": "voix sans paroles",
    "instrumental": "instrumental",
}


def _base_numerotee(nom: str) -> tuple[str, str]:
    if " " not in nom:
        return "", ""
    base, numero = nom.rsplit(" ", 1)
    if not numero.isdigit() or base not in _SECTIONS:
        return "", ""
    return base, numero


def libelle_section(nom: str) -> str:
    """« Couplet (Verse) ». Une forme numérotée suit le même numéro."""
    nom = (nom or "").strip()
    if not nom:
        return "(sans nom)"
    francais = _SECTIONS.get(nom)
    if francais is None:
        base, numero = _base_numerotee(nom)
        if not base:
            return nom
        francais_base = _SECTIONS[base]
        if francais_base.casefold() == base.casefold():
            return f"{base} {numero}"
        return f"{francais_base} {numero} ({base} {numero})"
    if francais.casefold() == nom.casefold():
        return nom
    return f"{francais} ({nom})"


def valeur_section(texte: str) -> str:
    """Retrouve la balise Suno à partir du libellé français ou du nom anglais."""
    brut = (texte or "").strip()
    if not brut:
        return ""
    cle = brut.casefold()
    for anglais, francais in _SECTIONS.items():
        candidats = {anglais.casefold(), francais.casefold(), f"{francais} ({anglais})".casefold()}
        if cle in candidats:
            return anglais
    if " " in brut:
        tete, numero = brut.rsplit(" ", 1)
        if numero.isdigit():
            tete_cle = tete.casefold()
            for anglais, francais in _SECTIONS.items():
                if anglais.rsplit(" ", 1)[-1].isdigit():
                    continue
                if tete_cle in {anglais.casefold(), francais.casefold()}:
                    return f"{anglais} {numero}"
    return brut


def libelle_reglage(valeur: str) -> str:
    """« automatique » pour auto / Auto. Les autres valeurs du catalogue restent."""
    valeur = "" if valeur is None else str(valeur)
    return _REGLAGES.get(valeur, valeur)
