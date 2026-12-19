"""Application du préremplissage IA : uniquement les champs encore vides."""

from __future__ import annotations

import re

from .catalogues import (
    aplatir,
    auto,
    instruments,
    musique,
    structure_catalogue,
    styles,
    timbres,
    remplacer_libelle,
    tonalite_autre,
    voix_types,
)
from .langues import langue_section_enregistree
from .modeles import Projet, Section
from .sortie import _effacer_terme, _phrase_plise, retirer_segments_exclus
from .texte import blocs_cites

_MAX_STYLES = 8
_MAX_INSTRUMENTS = 8
_MAX_VOIX = 4
_MAX_SECTIONS = 24
_MAX_LIGNES = 80
_TEMPO_MIN = 40
_TEMPO_MAX = 300
_LONGUEUR_NOM_SECTION = 40
_MAX_MOTS_THEME = 120
_MAX_CARACTERES_THEME = 600
_ALIAS_VOCAL = {
    "scream": "crié / scream",
    "screamed": "crié / scream",
    "crié": "crié / scream",
    "crie": "crié / scream",
    "whisper": "chuchoté",
    "whispered": "chuchoté",
    "chuchote": "chuchoté",
    "spoken": "parlé",
    "parle": "parlé",
    "sung": "chanté",
    "chante": "chanté",
    "singing": "chanté",
    "rap": "rappé",
    "rapping": "rappé",
    "rapped": "rappé",
    "growl": "growl",
    "growled": "growl",
    "growling": "growl",
}
_ALIAS_INTENSITE = {
    "soft": "douce",
    "moderate": "modérée",
    "moderee": "modérée",
    "building": "montante",
    "rise": "montante",
}
_ALIAS_PAROLES = {
    "sans mots": "vocalises",
    "vocalise": "vocalises",
    "vocables": "vocalises",
    "wordless": "vocalises",
    "wordless vocals": "vocalises",
    "non-lexical": "vocalises",
    "non lexical": "vocalises",
    "humming": "vocalises",
    "fredonnement": "vocalises",
    "avec paroles": "paroles",
}
# Ces deux formulations voulaient dire « instrumental » dans l'appli d'origine.
# Elles deviennent « vocalises » s'il y a une voix : sur la section, sur une
# section chantée du morceau, ou pour tout le morceau (voix_sans_paroles).
_ALIAS_SANS_CHANT = frozenset({"sans paroles", "no lyrics"})
_SECTIONS_CHANTEES = frozenset({
    "verse",
    "chorus",
    "final chorus",
    "pre-chorus",
    "post-chorus",
    "bridge",
    "hook",
})
_MARQUES_SONS = (
    "vocalise",
    "vocable",
    "wordless",
    "non-lexical",
    "non lexical",
    "fredonn",
    "humming",
    "hummed",
    "onomatop",
    "voyelle",
    "chante des sons",
    "sings sounds",
    "singing sounds",
)
_SANS_MOTS = (
    "sans parole",
    "sans les parole",
    "no lyrics",
    "without lyrics",
    "sans mot",
    "without words",
    "no words",
)


def _normaliser_intention(texte: str) -> str:
    return " ".join(str(texte or "").casefold().split())


def demande_voix_sans_paroles(texte: str) -> bool:
    """Vrai si le texte demande une voix qui chante des sons, pas des mots.

    « sans paroles » seul, ou « no vocals », reste un instrumental.
    Le mot « vocals » n'est pas nécessaire.
    """
    t = _normaliser_intention(texte)
    if not t:
        return False
    sans_voix = bool(re.search(r"\bno vocals\b|\bsans voix\b|\bsans chant\b", t))
    marque = any(morceau in t for morceau in _MARQUES_SONS)
    if sans_voix and not marque:
        return False
    if marque:
        return True
    a_voix = bool(
        re.search(
            r"\bvoix\b|\bvoice\b|\bvocals?\b|\bchante\b|\bchant\b|"
            r"\bsings?\b|\bsung\b|\bsinging\b|\bhomme\b|\bfemme\b|"
            r"\bmale\b|\bfemale\b",
            t,
        )
    )
    return a_voix and any(morceau in t for morceau in _SANS_MOTS)


def morceau_entier_sans_mots(texte: str) -> bool:
    """Le morceau entier est sans mots, pas seulement une section."""
    if not demande_voix_sans_paroles(texte):
        return False
    t = _normaliser_intention(texte)
    return not bool(
        re.search(
            r"\bavec des paroles\b|\bparoles chant|\bdes mots\b|"
            r"\bwith lyrics\b|\blyrics in\b",
            t,
        )
    )


def _voix_citee(texte: str) -> list[str]:
    t = _normaliser_intention(texte)
    if re.search(r"\bhomme\b|\bmale\b", t):
        return ["Homme"]
    if re.search(r"\bfemme\b|\bfemale\b", t):
        return ["Femme"]
    if re.search(r"\benfant\b|\bchild\b", t):
        return ["Enfant"]
    if re.search(r"\badolescent\b|\bteen\b", t):
        return ["Adolescent"]
    return []


