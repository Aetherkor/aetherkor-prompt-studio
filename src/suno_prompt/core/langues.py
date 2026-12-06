"""Langues d'un morceau : langue principale, langue de section, mélange."""

from __future__ import annotations

import re
from functools import lru_cache

from .catalogues import liste_langues
from .structure import morceau_sans_mots
from .texte import cle_section, decouper_sections

_ANGLAIS = {
    "Français": "French",
    "Anglais": "English",
    "Espagnol": "Spanish",
    "Italien": "Italian",
    "Allemand": "German",
    "Portugais": "Portuguese",
    "Néerlandais": "Dutch",
    "Suédois": "Swedish",
    "Norvégien": "Norwegian",
    "Russe": "Russian",
    "Polonais": "Polish",
    "Tchèque": "Czech",
    "Roumain": "Romanian",
    "Ukrainien": "Ukrainian",
    "Grec": "Greek",
    "Japonais": "Japanese",
    "Coréen": "Korean",
    "Chinois": "Chinese",
    "Hindi": "Hindi",
    "Thaï": "Thai",
    "Vietnamien": "Vietnamese",
    "Indonésien": "Indonesian",
    "Arabe": "Arabic",
    "Turc": "Turkish",
}

_SEPARATEUR = re.compile(
    r"\s*(?:,|;|/|\+|&|\bet\b|\band\b)\s*",
    re.IGNORECASE,
)

_MOTIFS_MELANGE = (
    "bilingue",
    "bilingual",
    "mélange de langue",
    "melange de langue",
)

# La langue doit suivre la section, pas seulement apparaître ailleurs dans le thème.
_SECTION = (
    r"paroles?|lyrics?|chansons?|couplets?|refrains?|ponts?|strophes?|sections?|"
    r"verses?|chorus(?:es)?|bridges?|intros?|outros?|"
    r"pre-chorus(?:es)?|pré-refrains?|drops?|"
    r"chant(?:s|e(?:r|s)?|é(?:e?s?)?)?"
)
_ECART = r"(?:\s+\w+){0,2}?"

_PREFIXE_UNIQUE = "Écris les paroles uniquement en "


def est_francais(langue: str) -> bool:
    return str(langue or "").strip().casefold() in {"français", "francais"}


def _catalogue() -> dict[str, str]:
    return {nom.casefold(): nom for nom in liste_langues()}


def parties_brutes(valeur) -> list[str]:
    texte = str(valeur or "").strip()
    if not texte:
        return []
    return [morceau.strip() for morceau in _SEPARATEUR.split(texte) if morceau.strip()]


def langue_de_section(valeur) -> str:
    """Une langue du catalogue, ou une chaîne vide si ce n'en est pas une."""
    texte = str(valeur or "").strip()
    if not texte or len(parties_brutes(texte)) != 1:
        return ""
    return _catalogue().get(texte.casefold(), "")


def langue_de_morceau(valeur) -> str:
    """Une langue connue, ou plusieurs langues connues jointes par « et ».

    Une partie inconnue (par exemple Klingon) fait rejeter toute la valeur.
    """
    morceaux = parties_brutes(valeur)
    if not morceaux:
        return ""
    catalogue = _catalogue()
    connues: list[str] = []
    for morceau in morceaux:
        connue = catalogue.get(morceau.casefold(), "")
        if not connue:
            return ""
        if connue not in connues:
            connues.append(connue)
    if len(connues) == 1:
        return connues[0]
    return " et ".join(connues)


def langue_principale(projet) -> str:
    texte = str(getattr(projet, "langue", "") or "").strip()
    return texte or "Français"


def langue_effective(section, principale: str) -> str:
    """Vide : la langue principale. Sinon la langue écrite sur la section."""
    brut = str(getattr(section, "langue", "") or "").strip()
    if not brut:
        return principale
    return langue_de_section(brut) or brut


def langues_nommees(texte: str) -> list[str]:
    bas = (texte or "").casefold()
    trouvees: list[str] = []
    for nom in liste_langues():
        if re.search(rf"(?<![\w]){re.escape(nom.casefold())}(?![\w])", bas):
            trouvees.append(nom)
    return trouvees


def _alternation(noms) -> str:
    tries = sorted({str(nom).casefold() for nom in noms if nom}, key=len, reverse=True)
    return "|".join(re.escape(nom) for nom in tries)


@lru_cache(maxsize=1)
def _expressions_langue():
    """« couplets en français », « chorus in English », « couplets dans une langue »."""
    noms = _alternation(list(liste_langues()) + list(_ANGLAIS.values()))
    qualifie = re.compile(
        rf"(?<![\w])(?:{_SECTION})(?![\w]){_ECART}\s+(?:en|in)\s+({noms})(?![\w])"
    )
    rattache = re.compile(
        rf"(?<![\w])(?:{_SECTION})(?![\w]){_ECART}\s+dans\s+une\s+(?:autre\s+)?langues?(?![\w])"
        rf"|(?<![\w])langues?\s+(?:du|de\s+la|des|d')\s+(?:{_SECTION})(?![\w])"
    )
    return qualifie, rattache


