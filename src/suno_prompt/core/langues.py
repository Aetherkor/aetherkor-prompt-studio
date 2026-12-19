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
LANGUE_PRINCIPALE = "Langue principale"
LANGUE_DE_LA_SECTION = "Langue de la section"
_MODES_LANGUE_SECTION = frozenset({"garder", "principale", "poser", "inutilisable"})
_MODES_LANGUE_VOIX = frozenset({"garder", "section", "poser", "inutilisable"})


def est_francais(langue: str) -> bool:
    return str(langue or "").strip().casefold() in {"français", "francais"}


def _catalogue() -> dict[str, str]:
    return {nom.casefold(): nom for nom in liste_langues()}


def parties_brutes(valeur) -> list[str]:
    if isinstance(valeur, list):
        morceaux: list[str] = []
        for item in valeur:
            morceaux.extend(parties_brutes(item))
        return morceaux
    if isinstance(valeur, dict) or isinstance(valeur, bool) or valeur is None:
        return []
    texte = str(valeur or "").strip()
    if not texte:
        return []
    return [morceau.strip() for morceau in _SEPARATEUR.split(texte) if morceau.strip()]


def _texte_langue(valeur) -> str:
    if isinstance(valeur, list):
        return " et ".join(parties_brutes(valeur))
    if isinstance(valeur, dict) or isinstance(valeur, bool) or valeur is None:
        return ""
    return " ".join(str(valeur).split())


def est_langue_principale(valeur) -> bool:
    return _texte_langue(valeur).casefold() == LANGUE_PRINCIPALE.casefold()


def est_langue_de_la_section(valeur) -> bool:
    return _texte_langue(valeur).casefold() == LANGUE_DE_LA_SECTION.casefold()


def nom_langue(mot: str) -> str:
    """Nom français du catalogue, sinon le texte tel quel."""
    texte = " ".join(str(mot or "").split())
    if not texte:
        return ""
    return _nom_catalogue(texte) or texte


def _a_une_lettre(texte: str) -> bool:
    return any(caractere.isalpha() for caractere in str(texte or ""))


def parties_langues_utilisables(valeur) -> list[str]:
    """Langues gardées. Une partie sans lettre n'est pas une langue."""
    noms: list[str] = []
    vus: set[str] = set()
    for morceau in parties_brutes(valeur):
        if not _a_une_lettre(morceau):
            continue
        nom = nom_langue(morceau)
        cle = nom.casefold()
        if nom and cle not in vus:
            noms.append(nom)
            vus.add(cle)
    return noms


def _seulement_vide_ou_points(valeur) -> bool:
    morceaux = parties_brutes(valeur)
    if not morceaux:
        return True
    return all(morceau in {"…", "..."} for morceau in morceaux)


def parties_langues(valeur) -> list[str]:
    """Noms de langues, sans doublon. Un nom anglais devient le nom français."""
    noms: list[str] = []
    vus: set[str] = set()
    for morceau in parties_brutes(valeur):
        nom = nom_langue(morceau)
        cle = nom.casefold()
        if nom and cle not in vus:
            noms.append(nom)
            vus.add(cle)
    return noms


def texte_langues(valeur) -> str:
    """Une langue, ou plusieurs reliées par « et »."""
    noms = parties_langues(valeur)
    if not noms:
        return ""
    if len(noms) == 1:
        return noms[0]
    return " et ".join(noms)


def langues_hors_liste(valeur) -> list[str]:
    hors: list[str] = []
    for morceau in parties_brutes(valeur):
        if _nom_catalogue(morceau):
            continue
        nom = " ".join(str(morceau).split())
        if nom and nom not in hors:
            hors.append(nom)
    return hors


def langue_de_section(valeur) -> str:
    """Une langue du catalogue, en français ou en anglais. Sinon une chaîne vide."""
    noms = parties_langues(valeur)
    if len(noms) != 1:
        return ""
    return _nom_catalogue(noms[0])


def langue_de_morceau(valeur) -> str:
    """Une langue connue, ou plusieurs langues connues jointes par « et ».

    Un nom anglais est rangé sous le nom français de la liste.
    Une partie inconnue (par exemple Klingon) fait rejeter toute la valeur.
    """
    morceaux = parties_brutes(valeur)
    if not morceaux:
        return ""
    connues: list[str] = []
    for morceau in morceaux:
        connue = _nom_catalogue(morceau)
        if not connue:
            return ""
        if connue not in connues:
            connues.append(connue)
    if len(connues) == 1:
        return connues[0]
    return " et ".join(connues)