def ajuster_intention_voix(data, texte: str):
    """Remplace un instrumental proposé à la place d'une voix sans paroles."""
    if not isinstance(data, dict) or not demande_voix_sans_paroles(texte):
        return data
    propre = dict(data)
    if _booleen_texte(propre.get("instrumental")) is True:
        propre["instrumental"] = False
    if not morceau_entier_sans_mots(texte):
        return propre
    propre["voix_sans_paroles"] = True
    propre["instrumental"] = False
    voix = _voix_citee(texte)
    if voix and not _liste(propre.get("voix_types")):
        propre["voix_types"] = voix
    structure = propre.get("structure")
    if isinstance(structure, list):
        sections = []
        for item in structure:
            if isinstance(item, dict):
                section = dict(item)
                section["paroles"] = "vocalises"
                if voix and not _liste(section.get("voix")):
                    section["voix"] = list(voix)
                sections.append(section)
            else:
                sections.append(item)
        propre["structure"] = sections
    return propre


def _booleen_texte(valeur) -> bool | None:
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)):
        return bool(valeur)
    texte = str(valeur or "").strip().casefold()
    if texte in ("1", "true", "vrai", "oui", "yes"):
        return True
    if texte in ("0", "false", "faux", "non", "no", ""):
        return False
    return None


def _est_placeholder(valeur) -> bool:
    """Vrai si la valeur n'est que le « … » ou le « ... » de l'exemple de forme."""
    if isinstance(valeur, (list, dict)):
        return False
    texte = " ".join(str("" if valeur is None else valeur).split())
    return texte in {"…", "..."}


def _liste_utile(valeur) -> list[str]:
    return [item for item in _liste(valeur) if not _est_placeholder(item)]


def _liste(valeur) -> list[str]:
    if isinstance(valeur, str):
        morceaux = valeur.split(",")
    elif isinstance(valeur, list):
        morceaux = []
        for item in valeur:
            if isinstance(item, str):
                morceaux.extend(item.split(","))
            elif item is not None and str(item).strip():
                morceaux.append(str(item))
    else:
        return []
    return [morceau.strip() for morceau in morceaux if morceau.strip()]


def _uniques(valeurs: list[str], plafond: int) -> list[str]:
    vus: list[str] = []
    for valeur in valeurs:
        if valeur not in vus:
            vus.append(valeur)
        if len(vus) >= plafond:
            break
    return vus


def _vide(valeurs) -> bool:
    return not _liste(valeurs)


def _valeur_catalogue(valeur, autorisees: list[str]) -> str:
    texte = str(valeur or "").strip()
    par_casse = {item.casefold(): item for item in autorisees}
    return par_casse.get(texte.casefold(), "")


def _reglage_ouvert(valeur, autorisees: list[str]) -> str:
    """La valeur du catalogue si elle y est, sinon le texte tel qu'il a été écrit."""
    texte = " ".join(str(valeur or "").split())
    if not texte:
        return ""
    return _valeur_catalogue(texte, autorisees) or texte


def _section_connue(nom: str, options: list[str]) -> bool:
    """Une section du catalogue, ou la forme numérotée d'une section connue."""
    if _valeur_catalogue(nom, options):
        return True
    base = re.sub(r"\s+\d+$", "", nom).strip()
    return bool(base) and base.casefold() != nom.casefold() and bool(
        _valeur_catalogue(base, options)
    )


def _hors_valeurs(valeurs, autorisees) -> list[str]:
    hors: list[str] = []
    for valeur in valeurs or []:
        texte = " ".join(str(valeur).split())
        if not texte or _valeur_catalogue(texte, list(autorisees)):
            continue
        if texte not in hors:
            hors.append(texte)
    return hors


def _hors_structure(sections) -> list[str]:
    if not isinstance(sections, list):
        return []
    options = structure_catalogue()["options"]
    hors: list[str] = []
    for item in sections:
        if not isinstance(item, dict):
            continue
        nom = " ".join(str(item.get("nom") or "").split())
        if nom and not _section_connue(nom, options) and nom not in hors:
            hors.append(nom)
    return hors


def signaux_hors_catalogue(propre: dict) -> dict[str, list[str]]:
    """Valeurs gardées qui ne figurent pas dans le catalogue."""
    if not isinstance(propre, dict):
        return {}
    signaux: dict[str, list[str]] = {}
    styles_hors = _hors_valeurs(propre.get("styles"), aplatir(styles()))
    if styles_hors:
        signaux["styles"] = styles_hors
    instruments_hors = _hors_valeurs(propre.get("instruments"), aplatir(instruments()))
    if instruments_hors:
        signaux["instruments"] = instruments_hors
    types_hors = _hors_valeurs(propre.get("voix_types"), aplatir(voix_types()))
    if types_hors:
        signaux["voix_types"] = types_hors
    timbres_hors = _hors_valeurs(propre.get("voix_timbres"), aplatir(timbres()))
    if timbres_hors:
        signaux["voix_timbres"] = timbres_hors
    mode = " ".join(str(propre.get("mode_musical") or "").split())
    if mode and not _valeur_catalogue(mode, musique()["modes"]):
        signaux["mode_musical"] = [mode]
    signature = " ".join(str(propre.get("signature_rythmique") or "").split())
    if signature and not _valeur_catalogue(signature, musique()["signatures"]):
        signaux["signature_rythmique"] = [signature]
    structure = _hors_structure(propre.get("structure"))
    if structure:
        signaux["structure"] = structure
    return signaux