def _nom_catalogue(mot: str) -> str:
    bas = str(mot or "").casefold()
    connu = _catalogue().get(bas, "")
    if connu:
        return connu
    for nom, anglais in _ANGLAIS.items():
        if anglais.casefold() == bas:
            return nom
    return ""


def _langues_qualifiees(texte: str) -> list[str]:
    """Langues qui qualifient directement les paroles ou une section."""
    bas = (texte or "").casefold()
    qualifie, _rattache = _expressions_langue()
    trouvees: list[str] = []
    for match in qualifie.finditer(bas):
        nom = _nom_catalogue(match.group(1))
        if nom and nom not in trouvees:
            trouvees.append(nom)
    ordre = {nom: index for index, nom in enumerate(liste_langues())}
    trouvees.sort(key=lambda nom: ordre.get(nom, len(ordre)))
    return trouvees


def demande_prioritaire(texte: str, langue_principale_texte: str) -> bool:
    """Le thème ou la consigne demande une répartition, avant la langue par défaut.

    Une langue compte lorsqu'elle qualifie les paroles ou une section
    (« couplets en français », « chorus in English »), lorsque « langue »
    est rattaché à une section, ou lorsqu'un mélange est explicite.
    Une nationalité séparée d'un mot comme chanson ou refrain décrit le sujet.
    ``langue_principale_texte`` reste pour les appelants : il ne déclenche pas la demande.
    """
    bas = (texte or "").casefold()
    if any(motif in bas for motif in _MOTIFS_MELANGE):
        return True
    qualifie, rattache = _expressions_langue()
    return bool(qualifie.search(bas) or rattache.search(bas))


def _sections_chantees(projet) -> list:
    return [
        section
        for section in (getattr(projet, "structure", None) or [])
        if getattr(section, "paroles", "") not in ("instrumental", "vocalises")
    ]


def _parties_principales(principale: str) -> list[str]:
    connue = langue_de_morceau(principale)
    if connue and " et " in connue:
        return connue.split(" et ")
    if connue:
        return [connue]
    return [principale] if principale else []


def _ordonner(noms, tete) -> list[str]:
    resultat: list[str] = []
    for nom in list(tete) + list(noms):
        if nom and nom not in resultat:
            resultat.append(nom)
    return resultat


def langues_du_morceau(projet) -> list[str]:
    """Langues réellement utilisées pour des paroles. Une seule, ou plusieurs."""
    if getattr(projet, "instrumental", False) or morceau_sans_mots(projet):
        return []
    principale = langue_principale(projet)
    parties = _parties_principales(principale)
    theme = getattr(projet, "theme", "") or ""
    du_theme = _langues_qualifiees(theme) if demande_prioritaire(theme, principale) else []
    explicites: list[str] = []
    for section in _sections_chantees(projet):
        brut = str(getattr(section, "langue", "") or "").strip()
        if not brut:
            continue
        explicites.append(langue_de_section(brut) or brut)
    if not explicites and not du_theme:
        return parties
    return _ordonner(explicites + du_theme, parties)


def formule_langues_style(projet) -> str:
    """Courte formule anglaise, seulement quand plusieurs langues sont utilisées."""
    noms = langues_du_morceau(projet)
    if len(noms) < 2:
        return ""
    mots = [_ANGLAIS.get(nom, nom) for nom in noms]
    if len(mots) == 2:
        coeur = f"{mots[0]} and {mots[1]}"
    else:
        coeur = ", ".join(mots[:-1]) + " and " + mots[-1]
    return f"{coeur} lyrics"


def _langues_cibles(projet, sections) -> list[tuple[str, str]]:
    principale = langue_principale(projet)
    par_cle: dict[str, object] = {}
    for section in getattr(projet, "structure", None) or []:
        par_cle.setdefault(cle_section(section.nom), section)
    resultat: list[tuple[str, str]] = []
    vus: set[str] = set()
    for nom in sections or []:
        cle = cle_section(str(nom))
        if not cle or cle in vus:
            continue
        vus.add(cle)
        section = par_cle.get(cle)
        if section is not None and getattr(section, "paroles", "") in (
            "vocalises",
            "instrumental",
        ):
            continue
        if section is None:
            langue = principale
        else:
            langue = langue_effective(section, principale)
        resultat.append((str(nom).strip(), langue))
    return resultat