def _langue_vide(valeur) -> bool:
    if valeur is None:
        return True
    if isinstance(valeur, list) and not parties_brutes(valeur):
        return True
    if isinstance(valeur, (dict, bool, int, float)):
        return False
    texte = _texte_langue(valeur)
    return (not texte) or texte in {"…", "..."}


def lire_langue_morceau(valeur) -> tuple[str, list[str], str]:
    """Langue gardée, noms hors liste, et raison si la proposition est écartée."""
    if _langue_vide(valeur):
        return "", [], ""
    if isinstance(valeur, dict) or isinstance(valeur, bool):
        return "", [], "Langue proposée non appliquée : la valeur n'est pas une langue."
    if isinstance(valeur, (int, float)):
        return "", [], "Langue proposée non appliquée : la valeur n'est pas une langue."
    if not isinstance(valeur, (str, list)):
        return "", [], "Langue proposée non appliquée : la valeur n'est pas une langue."
    texte = _texte_langue(valeur)
    if est_langue_principale(texte):
        return "", [], "Langue proposée non appliquée : « Langue principale » ne nomme pas la langue du morceau."
    connue = langue_de_morceau(valeur)
    if connue:
        return connue, [], ""
    noms = parties_langues_utilisables(valeur)
    hors: list[str] = []
    for nom in noms:
        if not _nom_catalogue(nom) and nom not in hors:
            hors.append(nom)
    if not noms:
        if _seulement_vide_ou_points(valeur):
            return "", [], ""
        return "", [], "Langue proposée non appliquée : la valeur n'est pas une langue."
    if len(noms) == 1:
        return noms[0], hors, ""
    return " et ".join(noms), hors, ""


def lire_langue_section(valeur) -> tuple[str, str]:
    """Mode de fusion et langue à enregistrer. « Langue principale » devient une langue vide."""
    if isinstance(valeur, dict) or isinstance(valeur, bool):
        return "inutilisable", ""
    if valeur is None:
        return "garder", ""
    if isinstance(valeur, (int, float)):
        return "inutilisable", ""
    if isinstance(valeur, list) and not parties_brutes(valeur):
        return "garder", ""
    if not isinstance(valeur, (str, list)):
        return "inutilisable", ""
    texte = _texte_langue(valeur)
    if not texte or texte in {"…", "..."}:
        return "garder", ""
    if est_langue_principale(texte):
        return "principale", ""
    noms = parties_langues_utilisables(valeur)
    if not noms:
        if _seulement_vide_ou_points(valeur):
            return "garder", ""
        return "inutilisable", ""
    if len(noms) == 1:
        return "poser", noms[0]
    return "poser", " et ".join(noms)


def lire_langue_voix(valeur) -> tuple[str, str, list[str]]:
    """Mode, langue gardée, et autres langues non appliquées. Une voix n'a qu'une langue."""
    if isinstance(valeur, dict) or isinstance(valeur, bool):
        return "inutilisable", "", []
    if valeur is None:
        return "garder", "", []
    if isinstance(valeur, (int, float)):
        return "inutilisable", "", []
    if isinstance(valeur, list) and not parties_brutes(valeur):
        return "garder", "", []
    if not isinstance(valeur, (str, list)):
        return "inutilisable", "", []
    texte = _texte_langue(valeur)
    if not texte or texte in {"…", "..."}:
        return "garder", "", []
    if est_langue_de_la_section(texte) or est_langue_principale(texte):
        return "section", "", []
    noms = parties_langues_utilisables(valeur)
    if not noms:
        if _seulement_vide_ou_points(valeur):
            return "garder", "", []
        return "inutilisable", "", []
    return "poser", noms[0], noms[1:]


def mode_langue_section(item) -> str:
    """Ce que la proposition fait de la langue d'une section."""
    if isinstance(item, dict) and item.get("langue_mode") in _MODES_LANGUE_SECTION:
        return str(item.get("langue_mode"))
    if isinstance(item, dict):
        if "langue" not in item:
            return "garder"
        return lire_langue_section(item.get("langue"))[0]
    texte = str(getattr(item, "langue", "") or "").strip()
    if not texte:
        return "garder"
    return lire_langue_section(texte)[0]


def langue_section_enregistree(valeur) -> str:
    """Langue écrite sur une section. Jamais le texte « Langue principale »."""
    mode, nom = lire_langue_section(valeur)
    if mode == "poser":
        return nom
    return ""


def mention_hors_liste(noms) -> str:
    vus: list[str] = []
    for nom in noms or []:
        texte = " ".join(str(nom).split())
        if texte and texte not in vus:
            vus.append(texte)
    if not vus:
        return ""
    return " (hors liste : " + ", ".join(vus) + ")"