def poser_signaux_hors_catalogue(propre: dict) -> dict:
    if not isinstance(propre, dict):
        return propre
    signaux = signaux_hors_catalogue(propre)
    if signaux:
        propre["hors_catalogue"] = signaux
    else:
        propre.pop("hors_catalogue", None)
    return propre


_APERCU_HORS = 3


def formater_mention_hors(noms) -> str:
    """Quelques valeurs au plus, chacune une fois, puis « et N autres »."""
    vus: list[str] = []
    for nom in noms or []:
        texte = " ".join(str(nom).split())
        if texte and texte not in vus:
            vus.append(texte)
    if not vus:
        return ""
    if len(vus) <= _APERCU_HORS:
        corps = ", ".join(vus)
    else:
        reste = len(vus) - _APERCU_HORS
        mot = "autre" if reste == 1 else "autres"
        corps = ", ".join(vus[:_APERCU_HORS]) + f" et {reste} {mot}"
    return " (hors catalogue : " + corps + ")"


def mention_hors_catalogue_appliquee(avant: Projet, propre: dict) -> str:
    """Ce que le préremplissage a vraiment écrit, et qui n'est pas au catalogue.

    La voix libre n'y figure pas : elle n'est pas un choix de liste.
    """
    if not isinstance(propre, dict) or avant is None:
        return ""
    reduit: dict = {}
    if _vide(getattr(avant, "styles", None)) and propre.get("styles"):
        reduit["styles"] = propre["styles"]
    if _vide(getattr(avant, "instruments", None)) and propre.get("instruments"):
        reduit["instruments"] = propre["instruments"]
    if _vide(getattr(avant, "voix_types", None)) and propre.get("voix_types"):
        reduit["voix_types"] = propre["voix_types"]
    if _vide(getattr(avant, "voix_timbres", None)) and propre.get("voix_timbres"):
        reduit["voix_timbres"] = propre["voix_timbres"]
    if getattr(avant, "mode_musical", "") == auto() and propre.get("mode_musical"):
        reduit["mode_musical"] = propre["mode_musical"]
    if getattr(avant, "signature_rythmique", "") == auto() and propre.get("signature_rythmique"):
        reduit["signature_rythmique"] = propre["signature_rythmique"]
    if not getattr(avant, "structure", None) and propre.get("structure"):
        reduit["structure"] = propre["structure"]
    noms: list[str] = []
    for cle in (
        "styles",
        "instruments",
        "voix_types",
        "voix_timbres",
        "mode_musical",
        "signature_rythmique",
        "structure",
    ):
        for valeur in signaux_hors_catalogue(reduit).get(cle) or []:
            if valeur not in noms:
                noms.append(valeur)
    return formater_mention_hors(noms)


def _base_section(nom: str) -> str:
    return re.sub(r"\s+\d+$", "", (nom or "").strip().casefold())


def _section_chantee(nom: str) -> bool:
    """Verse, Chorus, Pre-chorus, Bridge, Hook et leurs variantes numérotées."""
    return _base_section(nom) in _SECTIONS_CHANTEES


def _recopier_voix(section: Section, voix_morceau: list[str]) -> None:
    if voix_morceau and not section.voix:
        section.voix = list(voix_morceau)


def _paroles_section(
    section: Section,
    voix_morceau: list[str],
    voix_sans_paroles: bool,
) -> str:
    """« sans paroles » et « no lyrics » suivent les voix utiles à la section.

    Une Intro, un Drop, un Solo, un Build-up, un Breakdown ou un
    Instrumental Break sans voix à lui reste instrumental, sauf si tout
    le morceau est en voix sans paroles.
    """
    cle = str(section.paroles or "").strip().casefold()
    if cle not in _ALIAS_SANS_CHANT:
        return _choix(section.paroles, structure_catalogue()["section_paroles"], _ALIAS_PAROLES)
    a_une_voix = bool(section.voix) or bool((section.voix_libre or "").strip())
    chantee = _section_chantee(section.nom)
    if voix_sans_paroles or a_une_voix or (voix_morceau and chantee):
        if voix_sans_paroles or chantee:
            _recopier_voix(section, voix_morceau)
        return "vocalises"
    return "instrumental"


def _choix(valeur: str, autorises: list[str], alias: dict[str, str] | None = None) -> str:
    propre = _valeur_catalogue(valeur, autorises)
    if propre:
        return propre
    if alias:
        cible = alias.get(str(valeur or "").strip().casefold())
        if cible:
            return _valeur_catalogue(cible, autorises) or "auto"
    return "auto"


def _entier_texte(valeur) -> int | None:
    if isinstance(valeur, bool) or valeur is None:
        return None
    if isinstance(valeur, (int, float)):
        return int(valeur)
    correspondance = re.match(r"^\s*(\d+)", str(valeur))
    if not correspondance:
        return None
    return int(correspondance.group(1))