def _langues_explicites(projet) -> list[tuple[str, str]]:
    resultat: list[tuple[str, str]] = []
    vus: set[str] = set()
    for section in _sections_chantees(projet):
        cle = cle_section(section.nom)
        if cle in vus:
            continue
        brut = str(getattr(section, "langue", "") or "").strip()
        if not brut:
            continue
        vus.add(cle)
        resultat.append((section.nom, langue_de_section(brut) or brut))
    return resultat


def _phrase_repartition(langue: str) -> str:
    return (
        "Répartis les langues comme demandé dans le thème ou la consigne. "
        "Cette demande passe avant la langue par défaut. "
        f"Langue principale : {langue}. "
        "Elle ne couvre que les sections dont la langue n'est pas précisée."
    )


def _phrase_sections(langue: str, details: list[tuple[str, str]], garde: bool) -> str:
    morceaux = ", ".join(f"[{nom}] en {lg}" for nom, lg in details)
    if garde:
        return (
            f"Langue principale : {langue}. "
            f"Garde la langue de chaque section : {morceaux}."
        )
    return (
        f"Langue principale : {langue}. "
        f"Langue des sections qui en ont une : {morceaux}. "
        "Une section sans langue indiquée reste dans la langue principale."
    )


def _phrase_melange(langue: str) -> str:
    connue = langue_de_morceau(langue)
    if connue and " et " in connue:
        premiere = connue.split(" et ")[0]
        return (
            f"Langue principale : {premiere}. "
            f"Le morceau mêle {connue}. "
            "Répartis ces langues, sans t'en tenir à une seule."
        )
    return f"{_PREFIXE_UNIQUE}{langue}."


def consigne_paroles(projet, texte_prioritaire: str = "", sections=None) -> str:
    """Consigne de langue des paroles. Une seule langue garde la phrase historique."""
    langue = langue_principale(projet)
    theme = getattr(projet, "theme", "") or ""
    if demande_prioritaire(texte_prioritaire, langue) or demande_prioritaire(theme, langue):
        return _phrase_repartition(langue)
    if sections is not None:
        cibles = _langues_cibles(projet, sections)
        distinctes: list[str] = []
        for _nom, lg in cibles:
            if lg not in distinctes:
                distinctes.append(lg)
        if len(distinctes) <= 1:
            return f"{_PREFIXE_UNIQUE}{distinctes[0] if distinctes else langue}."
        return _phrase_sections(langue, cibles, garde=True)
    details = _langues_explicites(projet)
    if details:
        return _phrase_sections(langue, details, garde=False)
    return _phrase_melange(langue)


def description_langue_utilisateur(projet, texte_prioritaire: str = "") -> str:
    """Ligne « Langue des paroles ». Une seule langue reste le nom, sans phrase autour."""
    phrase = consigne_paroles(projet, texte_prioritaire)
    if phrase.startswith(_PREFIXE_UNIQUE) and phrase.endswith("."):
        return phrase[len(_PREFIXE_UNIQUE) : -1]
    return phrase


def a_besoin_de_traduction(projet) -> bool:
    if projet is None or getattr(projet, "instrumental", False) or morceau_sans_mots(projet):
        return False
    return any(not est_francais(langue) for langue in langues_du_morceau(projet))


def indices_deja_en_francais(projet, paroles: str) -> set[int]:
    """Blocs déjà en français : le code les recopie, le modèle ne les voit pas."""
    if projet is None:
        return set()
    blocs = decouper_sections(
        paroles,
        sections_connues=[
            getattr(section, "nom", "")
            for section in (getattr(projet, "structure", None) or [])
        ],
    )
    if not blocs:
        return set()
    principale = langue_principale(projet)
    theme = getattr(projet, "theme", "") or ""
    theme_etranger = any(not est_francais(langue) for langue in _langues_qualifiees(theme))
    structure = list(getattr(projet, "structure", None) or [])
    if not structure:
        if theme_etranger:
            return set()
        parties = _parties_principales(principale)
        if parties and all(est_francais(langue) for langue in parties):
            return set(range(len(blocs)))
        return set()
    files: dict[str, list] = {}
    for section in structure:
        files.setdefault(cle_section(section.nom), []).append(section)
    indices: set[int] = set()
    for index, bloc in enumerate(blocs):
        file = files.get(cle_section(bloc.nom)) or []
        section = file.pop(0) if file else None
        if section is not None and getattr(section, "paroles", "") in (
            "vocalises",
            "instrumental",
        ):
            continue
        if section is None:
            if theme_etranger:
                continue
            langue = principale
        else:
            brut = str(getattr(section, "langue", "") or "").strip()
            if not brut and theme_etranger:
                continue
            langue = langue_effective(section, principale)
        if est_francais(langue):
            indices.add(index)
    return indices