def langue_principale(projet) -> str:
    texte = str(getattr(projet, "langue", "") or "").strip()
    return texte or "Français"


def langue_effective(section, principale: str) -> str:
    """Vide : la langue principale. Sinon la ou les langues écrites sur la section."""
    brut = str(getattr(section, "langue", "") or "").strip()
    if not brut:
        return principale
    return texte_langues(brut) or brut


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
    noms = parties_langues(principale)
    if noms:
        return noms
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
        explicites.extend(parties_langues(brut) or [brut])
    for voix in getattr(projet, "voix", None) or []:
        brut = str(getattr(voix, "langue", "") or "").strip()
        if brut:
            explicites.extend(parties_langues(brut) or [brut])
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
        resultat.append((section.nom, texte_langues(brut) or brut))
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
    suite = ""
    if any(len(parties_langues(lg)) > 1 for _nom, lg in details):
        suite = (
            " Si une section a plusieurs langues et que les voix n'en ont pas, "
            "répartis ces langues dans la section."
        )
    if garde:
        return (
            f"Langue principale : {langue}. "
            f"Garde la langue de chaque section : {morceaux}."
            + suite
        )
    return (
        f"Langue principale : {langue}. "
        f"Langue des sections qui en ont une : {morceaux}. "
        "Une section sans langue indiquée reste dans la langue principale."
        + suite
    )


def _phrase_voix(projet) -> str:
    morceaux = []
    for voix in getattr(projet, "voix", None) or []:
        langue = texte_langues(getattr(voix, "langue", "") or "")
        if not langue:
            continue
        nom = (
            str(getattr(voix, "nom", "") or "").strip()
            or str(getattr(voix, "balise", "") or "").strip()
            or str(getattr(voix, "cle", "") or "").strip()
            or "voix"
        )
        morceaux.append(f"{nom} chante en {langue}")
    if not morceaux:
        return ""
    return (
        "Langue des voix qui en ont une : "
        + " ; ".join(morceaux)
        + ". Une voix sans langue suit la langue de la section. "
        "Si deux voix chantent ensemble la même ligne, choisis la langue qui sert le mieux le passage, "
        "sauf si la demande dit autre chose."
    )


def _joindre_consigne(base: str, extra: str) -> str:
    texte = (base or "").strip()
    ajout = (extra or "").strip()
    if not ajout:
        return texte
    if texte and not texte.endswith("."):
        texte += "."
    return f"{texte} {ajout}".strip()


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
    voix = _phrase_voix(projet)
    if demande_prioritaire(texte_prioritaire, langue) or demande_prioritaire(theme, langue):
        texte = _phrase_repartition(langue)
        details = _langues_explicites(projet)
        if details:
            texte = _joindre_consigne(
                texte,
                "Les langues déjà choisies sur une section restent : "
                + ", ".join(f"[{nom}] en {lg}" for nom, lg in details)
                + ".",
            )
        if voix:
            texte = _joindre_consigne(
                texte,
                voix + " Ces choix déjà faits passent avant la demande du thème.",
            )
        elif details:
            texte = _joindre_consigne(
                texte,
                "Ces choix déjà faits passent avant la demande du thème.",
            )
        return texte
    if sections is not None:
        cibles = _langues_cibles(projet, sections)
        distinctes: list[str] = []
        for _nom, lg in cibles:
            if lg not in distinctes:
                distinctes.append(lg)
        if len(distinctes) <= 1 and not voix:
            return f"{_PREFIXE_UNIQUE}{distinctes[0] if distinctes else langue}."
        if len(distinctes) <= 1:
            base = f"Langue principale : {distinctes[0] if distinctes else langue}."
        else:
            base = _phrase_sections(langue, cibles, garde=True)
        return _joindre_consigne(base, voix)
    details = _langues_explicites(projet)
    if details:
        return _joindre_consigne(_phrase_sections(langue, details, garde=False), voix)
    if voix:
        return _joindre_consigne(f"Langue principale : {langue}.", voix)
    return _phrase_melange(langue)


def description_langue_utilisateur(projet, texte_prioritaire: str = "") -> str:
    """Ligne « Langue des paroles ». Une seule langue reste le nom, sans phrase autour."""
    phrase = consigne_paroles(projet, texte_prioritaire)
    if phrase.startswith(_PREFIXE_UNIQUE) and phrase.endswith(".") and phrase.count(".") == 1:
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
            if est_francais(principale) and len(parties_langues(principale) or [principale]) <= 1:
                indices.add(index)
            continue
        brut = str(getattr(section, "langue", "") or "").strip()
        if not brut and theme_etranger:
            continue
        if _section_toute_francaise(projet, section, principale):
            indices.add(index)
    return indices