def _mots(texte: str, max_mots: int, max_caracteres: int) -> str:
    resultat = ""
    for mot in (texte or "").split()[:max_mots]:
        candidat = mot if not resultat else f"{resultat} {mot}"
        if len(candidat) > max_caracteres:
            break
        resultat = candidat
    return resultat


def _sans_ponctuation_finale(texte: str) -> str:
    """Une indication se termine sur un mot, pas sur une virgule restante."""
    return (texte or "").rstrip(" ,;:")


def _tronquer_phrase(texte: str, max_mots: int, max_caracteres: int) -> str:
    """Garde l'indication si elle tient. Sinon, coupe à la fin d'une phrase ou d'un segment."""
    propre = " ".join((texte or "").split())
    if not propre:
        return ""
    if len(propre.split()) <= max_mots and len(propre) <= max_caracteres:
        return _sans_ponctuation_finale(propre)
    fenetre = _mots(propre, max_mots, max_caracteres)
    if not fenetre:
        return ""
    fin = -1
    for caractere in ".!?…":
        fin = max(fin, fenetre.rfind(caractere))
    if fin >= 0:
        return _sans_ponctuation_finale(fenetre[: fin + 1].rstrip())
    coupe = -1
    for caractere in ",;:":
        coupe = max(coupe, fenetre.rfind(caractere))
    if coupe > 0:
        resultat = fenetre[:coupe].rstrip()
        if resultat:
            return _sans_ponctuation_finale(resultat)
    return _sans_ponctuation_finale(fenetre)


def _interpretation(texte) -> str:
    """Comme l'ambiance : fin de phrase ou de segment, sans crochets."""
    propre = str(texte or "").replace("[", " ").replace("]", " ")
    return _tronquer_phrase(" ".join(propre.split()), 10, 80)


def _citations_equilibrees(texte: str) -> bool:
    return texte.count('"') % 2 == 0 and texte.count("«") == texte.count("»")


def _phrases_completes(texte: str) -> list[str]:
    """Phrases terminées hors d'une citation. Le point intérieur d'une citation reste dedans."""
    phrases: list[str] = []
    debut = 0
    fermeture = ""
    point_dans_citation = False
    for index, caractere in enumerate(texte):
        if fermeture:
            if caractere in ".!?…":
                point_dans_citation = True
            if caractere == fermeture:
                fermeture = ""
                if point_dans_citation:
                    phrases.append(texte[debut : index + 1])
                    debut = index + 1
                    point_dans_citation = False
            continue
        if caractere == "«":
            fermeture = "»"
            point_dans_citation = False
        elif caractere == '"':
            fermeture = '"'
            point_dans_citation = False
        elif caractere in ".!?…":
            phrases.append(texte[debut : index + 1])
            debut = index + 1
    return phrases


def _couper_citation_ouverte(texte: str) -> str:
    """Retire une citation commencée et non fermée, en gardant le mot d'avant."""
    fermeture = ""
    debut = -1
    for index, caractere in enumerate(texte):
        if fermeture:
            if caractere == fermeture:
                fermeture = ""
                debut = -1
            continue
        if caractere == "«":
            fermeture = "»"
            debut = index
        elif caractere == '"':
            fermeture = '"'
            debut = index
    if fermeture and debut >= 0:
        return texte[:debut].rstrip()
    return texte.rstrip()


def _nettoyer_lignes(texte: str) -> str:
    """Réduit les espaces de chaque ligne. Les retours à la ligne restent."""
    lignes = [" ".join(ligne.split()) for ligne in (texte or "").splitlines()]
    return "\n".join(lignes).strip()


def _fenetre_lignes(texte: str, max_mots: int, max_caracteres: int) -> str:
    """Coupe à la fin d'un mot, sans coller les lignes ensemble."""
    lignes: list[str] = []
    compte = 0
    for brute in (texte or "").splitlines():
        garde: list[str] = []
        for mot in brute.split():
            essai_ligne = " ".join([*garde, mot])
            essai = "\n".join([*lignes, essai_ligne])
            if compte + 1 > max_mots or len(essai) > max_caracteres:
                if garde:
                    lignes.append(" ".join(garde))
                return "\n".join(lignes).strip()
            garde.append(mot)
            compte += 1
        lignes.append(" ".join(garde))
    return "\n".join(lignes).strip()


def _tronquer_theme(
    texte: str,
    max_mots: int = _MAX_MOTS_THEME,
    max_caracteres: int = _MAX_CARACTERES_THEME,
) -> str:
    """Coupe à la fin d'une phrase. Sans phrase complète, coupe à la fin d'un mot.

    Une citation est gardée entière, ou la phrase qui la contient est retirée.
    Si aucune phrase ne tient, la coupe s'arrête avant une citation restée ouverte.
    Les retours à la ligne restent. Seuls les espaces en trop de chaque ligne sont réduits.
    """
    propre = _nettoyer_lignes(texte)
    if not propre:
        return ""
    if len(propre.split()) <= max_mots and len(propre) <= max_caracteres:
        return _sans_ponctuation_finale(propre)
    garde = ""
    for phrase in _phrases_completes(propre):
        morceau = phrase.strip()
        if not morceau or morceau[-1] not in ".!?…»\"" or not _citations_equilibrees(morceau):
            break
        if garde:
            separateur = phrase[: len(phrase) - len(phrase.lstrip())] or " "
            candidat = f"{garde}{separateur}{morceau}"
        else:
            candidat = morceau
        if len(candidat.split()) > max_mots or len(candidat) > max_caracteres:
            break
        garde = candidat
    if garde:
        return _sans_ponctuation_finale(garde)
    fenetre = _couper_citation_ouverte(_fenetre_lignes(propre, max_mots, max_caracteres))
    return _sans_ponctuation_finale(fenetre)


def reprendre_passages_cites(propose: str, source: str) -> str:
    """Réinjecte une citation absente, telle qu'elle a été écrite."""
    texte = propose or ""
    for bloc in blocs_cites(source):
        if bloc not in texte:
            texte = f"{texte.rstrip()}\n{bloc}".strip() if texte.strip() else bloc
    return texte


_NOM_ANGLAIS_COURT = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:[ /-][A-Za-z0-9]+)*$")


def _nom_anglais_court(texte: str) -> bool:
    if not texte or len(texte) > _LONGUEUR_NOM_SECTION:
        return False
    return _NOM_ANGLAIS_COURT.fullmatch(texte) is not None


def _nom_section(brut: str) -> str:
    texte = " ".join((brut or "").split())
    if not texte:
        return ""
    options = structure_catalogue()["options"]
    par_casse = {option.casefold(): option for option in options}
    direct = par_casse.get(texte.casefold())
    if direct:
        return direct
    numero = re.fullmatch(r"(.+?)\s+(\d+)", texte)
    if numero:
        base = par_casse.get(numero.group(1).casefold())
        if base:
            return f"{base} {numero.group(2)}"
    if re.fullmatch(r"refrain\s+final", texte, flags=re.IGNORECASE):
        return par_casse.get("final chorus", "") or "Final Chorus"
    correspondance = re.fullmatch(
        r"(couplet|refrain|pont|pre-refrain|pré-refrain|post-refrain)\s*(\d+)?",
        texte,
        flags=re.IGNORECASE,
    )
    if correspondance:
        base = correspondance.group(1).casefold()
        numero = correspondance.group(2)
        if base == "couplet":
            cible = f"Verse {numero}" if numero else "Verse"
        elif base == "pont":
            cible = f"Bridge {numero}" if numero else "Bridge"
        elif base in {"pre-refrain", "pré-refrain"}:
            cible = f"Pre-chorus {numero}" if numero else "Pre-chorus"
        elif base == "post-refrain":
            cible = f"Post-chorus {numero}" if numero else "Post-chorus"
        else:
            cible = f"Chorus {numero}" if numero else "Chorus"
        return par_casse.get(cible.casefold(), "") or cible
    fixes = {
        "intro": "Intro",
        "interlude": "Interlude",
        "entracte": "Interlude",
        "coda": "Coda",
        "outro": "Outro",
        "solo": "Solo",
        "drop": "Drop",
        "hook": "Hook",
        "break": "Instrumental Break",
        "instrumental": "Instrumental Break",
        "build": "Build-up",
        "build-up": "Build-up",
        "buildup": "Build-up",
    }
    cible = fixes.get(texte.casefold())
    if cible:
        return par_casse.get(cible.casefold(), "")
    if _nom_anglais_court(texte):
        return texte
    return ""


def _voix_connues(valeurs: list[str]) -> list[str]:
    par_casse = {item.casefold(): item for item in aplatir(voix_types())}
    resultat: list[str] = []
    for valeur in valeurs:
        propre = par_casse.get(valeur.casefold())
        if propre and propre not in resultat:
            resultat.append(propre)
    return resultat


def _poser_voix_section(section: Section) -> None:
    """Les voix du catalogue restent dans « voix ». Le reste passe dans « voix_libre ».

    La balise anglaise d'une voix déjà retenue ne fait pas une deuxième voix.
    """
    par_casse = {item.casefold(): item for item in aplatir(voix_types())}
    connues: list[str] = []
    bruts: list[str] = []
    for valeur in section.voix or []:
        propre = " ".join(str(valeur).split())
        if not propre:
            continue
        connu = par_casse.get(propre.casefold())
        if connu:
            if connu not in connues:
                connues.append(connu)
        elif propre not in bruts:
            bruts.append(propre)
    deja = {
        " ".join(str(tag or "").split()).casefold()
        for nom, tag in structure_catalogue()["tags_voix"].items()
        if nom in connues and tag
    }
    inconnues = [
        propre for propre in bruts if propre.casefold() not in deja
    ]
    section.voix = connues
    if not inconnues:
        return
    ajout = ", ".join(inconnues)
    libre = (section.voix_libre or "").strip()
    if not libre:
        section.voix_libre = ajout
    elif ajout.casefold() not in libre.casefold():
        section.voix_libre = f"{libre}, {ajout}"