def _langues_voix_section(projet, section, principale: str) -> list[str]:
    noms: list[str] = []
    index = {
        str(getattr(voix, "cle", "") or ""): voix
        for voix in (getattr(projet, "voix", None) or [])
        if str(getattr(voix, "cle", "") or "")
    }
    citees = list(getattr(section, "voix_citees", None) or [])
    personnes = [index[cle] for cle in citees if cle in index]
    if not personnes:
        personnes = list(getattr(projet, "voix", None) or [])
    for voix in personnes:
        brut = str(getattr(voix, "langue", "") or "").strip()
        if brut:
            for nom in parties_langues(brut) or [brut]:
                if nom not in noms:
                    noms.append(nom)
    if not noms:
        noms.extend(parties_langues(langue_effective(section, principale)))
    return noms


def _langues_section_et_voix(projet, section, principale: str) -> list[str]:
    langues = parties_langues(langue_effective(section, principale))
    langues.extend(
        nom
        for nom in _langues_voix_section(projet, section, principale)
        if nom not in langues
    )
    return langues


def _section_toute_francaise(projet, section, principale: str) -> bool:
    langues = _langues_section_et_voix(projet, section, principale)
    return bool(langues) and all(est_francais(nom) for nom in langues)


def _section_melangee(projet, section, principale: str) -> bool:
    langues = _langues_section_et_voix(projet, section, principale)
    return any(est_francais(nom) for nom in langues) and any(
        not est_francais(nom) for nom in langues
    )


def a_traduction_mixte(projet) -> bool:
    """Vrai si une section chantée mêle le français et une autre langue."""
    if projet is None:
        return False
    principale = langue_principale(projet)
    return any(
        _section_melangee(projet, section, principale)
        for section in _sections_chantees(projet)
    )


def _est_ligne_balises(ligne: str) -> bool:
    texte = (ligne or "").strip()
    return bool(texte) and texte.startswith("[") and texte.endswith("]")


def _contenu_crochets(ligne: str) -> str:
    texte = (ligne or "").strip()
    if texte.startswith("[") and texte.endswith("]"):
        return texte[1:-1].strip()
    return texte


def _voix_de_balise(projet, texte: str) -> list:
    from .voix import balise_voix, mot_balise_voix, tag_anglais

    bas = (texte or "").casefold().strip()
    if not bas:
        return []
    parties = {
        partie.strip()
        for partie in re.split(r"\s*(?:,|&|\band\b)\s*", bas)
        if partie.strip()
    }
    trouvees = []
    for voix in getattr(projet, "voix", None) or []:
        candidats = {
            str(balise_voix(voix) or "").casefold(),
            str(mot_balise_voix(voix) or "").casefold(),
            str(getattr(voix, "nom", "") or "").casefold(),
            str(getattr(voix, "balise", "") or "").casefold(),
            str(getattr(voix, "cle", "") or "").casefold(),
            str(tag_anglais(getattr(voix, "qui", "") or "") or "").casefold(),
        } - {""}
        if any(
            candidat == bas
            or candidat in parties
            or bas.startswith(candidat + ",")
            or bas.startswith(candidat + " ")
            for candidat in candidats
        ):
            trouvees.append(voix)
    return trouvees


def _ensemble_balise(texte: str) -> bool:
    bas = (texte or "").casefold()
    return any(mot in bas for mot in ("duet", "trio", "ensemble", "choir", " & ", " and "))


def _langues_resolues_voix(voix, section, principale: str) -> list[str]:
    brut = str(getattr(voix, "langue", "") or "").strip()
    if brut:
        return parties_langues(brut) or [brut]
    return parties_langues(langue_effective(section, principale)) or [
        langue_effective(section, principale)
    ]


def classer_ligne_traduction(projet, section, voix_courantes, principale: str) -> str:
    """« garder » si la voix est française, « traduire » sinon, « indecis » si on ne peut pas trancher."""
    if not voix_courantes:
        langues = parties_langues(langue_effective(section, principale))
        if len(langues) == 1 and est_francais(langues[0]):
            return "garder"
        if len(langues) == 1:
            return "traduire"
        return "indecis"
    langues: list[str] = []
    for voix in voix_courantes:
        for nom in _langues_resolues_voix(voix, section, principale):
            if nom and nom not in langues:
                langues.append(nom)
    if len(voix_courantes) > 1:
        if langues and all(est_francais(nom) for nom in langues) and len(langues) == 1:
            return "garder"
        if langues and all(not est_francais(nom) for nom in langues) and len(set(langues)) == 1:
            return "traduire"
        return "indecis"
    if len(langues) != 1:
        return "indecis"
    return "garder" if est_francais(langues[0]) else "traduire"