def _assainir_section(
    item,
    voix_morceau: list[str] | None = None,
    voix_sans_paroles: bool = False,
    exclude: str = "",
) -> Section | None:
    if isinstance(item, str):
        if _est_placeholder(item):
            return None
        nom = _nom_section(item)
        return Section(nom=nom) if nom else None
    if not isinstance(item, dict) or not item.get("nom") or _est_placeholder(item.get("nom")):
        return None
    brut = dict(item)
    for cle in (
        "nom",
        "rimes",
        "ambiance",
        "intensite",
        "vocal",
        "paroles",
        "voix_libre",
        "interpretation",
        "langue",
    ):
        if _est_placeholder(brut.get(cle)):
            brut[cle] = ""
    if isinstance(brut.get("voix"), str):
        brut["voix"] = _liste_utile(brut.get("voix"))
    elif isinstance(brut.get("voix"), list):
        brut["voix"] = [voix for voix in brut["voix"] if not _est_placeholder(voix)]
    nom = _nom_section(str(brut.get("nom")))
    if not nom:
        return None
    brut["nom"] = nom
    lignes = _entier_texte(brut.get("lignes"))
    brut["lignes"] = 0 if lignes is None else min(max(lignes, 0), _MAX_LIGNES)
    section = Section.depuis(brut)
    catalogue = structure_catalogue()
    section.intensite = _choix(section.intensite, catalogue["intensites"], _ALIAS_INTENSITE)
    section.vocal = _choix(section.vocal, catalogue["vocal_styles"], _ALIAS_VOCAL)
    _poser_voix_section(section)
    section.rimes = section.rimes.strip()
    if not re.fullmatch(r"[A-Za-z]{2,12}", section.rimes):
        section.rimes = ""
    section.ambiance = _tronquer_phrase(section.ambiance, 24, 180)
    section.voix_libre = _tronquer_phrase(section.voix_libre, 12, 80)
    section.paroles = _paroles_section(
        section,
        list(voix_morceau or []),
        voix_sans_paroles,
    )
    section.interpretation = _interpretation(section.interpretation)
    section.ambiance = retirer_segments_exclus(section.ambiance, exclude)
    section.voix_libre = retirer_segments_exclus(section.voix_libre, exclude)
    section.interpretation = retirer_segments_exclus(section.interpretation, exclude)
    if section.paroles == "instrumental":
        section.lignes = 0
        section.rimes = ""
    if isinstance(item, dict) and item.get("langue_mode") in {
        "garder",
        "principale",
        "poser",
        "inutilisable",
    }:
        if item.get("langue_mode") == "poser":
            section.langue = langue_section_enregistree(item.get("langue"))
        else:
            section.langue = ""
    else:
        source = item.get("langue") if isinstance(item, dict) and "langue" in item else ""
        section.langue = langue_section_enregistree(source)
    return section


_MOTS_TERME = r"[A-Za-zÀ-ÿ0-9]+(?:\s+[A-Za-zÀ-ÿ0-9]+){0,5}"
_FORMULE_A_LA_PLACE = re.compile(
    rf"(?i)(?<![A-Za-zÀ-ÿ0-9])(?:pas\s+de|sans)\s+({_MOTS_TERME})"
    rf"\s*[,:]\s*({_MOTS_TERME})\s+(?:à|a)\s+la\s+place\b"
)
_FORMULE_REMPLACE = re.compile(
    rf"(?i)\bremplac(?:er|ées|ée|ees|ee|és|es|é|e)\s+({_MOTS_TERME})\s+par\s+({_MOTS_TERME})"
)
_FORMULE_REMPLACE_INVERSE = re.compile(
    rf"(?i)(?<![A-Za-zÀ-ÿ0-9])({_MOTS_TERME})"
    rf"\s+remplac(?:ées|ée|ees|ee|és|es|é|e)\s+par\s+({_MOTS_TERME})"
)
_CITATION_MASQUEE = re.compile(r"«[^»]*»|“[^”]*”|„[^“]*“|\"[^\"]*\"", re.DOTALL)
_CHAMPS_LIES = ("ambiance", "voix_libre", "interpretation")


def _paires_remplacement(texte: str) -> list[tuple[str, str]]:
    """Ancienne formulation et version actuelle. « Pas de X. » seul n'en est pas une."""
    if not texte:
        return []
    paires: list[tuple[str, str]] = []
    vus: set[tuple[str, str]] = set()
    for motif in (_FORMULE_A_LA_PLACE, _FORMULE_REMPLACE, _FORMULE_REMPLACE_INVERSE):
        for match in motif.finditer(texte):
            ancien = " ".join(match.group(1).split())
            nouveau = " ".join(match.group(2).split())
            if not ancien or not nouveau:
                continue
            cle = (_phrase_plise(ancien), _phrase_plise(nouveau))
            if not cle[0] or not cle[1] or cle[0] == cle[1] or cle in vus:
                continue
            vus.add(cle)
            paires.append((ancien, nouveau))
    return paires


def _masquer(texte: str, motif: re.Pattern, prefixe: str) -> tuple[str, list[str]]:
    gardes: list[str] = []

    def remplacer(match, gardes=gardes):
        gardes.append(match.group(0))
        return f"\ue000{prefixe}{len(gardes) - 1}\ue001"

    return motif.sub(remplacer, texte), gardes


def _demasquer(texte: str, prefixe: str, gardes: list[str]) -> str:
    def remplacer(match):
        return gardes[int(match.group(1))]

    return re.sub("\ue000" + prefixe + r"(\d+)\ue001", remplacer, texte)


def _masquer_formes(texte: str, formes: list[str]) -> tuple[str, list[str]]:
    gardes: list[str] = []
    courant = texte
    for forme in formes:
        forme = " ".join(str(forme).split())
        if not forme:
            continue
        motif = re.compile(
            r"(?<![A-Za-zÀ-ÿ0-9])" + re.escape(forme) + r"(?![A-Za-zÀ-ÿ0-9])",
            re.IGNORECASE,
        )

        def remplacer(match, gardes=gardes):
            gardes.append(match.group(0))
            return f"\ue000p{len(gardes) - 1}\ue001"

        courant = motif.sub(remplacer, courant)
    return courant, gardes


def _substituer_formule(texte: str, ancien: str, nouveau: str) -> str:
    ancien_plie = _phrase_plise(ancien)
    nouveau_plie = _phrase_plise(nouveau)

    def remplacer(match):
        if (
            _phrase_plise(match.group(1)) == ancien_plie
            and _phrase_plise(match.group(2)) == nouveau_plie
        ):
            return nouveau
        return match.group(0)

    for motif in (_FORMULE_A_LA_PLACE, _FORMULE_REMPLACE, _FORMULE_REMPLACE_INVERSE):
        texte = motif.sub(remplacer, texte)
    return texte


def _ranger_lignes(texte: str) -> str:
    lignes = []
    for ligne in (texte or "").splitlines():
        propre = " ".join(ligne.split())
        propre = re.sub(r"\s+([,.;:!?…])", r"\1", propre)
        propre = re.sub(r"([,;])(?:\s*[,;])+", r"\1", propre)
        lignes.append(propre.strip(" ,;:"))
    return "\n".join(lignes).strip()


def _appliquer_remplacements(texte: str, paires: list[tuple[str, str]]) -> str:
    courant, citations = _masquer(texte or "", _CITATION_MASQUEE, "c")
    for ancien, nouveau in paires:
        courant = _substituer_formule(courant, ancien, nouveau)
        courant, proteges = _masquer_formes(courant, [nouveau])
        courant = _effacer_terme(courant, ancien)
        courant = _demasquer(courant, "p", proteges)
    courant = _demasquer(courant, "c", citations)
    return _ranger_lignes(courant)


def appliquer_contraintes_remplacees(propre: dict, *sources: str) -> dict:
    """Le thème proposé et les descriptions liées ne gardent que la version actuelle."""
    if not isinstance(propre, dict):
        return propre
    paires: list[tuple[str, str]] = []
    vus: set[tuple[str, str]] = set()
    for source in sources:
        for ancien, nouveau in _paires_remplacement(source or ""):
            cle = (_phrase_plise(ancien), _phrase_plise(nouveau))
            if cle not in vus:
                vus.add(cle)
                paires.append((ancien, nouveau))
    if not paires:
        return propre
    if "theme" in propre:
        texte = _appliquer_remplacements(str(propre.get("theme") or ""), paires)
        if texte:
            propre["theme"] = texte
        else:
            propre.pop("theme", None)
    structure = propre.get("structure")
    if isinstance(structure, list):
        for section in structure:
            if not isinstance(section, dict):
                continue
            for champ in _CHAMPS_LIES:
                if champ not in section:
                    continue
                section[champ] = _appliquer_remplacements(
                    str(section.get(champ) or ""),
                    paires,
                )
    return propre