def preparer_traduction_mixte(projet, paroles: str) -> tuple[str, list[dict], str]:
    """Source sans les lignes d'une voix française, plan de recolle, et avertissement."""
    blocs = decouper_sections(
        paroles,
        sections_connues=[
            getattr(section, "nom", "")
            for section in (getattr(projet, "structure", None) or [])
        ],
    )
    principale = langue_principale(projet)
    files: dict[str, list] = {}
    for section in getattr(projet, "structure", None) or []:
        files.setdefault(cle_section(section.nom), []).append(section)
    source: list[str] = []
    plan: list[dict] = []
    sections_indecises: list[str] = []
    for bloc in blocs:
        file = files.get(cle_section(bloc.nom)) or []
        section = file.pop(0) if file else None
        if section is None or getattr(section, "paroles", "") in ("vocalises", "instrumental"):
            source.append(bloc.texte)
            plan.append({"mode": "bloc", "texte": bloc.texte})
            continue
        if _section_toute_francaise(projet, section, principale):
            plan.append({"mode": "francais", "texte": bloc.texte})
            continue
        if not _section_melangee(projet, section, principale):
            source.append(bloc.texte)
            plan.append({"mode": "bloc", "texte": bloc.texte})
            continue
        voix_courantes: list = []
        lignes_source: list[str] = []
        decisions: list[tuple[str, str]] = []
        indecis = False
        entete = len(bloc.prefixe)
        for index, ligne in enumerate(bloc.prefixe + bloc.lignes):
            if index <= entete:
                lignes_source.append(ligne)
                decisions.append(("fixe", ligne))
                continue
            if _est_ligne_balises(ligne) and not ligne.strip().casefold().startswith(
                f"[{bloc.nom.casefold()}"
            ):
                contenu = _contenu_crochets(ligne)
                voix_courantes = _voix_de_balise(projet, contenu)
                if _ensemble_balise(contenu) and len(voix_courantes) < 2:
                    voix_courantes = voix_courantes or [None]
                    if len(voix_courantes) < 2:
                        indecis = True
                lignes_source.append(ligne)
                decisions.append(("fixe", ligne))
                continue
            if not ligne.strip():
                lignes_source.append(ligne)
                decisions.append(("fixe", ligne))
                continue
            classe = classer_ligne_traduction(projet, section, voix_courantes, principale)
            if not voix_courantes:
                classe = "indecis"
            if classe == "garder":
                decisions.append(("garder", ligne))
                continue
            if classe == "indecis":
                indecis = True
            lignes_source.append(ligne)
            decisions.append(("traduire", ligne))
        if indecis and bloc.nom and bloc.nom not in sections_indecises:
            sections_indecises.append(bloc.nom)
        source.append("\n".join(lignes_source))
        plan.append({"mode": "mixte", "decisions": decisions, "nom": bloc.nom})
    avertissement = ""
    if sections_indecises:
        noms = ", ".join(sections_indecises)
        avertissement = (
            f"Dans {noms}, certaines lignes n'ont pas pu être classées d'après la voix. "
            "Elles ont été envoyées à la traduction. "
            "Relis la traduction, surtout les passages en français."
        )
    return "\n".join(source), plan, avertissement


def recoller_traduction_mixte(plan: list[dict], traduction: str) -> str:
    """Remet les lignes françaises d'origine. Le reste vient de la traduction."""
    traduits = list(decouper_sections(traduction))
    sorties: list[str] = []
    for item in plan or []:
        mode = item.get("mode")
        if mode == "francais":
            sorties.append(item.get("texte") or "")
            continue
        if mode == "bloc":
            if traduits:
                sorties.append(traduits.pop(0).texte)
            else:
                sorties.append(item.get("texte") or "")
            continue
        nouveau = traduits.pop(0) if traduits else None
        lignes_trad = []
        if nouveau is not None:
            lignes_trad = [
                ligne
                for ligne in (nouveau.prefixe + nouveau.lignes)
                if ligne.strip() and not _est_ligne_balises(ligne)
            ]
        reconstruit: list[str] = []
        for action, ligne in item.get("decisions") or []:
            if action in {"fixe", "garder"}:
                reconstruit.append(ligne)
                continue
            if lignes_trad:
                reconstruit.append(lignes_trad.pop(0))
            else:
                reconstruit.append(ligne)
        sorties.append("\n".join(reconstruit))
    return "\n".join(sorties)