def assainir_parametres(data) -> dict:
    """Nettoie une proposition. Le même dictionnaire sert au préremplissage."""
    if not isinstance(data, dict):
        return {}
    propre: dict = {}

    theme = data.get("theme")
    if theme and not _est_placeholder(theme):
        texte = _tronquer_theme(str(theme))
        if texte and not _est_placeholder(texte):
            propre["theme"] = texte

    exclude = str(data.get("exclude") or "")

    styles = _uniques(_liste_utile(data.get("styles")), _MAX_STYLES)
    if styles:
        propre["styles"] = styles
    instruments = _uniques(_liste_utile(data.get("instruments")), _MAX_INSTRUMENTS)
    if instruments:
        propre["instruments"] = instruments
    types = _uniques(
        [remplacer_libelle(nom, "voix") for nom in _liste_utile(data.get("voix_types"))],
        _MAX_VOIX,
    )
    if types:
        propre["voix_types"] = types
    voix_morceau = _voix_connues(types)
    timbres = _uniques(_liste_utile(data.get("voix_timbres")), _MAX_VOIX)
    if timbres:
        propre["voix_timbres"] = timbres

    if data.get("tempo_bpm"):
        bpm = _entier_texte(data.get("tempo_bpm")) or 0
        if _TEMPO_MIN <= bpm <= _TEMPO_MAX:
            propre["tempo_bpm"] = bpm

    tonalite = data.get("tonalite")
    if tonalite and str(tonalite).strip() and not _est_placeholder(tonalite):
        propre["tonalite"] = str(tonalite).strip()

    if not _est_placeholder(data.get("mode_musical")):
        mode = _reglage_ouvert(data.get("mode_musical"), musique()["modes"])
        if mode:
            propre["mode_musical"] = mode
    if not _est_placeholder(data.get("signature_rythmique")):
        signature = _reglage_ouvert(data.get("signature_rythmique"), musique()["signatures"])
        if signature:
            propre["signature_rythmique"] = signature

    if "voix_sans_paroles" in data:
        drapeau = _booleen_texte(data.get("voix_sans_paroles"))
        if drapeau is not None:
            propre["voix_sans_paroles"] = drapeau

    structure = data.get("structure")
    if isinstance(structure, str):
        structure = [partie.strip() for partie in structure.split(",") if partie.strip()]
    if isinstance(structure, list) and structure:
        sections = []
        origines = []
        morceau_sans_mots = bool(propre.get("voix_sans_paroles"))
        for item in structure:
            section = _assainir_section(item, voix_morceau, morceau_sans_mots, exclude)
            if section is not None:
                sections.append(section.vers_dict())
                origines.append(item)
            if len(sections) >= _MAX_SECTIONS:
                break
        if sections:
            from .voix_proposition import annoter_section

            propre["structure"] = [
                annoter_section(origine, section)
                for origine, section in zip(origines, sections)
            ]
    from .voix_proposition import assainir_personnages
    personnages = assainir_personnages(data.get("personnages"))
    if personnages:
        propre["personnages"] = personnages
    propre = appliquer_contraintes_remplacees(propre, str(data.get("theme") or ""))
    return poser_signaux_hors_catalogue(propre)


def appliquer_parametres_ia(projet: Projet, data, rapport=None) -> Projet:
    """Ne remplace jamais un choix déjà fait par l'utilisateur."""
    if not isinstance(data, dict):
        return projet
    propre = assainir_parametres(data)
    cles_avant = {voix.cle for voix in projet.voix if voix.cle}

    if "theme" in propre and not (projet.theme or "").strip():
        projet.theme = propre["theme"]

    styles = propre.get("styles") or []
    if styles and _vide(projet.styles):
        projet.styles = list(styles)

    instruments = propre.get("instruments") or []
    if instruments and _vide(projet.instruments):
        projet.instruments = list(instruments)

    if not projet.instrumental and not projet.voix:
        personnages = propre.get("personnages") or []
        if personnages:
            from .voix_proposition import ajouter_personnages

            ajouter_personnages(projet, personnages)
        else:
            types = propre.get("voix_types") or []
            if types and _vide(projet.voix_types):
                projet.voix_types = list(types)
            timbres = propre.get("voix_timbres") or []
            if timbres and _vide(projet.voix_timbres):
                projet.voix_timbres = list(timbres)
        if propre.get("voix_sans_paroles") and not projet.voix_sans_paroles:
            projet.voix_sans_paroles = True
    elif not projet.instrumental:
        if propre.get("voix_sans_paroles") and not projet.voix_sans_paroles:
            projet.voix_sans_paroles = True

    if propre.get("tempo_bpm") and not projet.tempo_bpm:
        projet.tempo_bpm = int(propre["tempo_bpm"])

    tonalite = propre.get("tonalite")
    if (
        tonalite
        and projet.tonalite == auto()
        and not (projet.tonalite_libre or "").strip()
    ):
        connue = _valeur_catalogue(tonalite, musique()["tonalites"])
        if connue:
            projet.tonalite = connue
        elif str(tonalite).strip().casefold() != auto().casefold():
            projet.tonalite = tonalite_autre()
            projet.tonalite_libre = str(tonalite).strip()

    mode = propre.get("mode_musical") or ""
    if mode and projet.mode_musical == auto():
        projet.mode_musical = mode

    signature = propre.get("signature_rythmique") or ""
    if signature and projet.signature_rythmique == auto():
        projet.signature_rythmique = signature

    structure = propre.get("structure")
    structure_neuve = isinstance(structure, list) and structure and not projet.structure
    if structure_neuve:
        sections = []
        items = []
        for item in structure:
            section = _assainir_section(item)
            if section is not None:
                sections.append(section)
                items.append(item if isinstance(item, dict) else {})
            if len(sections) >= _MAX_SECTIONS:
                break
        if sections:
            projet.structure = sections

    from .voix import accorder, poser_champs_derives

    if projet.voix:
        poser_champs_derives(projet, forcer=True)
    accorder(projet)
    if structure_neuve and projet.structure:
        from .voix_proposition import lier_sections_prefill

        lier_sections_prefill(projet, projet.structure, items, rapport)
    if rapport is not None:
        rapport.voix_ajoutees = [voix for voix in projet.voix if voix.cle not in cles_avant]
    return projet
