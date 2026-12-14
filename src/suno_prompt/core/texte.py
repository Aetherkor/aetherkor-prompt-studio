"""Texte : limite Suno, extraction JSON, titre automatique de sauvegarde."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache


def limiter_caracteres(texte: str | None, limite: int) -> str:
    """Coupe au dernier séparateur pour ne pas trancher un tag au milieu."""
    texte = (texte or "").strip()
    if len(texte) <= limite:
        return texte
    coupe = texte[:limite]
    seuil = int(limite * 0.6)
    for separateur in (",", " ", "-", "/"):
        position = coupe.rfind(separateur)
        if position >= seuil:
            return coupe[:position].rstrip(" ,- /")
    return coupe.rstrip(" ,- /")


def _charger_objet(fragment: str):
    fragment = fragment.lstrip()
    if not fragment.startswith("{"):
        return None
    try:
        valeur, _fin = json.JSONDecoder().raw_decode(fragment)
    except json.JSONDecodeError:
        return None
    if isinstance(valeur, dict):
        return valeur
    return None


def _retirer_virgules_finales(fragment: str) -> str:
    """Enlève les virgules juste avant } ou ], sans toucher au texte entre guillemets."""
    resultat: list[str] = []
    dans_chaine = False
    echappe = False
    index = 0
    taille = len(fragment)
    while index < taille:
        caractere = fragment[index]
        if dans_chaine:
            resultat.append(caractere)
            if echappe:
                echappe = False
            elif caractere == "\\":
                echappe = True
            elif caractere == '"':
                dans_chaine = False
            index += 1
            continue
        if caractere == '"':
            dans_chaine = True
            resultat.append(caractere)
            index += 1
            continue
        if caractere == ",":
            suivant = index + 1
            while suivant < taille and fragment[suivant] in " \t\r\n":
                suivant += 1
            if suivant < taille and fragment[suivant] in "}]":
                index = suivant
                continue
        resultat.append(caractere)
        index += 1
    return "".join(resultat)


def extraire_json(texte: str | None):
    """Lit le premier objet JSON, même entouré de texte, et tolère une virgule finale."""
    texte = (texte or "").strip()
    debut = texte.find("{")
    if debut == -1:
        return None
    fragment = texte[debut:]
    valeur = _charger_objet(fragment)
    if valeur is not None:
        return valeur
    return _charger_objet(_retirer_virgules_finales(fragment))


_GUILLEMETS = " \t\"'«»“”"
_LIGNE_BALISES = re.compile(r"^(?:\[[^\]\n]+\]\s*)+$")
_PREFIXE_TITRE = re.compile(r"^(?:titre|title)\s*:\s*", re.IGNORECASE)
_NUMERO_TITRE = re.compile(r"^\d{1,2}[\.\)]\s+")


def _sans_balises_code(texte: str) -> str:
    texte = (texte or "").strip()
    if not texte.startswith("```"):
        return texte
    lignes = texte.splitlines()
    if lignes and lignes[0].startswith("```"):
        lignes = lignes[1:]
    if lignes and lignes[-1].strip() == "```":
        lignes = lignes[:-1]
    return "\n".join(lignes).strip()


_JETON = re.compile(r"[a-zàâäéèêëïîôùûüçœæ]+", re.IGNORECASE)
_ACCENT_DANS_MOT = re.compile(r"[àâäéèêëïîôùûüçœæ]")
# Emprunts courants en anglais : un ou deux de ces mots ne font pas un style français.
_EMPRUNTS_ACCENTUES = frozenset({
    "café", "naïve", "résumé", "façade", "cliché", "décor", "déjà",
    "entrée", "exposé", "protégé", "risqué", "rosé", "fiancé", "fiancée",
    "soufflé", "touché", "purée", "crème", "brûlée", "brûlé",
})
_MOTS_FRANCAIS = frozenset({
    "le", "la", "les", "une", "des", "du", "de", "et", "au", "aux",
    "avec", "pour", "dans", "qui", "que", "cette", "ces", "mais",
    "voix", "chant", "chanteur", "chanteuse", "douce", "doux",
    "couplet", "refrain", "pont",
})
_FORMULE_INSTRUMENTALE = re.compile(r"instrumental\s*,\s*no\s+vocals", re.IGNORECASE)
_VOIX_PRESENTE = re.compile(
    r"\b(?:wordless|vocals?|voices?|singers?|singing|sung|choir|choral|"
    r"humming|hummed|voix|chants?|chanteurs?|chanteuses?|chorale)\b",
    re.IGNORECASE,
)
_VOIX_ABSENTE = re.compile(
    r"\b(?:no|without)\s+(?:vocals?|voices?|singers?|singing)\b",
    re.IGNORECASE,
)


_PHRASE_CITEE = re.compile(
    r"«([^»]+)»|“([^”]+)”|„([^“]+)“|\"([^\"]+)\""
)


def phrases_citees(texte: str | None) -> list[str]:
    """Phrases entre guillemets, dans l'ordre, sans doublon.

    Les espaces intérieurs sont ramenés à un seul. Une citation vide est ignorée.
    """
    vues: list[str] = []
    for correspondance in _PHRASE_CITEE.finditer(texte or ""):
        brut = next(groupe for groupe in correspondance.groups() if groupe is not None)
        phrase = " ".join(brut.split())
        if phrase and phrase not in vues:
            vues.append(phrase)
    return vues


def _debut_bloc_cite(source: str, debut_guillemet: int) -> int:
    """Inclut l'étiquette qui finit par « : », sur la même ligne ou la ligne d'avant."""
    saut = source.rfind("\n", 0, debut_guillemet)
    debut_ligne = 0 if saut < 0 else saut + 1
    if source[debut_ligne:debut_guillemet].strip().endswith(":"):
        return debut_ligne
    if saut < 0:
        return debut_guillemet
    saut_avant = source.rfind("\n", 0, debut_ligne - 1)
    debut_prec = 0 if saut_avant < 0 else saut_avant + 1
    if source[debut_prec:saut].strip().endswith(":"):
        return debut_prec
    return debut_guillemet


def blocs_cites(texte: str | None) -> list[str]:
    """Citations telles qu'écrites : guillemets, retours à la ligne et étiquette.

    L'étiquette est la ligne, ou la ligne juste avant, lorsqu'elle se termine par « : ».
    """
    source = texte or ""
    vues: list[str] = []
    for correspondance in _PHRASE_CITEE.finditer(source):
        interieur = next(groupe for groupe in correspondance.groups() if groupe is not None)
        if not interieur.strip():
            continue
        debut = _debut_bloc_cite(source, correspondance.start())
        bloc = source[debut : correspondance.end()]
        if bloc and bloc not in vues:
            vues.append(bloc)
    return vues


_APOSTROPHES = str.maketrans({
    "’": "'",
    "‘": "'",
    "ʼ": "'",
    "´": "'",
    "`": "'",
    "′": "'",
    "‛": "'",
})
_GUILLEMETS_CITATION = re.compile(r"[«»“”„‟‹›「」\"]")


def _comparable(texte: str | None) -> str:
    """Apostrophes, guillemets, espaces et casse ramenés à la même forme."""
    brut = (texte or "").translate(_APOSTROPHES)
    brut = _GUILLEMETS_CITATION.sub(" ", brut)
    return " ".join(brut.split()).casefold()


def avertir_phrases_absentes(
    theme: str | None,
    paroles: str | None,
    consigne_assistant: str | None = None,
) -> list[str]:
    """Contrôle local : une citation doit être reprise, à la forme près.

    Le thème et, s'il y en a un, le dernier message de l'utilisateur à
    l'assistant sont lus. Le message garde la citation d'origine.
    """
    if not (paroles or "").strip():
        return []
    paroles_cmp = _comparable(paroles)
    messages = []
    vus: set[str] = set()
    for source in (theme, consigne_assistant):
        for phrase in phrases_citees(source):
            cle = _comparable(phrase)
            if not cle or cle in vus:
                continue
            vus.add(cle)
            if cle not in paroles_cmp:
                messages.append(
                    f"La phrase citée « {phrase} » n'apparaît pas telle quelle dans les paroles."
                )
    return messages


# Mots anglais sûrs pour une balise audible. Les catalogues en ajoutent
# (_mots_anglais_surs). Un mot absent des deux n'entre pas dans les crochets :
# l'indication reste une consigne d'écriture.
_ANGLAIS_SUR = frozenset({
    "acoustic", "aggressive", "airy", "alto", "ambient", "analog", "analogue",
    "androgynous", "arp", "arpeggio", "bagpipe", "bagpipes", "banjo", "baritone",
    "bass", "beatbox", "belting", "bell", "bells", "brass", "breathy", "bright",
    "cello", "celtic", "chamber", "chant", "chanted", "chanting", "child",
    "choir", "choral", "cinematic", "clap", "clean", "clear", "close", "cold",
    "countertenor", "crooner", "crystalline", "dark", "deep", "delay", "dense",
    "dirty", "disco", "distant", "distortion", "dreamy", "drill", "drone",
    "drum", "drums", "dry", "dub", "duet", "duo", "dusty", "echo", "electric",
    "electronic", "epic", "ethereal", "falsetto", "fast", "female", "flute",
    "folk", "full", "funk", "fx", "gang", "gentle", "grainy", "gritty", "group",
    "growl", "growled", "guitar", "guitars", "hall", "harmonica", "harmony",
    "harp", "haunting", "head", "heavy", "high", "hoarse", "hook", "horn",
    "horns", "house", "huge", "hum", "humming", "industrial", "intimate",
    "jazz", "kick", "lead", "light", "lofi", "low", "lush", "male", "massive",
    "melancholic", "melancholy", "melodic", "metal", "metallic", "mezzo", "mic",
    "nasal", "night", "noise", "nostalgic", "octave", "operatic", "orchestra",
    "orchestral", "organ", "ostinato", "pad", "pads", "percussion", "phonk",
    "piano", "plate", "pop", "powerful", "punk", "rain", "raspy", "raw",
    "reed", "reggae", "reverb", "rhodes", "riff", "rock", "room", "round",
    "saturation", "sax", "scat", "scream", "screamed", "sitar", "slow", "smooth",
    "snare", "soft", "solo", "soprano", "soul", "soulful", "space", "sparse",
    "spoken", "spring", "stack", "stacked", "stacks", "string", "strings",
    "sultry", "synth", "synths", "tape", "techno", "teen", "tenor", "texture",
    "theatrical", "trance", "trap", "trio", "unison", "veiled", "vibrato",
    "vinyl", "violin", "vocal", "vocals", "voice", "voices", "warm", "wet",
    "whisper", "whispered", "whispery", "wide", "yodel",
})
# Genres, humeurs, instruments et techniques que les catalogues n'écrivent pas
# toujours en anglais (trompette, accordéon, lo-fi, 808 déjà couvert par le chiffre).
_ANGLAIS_COMPLEMENT = frozenset({
    "accordion", "ad-lib", "ad-libs", "adlib", "adlibs", "anthem", "anthemic",
    "atmospheric", "auto-tune", "autotune", "backing", "ballad", "bassoon",
    "bittersweet", "bodhran", "bouncy", "bowed", "build-up", "buildup",
    "breakdown", "call", "calm", "catchy", "celesta", "chimes", "christmas",
    "clarinet",
    "classical", "cowbell", "crash", "crescendo", "cymbal", "cymbals", "digital",
    "distorted", "dramatic", "driving", "edm", "eerie", "emotional", "energetic",
    "euphoric", "explosive", "fade", "fade-in", "fade-out", "festive", "fiddle",
    "film", "fingerstyle", "fretless", "fry", "glockenspiel", "groovy",
    "handpan", "happy", "hard", "hardstyle", "harmonies", "harmonized",
    "harpsichord", "hi-hat", "hi-hats", "hihat", "hihats", "hopeful", "hypnotic",
    "in", "intense", "j-pop", "joyful", "k-pop", "legato", "lo-fi", "lonely",
    "mandolin", "maracas", "melisma", "moderate", "moody", "muted", "mysterious",
    "oohs", "aahs",
    "oboe", "out", "piccolo", "pipe", "pipes", "pizzicato", "playful",
    "psychedelic", "r&b", "rapped", "rapping", "recorder", "response", "ride",
    "romantic", "sad", "saxophone", "score", "serene", "shout", "shouted",
    "sleigh", "somber", "spooky", "staccato", "sub", "synth-pop", "tambourine",
    "tense", "theremin", "timpani", "tom", "toms", "tremolo", "triumphant",
    "trumpet", "trombone", "tuba", "bugle", "uilleann", "ukulele", "unplugged",
    "upbeat", "uplifting", "vibraphone", "viola", "whistle", "wistful", "word",
    "wurlitzer", "xylophone",
})
# Restes français du catalogue, souvent sans accent. Ils ne deviennent pas anglais.
_PAS_ANGLAIS = frozenset({
    "accordeon", "acoustique", "analogique", "arpegiateurs", "basse", "basses",
    "basson", "batterie", "chanson", "cinematique", "clavecin", "classique",
    "clochettes", "clarinette", "complet", "contrebasse", "cordes", "cor",
    "cornemuse", "cuivres", "electrique", "electronique", "epique", "francaise",
    "guitare", "guitares", "harpe", "hautbois", "latines", "mandoline",
    "medieval", "musique", "opera", "orchestre", "orgue", "percussions",
    "synthe", "tambourin", "theremine", "trompette", "violon", "violoncelle",
    "ye",
})
_MOT_TAG = re.compile(r"[A-Za-z0-9]+(?:[&-][A-Za-z0-9]+)*")


def _morceau_interdit(morceau: str) -> bool:
    if morceau in _MOTS_FRANCAIS or morceau in _PAS_ANGLAIS:
        return True
    return any(
        partie in _MOTS_FRANCAIS or partie in _PAS_ANGLAIS
        for partie in re.split(r"[&-]", morceau)
    )


def _ajouter_mot_sur(mots: set[str], mot: str) -> None:
    plie = mot.casefold()
    if not plie:
        return
    if plie.isdigit() or len(plie) >= 2 or "-" in plie or "&" in plie:
        mots.add(plie)
    if "-" not in plie and "&" not in plie:
        return
    for partie in re.split(r"[&-]", plie):
        if len(partie) >= 3 and partie.isalpha() and not _morceau_interdit(partie):
            mots.add(partie)


def _recolter_libelle(mots: set[str], libelle) -> None:
    """Retient un libellé de catalogue déjà anglais. Un mot français écarte tout."""
    propre = " ".join(str(libelle).split())
    if not propre or not propre.isascii() or _ACCENT_DANS_MOT.search(propre):
        return
    morceaux = propre.split()
    if not morceaux or any(_MOT_TAG.fullmatch(morceau) is None for morceau in morceaux):
        return
    plies = [morceau.casefold() for morceau in morceaux]
    if any(_morceau_interdit(morceau) for morceau in plies):
        return
    for morceau in plies:
        _ajouter_mot_sur(mots, morceau)


@lru_cache(maxsize=1)
def _mots_anglais_surs() -> frozenset[str]:
    """Liste sûre : mots écrits à la main, plus les balises anglaises des catalogues."""
    mots: set[str] = set()
    for mot in _ANGLAIS_SUR | _ANGLAIS_COMPLEMENT:
        _ajouter_mot_sur(mots, mot)
    from .catalogues import aplatir, forme_anglaise, instruments, structure_catalogue, styles

    catalogue = structure_catalogue()
    libelles = list(catalogue.get("options") or [])
    for cle in ("tags_vocal", "tags_intensite", "tags_voix", "tags_timbre"):
        valeurs = catalogue.get(cle) or {}
        if isinstance(valeurs, dict):
            libelles.extend(valeurs.values())
    libelles.extend(aplatir(styles()))
    libelles.extend(aplatir(instruments()))
    for libelle in libelles:
        _recolter_libelle(mots, libelle)
    for nom in aplatir(styles()):
        _recolter_forme_anglaise(mots, forme_anglaise(nom, "styles"))
    for nom in aplatir(instruments()):
        _recolter_forme_anglaise(mots, forme_anglaise(nom, "instruments"))
    return frozenset(mots)


def _recolter_forme_anglaise(mots: set[str], libelle) -> None:
    """Retient la forme anglaise du catalogue, même si l'ancien reste français l'écartait."""
    propre = " ".join(str(libelle or "").split())
    if not propre or not propre.isascii() or _ACCENT_DANS_MOT.search(propre):
        return
    morceaux = propre.split()
    if not morceaux or any(_MOT_TAG.fullmatch(morceau) is None for morceau in morceaux):
        return
    if any(morceau.casefold() in _MOTS_FRANCAIS for morceau in morceaux):
        return
    for morceau in morceaux:
        _ajouter_mot_sur(mots, morceau)


def _token_anglais_sur(mot: str, surs: frozenset[str]) -> bool:
    plie = mot.casefold()
    if plie.isdigit() or plie in surs:
        return True
    if "-" not in plie and "&" not in plie:
        return False
    parties = [partie for partie in re.split(r"[&-]", plie) if partie]
    if len(parties) < 2:
        return False
    return all(
        partie.isdigit() or (len(partie) >= 2 and partie in surs) for partie in parties
    )


def indication_anglaise_courte(texte: str | None) -> bool:
    """Vrai seulement pour une indication courte dont chaque mot est anglais.

    Quatre mots au plus, sans virgule ni accent. Un nombre seul (« 808 ») et un
    mot à tiret connu (« lo-fi », « k-pop ») comptent. Sinon ce n'est pas une
    balise : c'est une consigne d'écriture, à laisser entre parenthèses.
    """
    mots = " ".join((texte or "").split()).split()
    if not mots or len(mots) > 4:
        return False
    surs = _mots_anglais_surs()
    for mot in mots:
        if not _MOT_TAG.fullmatch(mot) or not _token_anglais_sur(mot, surs):
            return False
    return True


def role_indication(texte: str | None) -> str:
    """« voix », « energie », « ambiance », ou vide si le texte n'est pas une balise.

    L'énergie gagne quand le même mot est aussi un timbre : Soft vient de
    l'intensité. Une façon de chanter (Whisper, Breathy) reste une voix.
    """
    propre = " ".join((texte or "").split())
    if not propre:
        return ""
    bas = propre.casefold()
    from .catalogues import structure_catalogue

    catalogue = structure_catalogue()

    def valeurs(cle: str) -> set[str]:
        return {
            str(valeur).strip().casefold()
            for valeur in (catalogue.get(cle) or {}).values()
            if str(valeur).strip()
        }

    if bas in valeurs("tags_intensite"):
        return "energie"
    if bas in valeurs("tags_timbre") | valeurs("tags_vocal") | valeurs("tags_voix"):
        return "voix"
    from .voix import tag_anglais

    traduit = tag_anglais(propre)
    if traduit and traduit.casefold() != bas:
        return role_indication(traduit)
    if indication_anglaise_courte(propre):
        return "ambiance"
    return ""


def contient_francais(texte: str | None) -> bool:
    """Vrai si le texte contient un mot français clair, ou deux mots accentués.

    Un emprunt courant (« café », « naïve », « résumé ») ne compte pas,
    même s'il porte un accent. Contrôle prévu pour un style. Une ligne de
    balises ignore en plus les mots de la liste anglaise sûre.
    """
    accentues = 0
    for jeton in _JETON.findall((texte or "").casefold()):
        if jeton in _MOTS_FRANCAIS:
            return True
        if (
            len(jeton) >= 4
            and jeton not in _EMPRUNTS_ACCENTUES
            and _ACCENT_DANS_MOT.search(jeton)
        ):
            accentues += 1
            if accentues >= 2:
                return True
    return False


def _jetons_nom(texte: str) -> list[str]:
    return _JETON.findall((texte or "").casefold())


_SUFFIXES_DERIVES = ("ing", "ed", "es", "ers", "er", "ly", "s")


def _forme_derivee(jeton: str, anglais: str) -> bool:
    """Vrai si le tag anglais est le mot plus une finale (belting, screamed)."""
    for morceau in _jetons_nom(anglais):
        if len(morceau) <= len(jeton) or not morceau.startswith(jeton):
            continue
        if morceau[len(jeton) :] in _SUFFIXES_DERIVES:
            return True
    return False


def _partie_anglaise(texte: str) -> bool:
    jetons = _jetons_nom(texte)
    if not jetons:
        return False
    surs = _mots_anglais_surs()
    return all(jeton in surs for jeton in jetons)


def _separer_libelle(libelle: str) -> tuple[str, str]:
    """Partie française, puis la glose anglaise du libellé s'il y en a une."""
    texte = " ".join(str(libelle).split())
    parenthese = re.fullmatch(r"(.+?)\s*\((.+)\)", texte)
    if parenthese:
        tete, glose = parenthese.group(1).strip(), parenthese.group(2).strip()
        if _partie_anglaise(glose):
            return tete, glose
        return texte, ""
    if " / " in texte:
        gauche, droite = (partie.strip() for partie in texte.split(" / ", 1))
        if _partie_anglaise(droite):
            return gauche, droite
    return texte, ""


@lru_cache(maxsize=1)
def _noms_francais_catalogue() -> frozenset[str]:
    """Mots de la partie française d'un libellé, quand le tag anglais est un autre mot.

    « Soprano » reste anglais : le tag est le même mot. « Baryton » ne l'est pas :
    le tag est « Baritone ». « Belt » non plus : « Belting » en est une forme dérivée.
    Un mot déjà écrit dans la partie anglaise du libellé ne compte pas.
    """
    from .catalogues import aplatir, instruments, nom_anglais_instrument, structure_catalogue

    noms: set[str] = set()
    catalogue = structure_catalogue()

    def retenir(francais: str, anglais: str) -> None:
        if " ".join(francais.split()).casefold() == " ".join(str(anglais).split()).casefold():
            return
        partie, glose = _separer_libelle(francais)
        deja = set(_jetons_nom(anglais)) | set(_jetons_nom(glose))
        for jeton in _jetons_nom(partie):
            if len(jeton) < 3 or jeton in deja:
                continue
            if _forme_derivee(jeton, anglais) or _forme_derivee(jeton, glose):
                continue
            noms.add(jeton)

    for table in (catalogue.get("tags_voix") or {}, catalogue.get("tags_timbre") or {}):
        for francais, anglais in table.items():
            retenir(str(francais), str(anglais))
    for nom in aplatir(instruments()):
        anglais = nom_anglais_instrument(nom)
        if anglais:
            retenir(nom, anglais)
            continue
        partie, glose = _separer_libelle(nom)
        jetons = _jetons_nom(partie)
        if not (_ACCENT_DANS_MOT.search(partie) or any(jeton in _PAS_ANGLAIS for jeton in jetons)):
            continue
        ignores = set(_jetons_nom(glose))
        for jeton in jetons:
            if len(jeton) < 3 or jeton in ignores or _forme_derivee(jeton, glose):
                continue
            if jeton in _PAS_ANGLAIS or _ACCENT_DANS_MOT.search(jeton):
                noms.add(jeton)
    return frozenset(noms)


def _ligne_de_balises_francaise(ligne: str) -> bool:
    """Comme contient_francais, sans compter un mot de la liste anglaise sûre.

    Un nom français du catalogue compte, quand son tag anglais est un autre mot.
    """
    surs = _mots_anglais_surs()
    francais_catalogue = _noms_francais_catalogue()
    accentues = 0
    for jeton in _JETON.findall(ligne.casefold()):
        if jeton in surs:
            continue
        if jeton in _MOTS_FRANCAIS or jeton in francais_catalogue:
            return True
        if (
            len(jeton) >= 4
            and jeton not in _EMPRUNTS_ACCENTUES
            and _ACCENT_DANS_MOT.search(jeton)
        ):
            accentues += 1
            if accentues >= 2:
                return True
    return False


def balises_contiennent_du_francais(texte: str | None) -> bool:
    """Vrai si une ligne faite seulement de crochets contient du français.

    Les lignes chantées ne comptent pas : elles restent dans la langue du morceau.
    Un mot de la liste anglaise sûre non plus : « chant » dans « full duo chant »
    ne déclenche pas la relance.
    """
    for ligne in (texte or "").splitlines():
        if _LIGNE_BALISES.fullmatch(ligne.strip()) and _ligne_de_balises_francaise(ligne):
            return True
    return False


def retirer_mentions_de_voix(style: str | None) -> tuple[str, bool]:
    """Retire un tag qui décrit une voix. La formule « instrumental, no vocals » reste."""
    texte = style or ""
    if not texte.strip():
        return texte, False
    protege = _FORMULE_INSTRUMENTALE.sub("\u0000", texte)
    gardes: list[str] = []
    retire = False
    for morceau in protege.split(","):
        morceau = morceau.strip()
        if not morceau:
            continue
        if "\u0000" in morceau:
            gardes.append(morceau)
            continue
        if _VOIX_ABSENTE.search(morceau):
            gardes.append(morceau)
            continue
        if _VOIX_PRESENTE.search(morceau):
            retire = True
            continue
        gardes.append(morceau)
    if not retire:
        return texte, False
    resultat = ", ".join(gardes).replace("\u0000", "instrumental, no vocals")
    return resultat.strip(" ,"), True


def nettoyer_style(texte: str | None) -> str:
    """Garde la ligne de tags et retire un préambule, des guillemets ou un point final."""
    lignes = [ligne.strip() for ligne in _sans_balises_code(texte or "").splitlines() if ligne.strip()]
    if not lignes:
        return ""
    if len(lignes) == 1:
        choisi = lignes[0]
    else:
        candidats = [ligne for ligne in lignes if "," in ligne]
        if not candidats:
            choisi = lignes[0]
        else:
            sans_phrase = [
                ligne for ligne in candidats if ". " not in ligne and not ligne.endswith(".")
            ]
            pool = sans_phrase or candidats
            choisi = max(pool, key=lambda ligne: (ligne.count(","), lignes.index(ligne)))
    if choisi.count(":") == 1 and "," in choisi.split(":", 1)[1]:
        choisi = choisi.split(":", 1)[1].strip()
    choisi = choisi.strip(_GUILLEMETS)
    if choisi.endswith("."):
        choisi = choisi[:-1].rstrip()
    return choisi.strip(_GUILLEMETS)


def nettoyer_paroles(texte: str | None) -> str:
    """Retire un préambule placé avant le premier tag de section."""
    propre = _sans_balises_code(texte or "")
    lignes = propre.splitlines()
    for index, ligne in enumerate(lignes):
        if ligne.strip().lstrip(_GUILLEMETS).startswith("["):
            debut = lignes[index].lstrip().lstrip(_GUILLEMETS)
            lignes[index] = debut
            return "\n".join(lignes[index:]).strip()
    return propre.strip()


def _mots_balise(texte: str) -> list[str]:
    return [" ".join(part.split()) for part in (texte or "").split(",") if part.strip()]


def _traduire_liste_balise(texte: str) -> str:
    from .voix import traduire_mot_francais

    morceaux = []
    for mot in _mots_balise(texte):
        morceaux.append(traduire_mot_francais(mot) or mot)
    return ", ".join(morceaux)


def _traduire_groupe_balise(groupe: str) -> str:
    if ":" in groupe:
        gauche, droite = groupe.split(":", 1)
        droite_traduite = _traduire_liste_balise(droite)
        if droite_traduite:
            return f"{gauche.strip()}: {droite_traduite}"
        return gauche.strip()
    return _traduire_liste_balise(groupe)


def _partie_voix_groupe(groupe: str) -> str:
    if ":" in groupe and _est_nom_de_section(groupe.split(":", 1)[0]):
        return groupe.split(":", 1)[1]
    return groupe


def _groupe_voix_connu(groupe: str) -> bool:
    from .voix import tag_anglais

    jetons = _mots_balise(_partie_voix_groupe(groupe))
    return bool(jetons) and all(tag_anglais(jeton) for jeton in jetons)


def _est_tete_section(groupe: str) -> bool:
    return _est_nom_de_section(groupe.split(":", 1)[0])


def _normaliser_voix_n(partie: str) -> str:
    morceaux = []
    for mot in _mots_balise(partie):
        bas = mot.casefold()
        if bas == "voix":
            morceaux.append("Voice")
        elif bas.startswith("voix ") and bas[5:].isdigit():
            morceaux.append(f"Voice {bas[5:]}")
        else:
            morceaux.append(mot)
    return ", ".join(morceaux)


def _elargir_partie_voix(partie: str, projet) -> str:
    """Remplace une étiquette courte (Voice N, nom seul) par la balise complète."""
    from .voix import balise_voix, mot_balise_voix

    partie = _normaliser_voix_n(partie)
    if not partie or projet is None:
        return partie
    for voix in getattr(projet, "voix", None) or []:
        plein = balise_voix(voix)
        courts = {
            mot_balise_voix(voix).casefold(),
            " ".join(str(voix.nom or "").split()).casefold(),
            " ".join(str(voix.balise or "").split()).casefold(),
            " ".join(str(voix.cle or "").split()).casefold(),
        }
        courts.discard("")
        if partie.casefold() in courts and plein.casefold() != partie.casefold():
            return plein
    return partie


def _elargir_groupe_balise(groupe: str, projet) -> str:
    if projet is None:
        return groupe
    if _est_tete_section(groupe) and ":" in groupe:
        gauche, droite = groupe.split(":", 1)
        elargi = _elargir_partie_voix(droite.strip(), projet)
        if elargi:
            return f"{gauche.strip()}: {elargi}"
        return gauche.strip()
    if _est_tete_section(groupe):
        return groupe
    return _elargir_partie_voix(groupe, projet)


def _groupe_energie(groupe: str) -> bool:
    mots = _mots_balise(_partie_voix_groupe(groupe))
    return bool(mots) and all(role_indication(mot) == "energie" for mot in mots)


def _ajouter_phrase(phrases: set[str], texte: str) -> None:
    propre = " ".join((texte or "").split())
    if not propre:
        return
    phrases.add(propre.casefold())
    for part in propre.split(","):
        part = " ".join(part.split())
        if part:
            phrases.add(part.casefold())


def _voix_liees(section, projet) -> list:
    if projet is None:
        return []
    voix = list(getattr(projet, "voix", None) or [])
    if section is None:
        return voix
    citees = {
        " ".join(str(cle).split()).casefold()
        for cle in (getattr(section, "voix_citees", None) or [])
        if str(cle).strip()
    }
    if not citees:
        return voix
    gardees = []
    for item in voix:
        cle = " ".join(str(getattr(item, "cle", "") or "").split()).casefold()
        nom = " ".join(str(getattr(item, "nom", "") or "").split()).casefold()
        if cle in citees or nom in citees:
            gardees.append(item)
    return gardees


def _section_du_nom(projet, nom: str):
    if projet is None or not nom:
        return None
    cle = cle_section(nom)
    for section in getattr(projet, "structure", None) or []:
        if cle_section(getattr(section, "nom", "")) == cle:
            return section
    return None


def _phrases_libres(section, projet) -> set[str]:
    """Voix libre de la section, indication libre, techniques et effets de la carte."""
    phrases: set[str] = set()
    if section is not None:
        _ajouter_phrase(phrases, getattr(section, "voix_libre", "") or "")
    from .voix import tag_anglais

    for item in _voix_liees(section, projet):
        _ajouter_phrase(phrases, getattr(item, "libre", "") or "")
        for groupe in (getattr(item, "techniques", None), getattr(item, "effets", None)):
            for valeur in groupe or []:
                _ajouter_phrase(phrases, valeur)
                traduit = tag_anglais(valeur)
                if traduit:
                    _ajouter_phrase(phrases, traduit)
    return phrases


def _phrases_carte(section, projet) -> set[str]:
    """Façons et timbres de la carte. Soft, qui est une énergie, reste une ambiance."""
    phrases: set[str] = set()
    from .voix import tag_anglais

    for item in _voix_liees(section, projet):
        for groupe in (getattr(item, "timbres", None), getattr(item, "facon", None)):
            for valeur in groupe or []:
                traduit = tag_anglais(valeur) or " ".join(str(valeur).split())
                if role_indication(traduit) == "energie":
                    continue
                _ajouter_phrase(phrases, traduit)
    return phrases


def _est_identite_vocale(segment: str, projet) -> bool:
    """Qui chante, ou une façon du catalogue (Sung, Whisper), ou le nom du personnage."""
    propre = " ".join((segment or "").split())
    if not propre:
        return False
    from .catalogues import structure_catalogue

    identites = set()
    catalogue = structure_catalogue()
    for cle in ("tags_voix", "tags_vocal"):
        for valeur in (catalogue.get(cle) or {}).values():
            mot = " ".join(str(valeur).split())
            if mot:
                identites.add(mot.casefold())
    if propre.casefold() in identites:
        return True
    if projet is None:
        return False
    elargi = _elargir_partie_voix(propre, projet)
    return elargi.casefold() != propre.casefold()


def _est_ambiance_seule(texte: str) -> bool:
    """Un mot d'ambiance, d'énergie ou de timbre. Une phrase reste sur sa ligne."""
    segments = _mots_balise(texte)
    if not segments:
        return False
    from .catalogues import structure_catalogue

    timbres = {
        " ".join(str(valeur).split()).casefold()
        for valeur in (structure_catalogue().get("tags_timbre") or {}).values()
        if str(valeur).strip()
    }
    for segment in segments:
        if len(segment.split()) != 1:
            return False
        if role_indication(segment) in {"energie", "ambiance"}:
            continue
        if segment.casefold() in timbres:
            continue
        return False
    return True


def _est_balise_de_voix(texte: str, projet, section) -> bool:
    """Vrai si ce crochet est la voix, et non une ambiance à replier dans la section."""
    segments = _mots_balise(texte)
    if not segments:
        return False
    libres = _phrases_libres(section, projet)
    carte = _phrases_carte(section, projet)
    entier = " ".join(segments).casefold()
    if entier in libres or entier in carte:
        return True
    for segment in segments:
        bas = segment.casefold()
        if bas in libres or bas in carte or _est_identite_vocale(segment, projet):
            return True
    return False


def _mots_voix_elargis(segments: list[str], projet) -> list[str]:
    mots: list[str] = []
    vus: set[str] = set()

    def ajouter(mot: str) -> None:
        propre = " ".join((mot or "").split())
        if not propre or propre.casefold() in vus:
            return
        vus.add(propre.casefold())
        mots.append(propre)

    for segment in segments:
        elargi = _elargir_partie_voix(segment, projet)
        for mot in _mots_balise(elargi):
            ajouter(mot)
    return mots


def _classer_droite(droite: str, projet, section=None) -> tuple[list[str], list[str]]:
    """L'ambiance reste dans le tag. La voix et les mots libres en sortent."""
    phrases = _phrases_libres(section, projet)
    ambiance: list[str] = []
    voix: list[str] = []
    for segment in _mots_balise(droite):
        if _est_identite_vocale(segment, projet) or segment.casefold() in phrases:
            voix.append(segment)
        else:
            propre = " ".join(segment.split())
            if propre and propre.casefold() not in {item.casefold() for item in ambiance}:
                ambiance.append(propre)
    return ambiance, _mots_voix_elargis(voix, projet)


def _ligne_en_items(ligne: str, projet) -> list[tuple[str, str]]:
    """Sépare le tag de section et la balise qui le suivait sur la même ligne."""
    groupes = [
        _traduire_groupe_balise(groupe)
        for groupe in re.findall(r"\[([^\]\n]+)\]", ligne)
        if groupe.strip()
    ]
    if not groupes:
        return []
    if not _est_tete_section(groupes[0]):
        texte = _elargir_groupe_balise(groupes[0], projet)
        if len(groupes) > 1 and all(_groupe_voix_connu(groupe) for groupe in groupes):
            mots = _mots_voix_elargis(
                [mot for groupe in groupes for mot in _mots_balise(_partie_voix_groupe(groupe))],
                projet,
            )
            if mots:
                texte = ", ".join(mots)
        return [("voix", f"[{texte}]")] if texte else []
    nom, droite = groupes[0], ""
    if ":" in groupes[0] and _est_nom_de_section(groupes[0].split(":", 1)[0]):
        nom, droite = (partie.strip() for partie in groupes[0].split(":", 1))
    ambiance, voix = _classer_droite(droite, projet, _section_du_nom(projet, nom))
    suite = groupes[1:]
    if suite and not voix and all(_groupe_energie(groupe) for groupe in suite):
        # [Verse] [soft] reste sur une ligne : soft est l'énergie, pas une voix.
        tete = f"[{nom}: {', '.join(ambiance)}]" if ambiance else f"[{nom}]"
        reste = " ".join(f"[{groupe}]" for groupe in suite)
        return [("section", f"{tete} {reste}".strip())]
    if suite and all(_groupe_voix_connu(groupe) for groupe in suite):
        for groupe in suite:
            voix.extend(_mots_balise(_partie_voix_groupe(groupe)))
        voix = _mots_voix_elargis(voix, projet)
        suite = []
    items: list[tuple[str, str]] = []
    if ambiance:
        items.append(("section", f"[{nom}: {', '.join(ambiance)}]"))
    else:
        items.append(("section", f"[{nom}]"))
    if voix:
        items.append(("voix", f"[{', '.join(voix)}]"))
    for groupe in suite:
        elargi = groupe
        if not _est_tete_section(groupe):
            elargi = _elargir_groupe_balise(groupe, projet)
        if elargi:
            items.append(("voix", f"[{elargi}]"))
    return items


def _joindre_ambiance(tag_section: str, ajout: str) -> str:
    interieur = tag_section[1:-1] if tag_section.startswith("[") and tag_section.endswith("]") else tag_section
    if ":" in interieur and _est_nom_de_section(interieur.split(":", 1)[0]):
        nom, droite = interieur.split(":", 1)
        mots = _mots_balise(droite)
    else:
        nom, mots = interieur, []
    for morceau in _mots_balise(ajout):
        if morceau.casefold() not in {item.casefold() for item in mots}:
            mots.append(morceau)
    nom = nom.strip()
    if mots:
        return f"[{nom}: {', '.join(mots)}]"
    return f"[{nom}]"


def _ramener_ambiances(items: list[tuple[str, str]], projet) -> list[tuple[str, str]]:
    """Une balise seule qui n'est pas la voix rejoint le tag de la section chantée."""
    if projet is None:
        return items
    sortie: list[tuple[str, str]] = []
    section = None
    for kind, texte in items:
        if kind == "section":
            brut = texte[1:-1] if texte.startswith("[") and texte.endswith("]") else texte
            section = _section_du_nom(projet, brut.split(":", 1)[0].strip())
            sortie.append((kind, texte))
            continue
        chantee = section is not None and getattr(section, "paroles", "") != "instrumental"
        if kind == "voix" and chantee and sortie and sortie[-1][0] == "section":
            interieur = texte[1:-1] if texte.startswith("[") and texte.endswith("]") else texte
            if _est_ambiance_seule(interieur) and not _est_balise_de_voix(
                interieur, projet, section
            ):
                sortie[-1] = ("section", _joindre_ambiance(sortie[-1][1], interieur))
                continue
        sortie.append((kind, texte))
    return sortie


_PAS_REPRISE_VOIX = 4
_MIN_LIGNES_APRES_REPRISE = 3


def _nom_tag_section(texte: str) -> str:
    interieur = (texte or "").strip()
    if interieur.startswith("[") and interieur.endswith("]"):
        interieur = interieur[1:-1]
    return interieur.split(":", 1)[0].strip()


def _sections_par_occurrence(projet) -> dict[tuple[str, int], object]:
    index: dict[tuple[str, int], object] = {}
    vus: dict[str, int] = {}
    for section in getattr(projet, "structure", None) or []:
        cle = cle_section(getattr(section, "nom", ""))
        if not cle:
            continue
        rang = vus.get(cle, 0)
        vus[cle] = rang + 1
        index[(cle, rang)] = section
    return index


def _section_solo(section) -> bool:
    """Une section chantée par une seule voix, d'après son réglage."""
    if section is None:
        return False
    if getattr(section, "paroles", "") in {"instrumental", "vocalises"}:
        return False
    return str(getattr(section, "repliques", "") or "").strip() == "une voix"


def _reprendre_voix_solo(items, section):
    """Recopie la balise de voix au long d'un solo, à l'identique.

    La copie tombe toutes les 4 lignes chantées, seulement s'il reste
    au moins 3 lignes chantées après elle. Une alternance, un ensemble
    ou une section courte ne sont pas touchés.
    """
    if not _section_solo(section):
        return items
    voix = [indice for indice, (kind, _) in enumerate(items) if kind == "voix"]
    if len(voix) != 1:
        return items
    indice = voix[0]
    tag = items[indice][1]
    total = sum(1 for kind, _ in items[indice + 1 :] if kind == "chant")
    coupures = []
    pas = _PAS_REPRISE_VOIX
    while pas < total and total - pas >= _MIN_LIGNES_APRES_REPRISE:
        coupures.append(pas)
        pas += _PAS_REPRISE_VOIX
    if not coupures:
        return items
    voulues = set(coupures)
    resultat = []
    rang = 0
    vu_voix = False
    for item in items:
        if not vu_voix:
            resultat.append(item)
            if item[0] == "voix":
                vu_voix = True
            continue
        if item[0] == "chant":
            if rang in voulues:
                resultat.append(("voix", tag))
            resultat.append(item)
            rang += 1
            continue
        resultat.append(item)
    return resultat


def _repeter_balises_solo(items, projet):
    if projet is None or not getattr(projet, "structure", None):
        return items
    index = _sections_par_occurrence(projet)
    vus: dict[str, int] = {}
    sortie = []
    curseur = 0
    taille = len(items)
    while curseur < taille:
        kind, texte = items[curseur]
        if kind != "section":
            sortie.append(items[curseur])
            curseur += 1
            continue
        bloc = [items[curseur]]
        curseur += 1
        while curseur < taille and items[curseur][0] != "section":
            bloc.append(items[curseur])
            curseur += 1
        cle = cle_section(_nom_tag_section(texte))
        rang = vus.get(cle, 0)
        vus[cle] = rang + 1
        sortie.extend(_reprendre_voix_solo(bloc, index.get((cle, rang))))
    return sortie


def mettre_en_forme_paroles(texte: str | None, projet=None) -> str:
    """Ligne vide entre sections et entre voix, jamais entre une balise et son chant.

    La voix qui partageait la ligne du tag passe sur la ligne suivante.
    Un libellé français du catalogue devient son tag anglais.
    """
    if not (texte or "").strip():
        return (texte or "").strip()
    items: list[tuple[str, str]] = []
    for ligne in (texte or "").splitlines():
        propre = ligne.strip()
        if not propre:
            continue
        if _LIGNE_BALISES.fullmatch(propre):
            items.extend(_ligne_en_items(propre, projet))
        else:
            items.append(("chant", propre))
    items = _ramener_ambiances(items, projet)
    items = _repeter_balises_solo(items, projet)
    sortie: list[str] = []
    precedent = ""
    for kind, propre in items:
        if not propre:
            continue
        if kind == "section" and sortie and sortie[-1] != "":
            sortie.append("")
        elif kind == "voix" and precedent == "chant" and sortie and sortie[-1] != "":
            sortie.append("")
        sortie.append(propre)
        precedent = kind
    while sortie and sortie[-1] == "":
        sortie.pop()
    return "\n".join(sortie)


_NOM_SECTION = re.compile(r"^\[([^\]\n]+)\]")


def garder_lignes_balises(texte: str | None) -> tuple[str, list[str]]:
    """Ne garde que les lignes faites uniquement de balises entre crochets.

    Une ligne vide est ignorée. Une ligne chantée ou une onomatopée est retirée
    et signalée. Le texte renvoyé commence par un tag, ou il est vide.
    """
    propre = nettoyer_paroles(texte)
    gardees: list[str] = []
    retirees = 0
    for ligne in propre.splitlines():
        brute = ligne.strip()
        if not brute:
            continue
        if _LIGNE_BALISES.fullmatch(brute):
            gardees.append(brute)
        else:
            retirees += 1
    avertissements: list[str] = []
    if retirees:
        avertissements.append(
            "Des lignes qui n'étaient pas des balises ont été retirées "
            "de la structure instrumentale."
        )
    return "\n".join(gardees), avertissements


def _partie_avant_deux_points(nom: str) -> str:
    """La clé de section s'arrête avant le nom de personnage."""
    brut = " ".join((nom or "").split())
    if ":" in brut:
        return brut.split(":", 1)[0].strip()
    return brut


def _connue_dans_liste(nom: str, options: list[str]) -> bool:
    """Un nom de la liste, ou la forme numérotée d'un nom de la liste."""
    propre = " ".join((nom or "").split())
    if not propre:
        return False
    par_casse = {option.casefold(): option for option in options}
    if propre.casefold() in par_casse:
        return True
    base = re.sub(r"\s+\d+$", "", propre).strip()
    return bool(base) and base.casefold() != propre.casefold() and base.casefold() in par_casse


def _jetons_sections() -> set[str]:
    jetons: set[str] = set()
    from .catalogues import structure_catalogue

    for option in structure_catalogue()["options"]:
        propre = " ".join(str(option).split()).casefold()
        if not propre:
            continue
        jetons.add(propre)
        for mot in propre.split():
            if len(mot) >= 3:
                jetons.add(mot)
    return jetons


def _est_nom_de_section(nom: str, sections_connues=None) -> bool:
    """Vrai si ce nom ouvre une section, et non une balise de voix.

    On regarde le texte avant les deux-points. Une virgule dans ce texte,
    ou plusieurs mots qui ne sont pas exactement un nom de section, laisse
    la ligne dans la section déjà ouverte. Un seul mot qui est un morceau
    d'un nom du catalogue ouvre encore une section, comme [Break].
    """
    plein = " ".join((nom or "").split())
    if len(plein) < 2:
        return False
    base = _partie_avant_deux_points(plein)
    if not base or "," in base:
        return False
    from .catalogues import structure_catalogue

    options = list(structure_catalogue()["options"])
    if _connue_dans_liste(base, options):
        return True
    from .noms_sections import est_nom_affiche

    if est_nom_affiche(base):
        return True
    for connu in sections_connues or []:
        texte = " ".join(str(connu).split())
        if texte and texte.casefold() == base.casefold():
            return True
    if " " not in base and base.casefold() in _jetons_sections():
        return True
    return False


def mot_ouvre_une_section(mot: str) -> bool:
    """Vrai si une ligne ne contenant que ce mot ouvrirait une section."""
    return _est_nom_de_section(mot)


def _ligne_ouvre_section(ligne: str, sections_connues=None) -> bool:
    if not _LIGNE_BALISES.fullmatch((ligne or "").strip()):
        return False
    return _est_nom_de_section(_nom_balise(ligne), sections_connues)


def _blocs_sections(texte: str) -> list[list[str]]:
    return [
        [*bloc.prefixe, *bloc.lignes]
        for bloc in decouper_sections(texte)
        if bloc.prefixe or bloc.lignes
    ]


def garder_sections_vocales(source: str, traduction: str, indices: set[int]) -> str:
    """Remet à l'identique les sections sans paroles. Les autres restent traduites."""
    if not indices:
        return traduction
    src = _blocs_sections(source)
    dst = _blocs_sections(traduction)
    if not src or not dst:
        return traduction
    resultat: list[str] = []
    for index, bloc in enumerate(dst):
        if index in indices and index < len(src):
            resultat.extend(src[index])
        else:
            resultat.extend(bloc)
    return "\n".join(resultat).strip()


def noms_de_sections(texte: str | None, *, sections_connues=None) -> list[str]:
    """Nom de section de chaque ligne qui en ouvre une, dans l'ordre.

    La partie après les deux-points reste dans les paroles, pas dans ce nom.
    """
    noms: list[str] = []
    for ligne in (texte or "").splitlines():
        if not _ligne_ouvre_section(ligne, sections_connues):
            continue
        nom = _partie_avant_deux_points(_nom_balise(ligne))
        if nom:
            noms.append(nom)
    return noms


def cle_section(nom: str) -> str:
    """Nom comparable : partie avant les deux-points, sans tenir compte de la casse."""
    return _partie_avant_deux_points(nom).casefold()


def _nom_balise(ligne: str) -> str:
    correspondance = _NOM_SECTION.match((ligne or "").strip())
    if correspondance is None:
        return ""
    return correspondance.group(1).strip()


@dataclass
class BlocSection:
    """Une section : la ligne de balises, puis les lignes jusqu'au tag suivant.

    prefixe garde une indication placée avant la première section.
    """

    nom: str
    lignes: list[str]
    prefixe: list[str] = field(default_factory=list)

    @property
    def texte(self) -> str:
        return "\n".join([*self.prefixe, *self.lignes])


def decouper_sections(paroles: str | None, *, sections_connues=None) -> list[BlocSection]:
    """Découpe sur une ligne de section. Une indication de voix reste dans le bloc.

    Deux [Chorus] restent deux blocs. Un texte libre avant la première section
    est ignoré. Une indication avant cette section est gardée, avec son texte.
    """
    blocs: list[BlocSection] = []
    courant: BlocSection | None = None
    en_attente: list[str] = []
    garde_avant = False
    for ligne in (paroles or "").splitlines():
        if _ligne_ouvre_section(ligne, sections_connues):
            if courant is not None:
                blocs.append(courant)
            courant = BlocSection(_nom_balise(ligne), [ligne])
            if garde_avant:
                courant.prefixe = en_attente
            en_attente = []
            garde_avant = False
        elif courant is not None:
            courant.lignes.append(ligne)
        elif _LIGNE_BALISES.fullmatch(ligne.strip()):
            garde_avant = True
            en_attente.append(ligne)
        elif garde_avant:
            en_attente.append(ligne)
    if courant is not None:
        blocs.append(courant)
    elif garde_avant and any(ligne.strip() for ligne in en_attente):
        blocs.append(BlocSection("", [], prefixe=en_attente))
    return blocs


def compter_lignes_chantees(paroles: str | None) -> int:
    """Lignes chantées. Une ligne de balises, même une indication, ne compte pas."""
    total = 0
    for bloc in decouper_sections(paroles):
        for ligne in (*bloc.prefixe, *bloc.lignes):
            if ligne.strip() and not _LIGNE_BALISES.fullmatch(ligne.strip()):
                total += 1
    return total


def _joindre(blocs: list[BlocSection]) -> str:
    return "\n".join(bloc.texte for bloc in blocs)


def _garder_separation(nouveau: BlocSection, origine: BlocSection) -> BlocSection:
    """Le bloc réécrit garde les lignes vides qui le séparaient du suivant."""
    vides = 0
    for ligne in reversed(origine.lignes):
        if ligne.strip():
            break
        vides += 1
    lignes = list(nouveau.lignes)
    while lignes and not lignes[-1].strip():
        lignes.pop()
    if not (vides == 0 and len(lignes) == len(nouveau.lignes)):
        lignes.extend("" for _ in range(vides))
    garde = BlocSection(nouveau.nom, lignes)
    garde.prefixe = list(origine.prefixe)
    return garde


def _avertir_ignoree(nom: str) -> str:
    return f"Section ignorée ({nom}) : elle n'était pas demandée."


def recoller_sections(originaux, reponse: str, sections) -> tuple[str, list[str], bool]:
    """Remplace seulement les sections visées. Le refrain réécrit est recopié partout.

    Un [Final Chorus] ne change que s'il est nommé. Si aucune section visée ne
    revient, ok est faux et le texte d'origine est renvoyé tel quel.
    """
    if not isinstance(originaux, list):
        originaux = decouper_sections(originaux)
    cibles = [cle_section(nom) for nom in (sections or []) if cle_section(str(nom))]
    ensemble = set(cibles)
    toutes = not ensemble
    avertissements: list[str] = []
    files: dict[str, list[BlocSection]] = {}
    connus = [bloc.nom for bloc in originaux if bloc.nom]
    connus.extend(str(nom) for nom in (sections or []))
    for bloc in decouper_sections(reponse, sections_connues=connus):
        cle = cle_section(bloc.nom)
        if not toutes and cle not in ensemble:
            avertissements.append(_avertir_ignoree(bloc.nom))
            continue
        if cle == "chorus":
            files.setdefault("chorus", [])
            if not files["chorus"]:
                files["chorus"].append(bloc)
            continue
        files.setdefault(cle, []).append(bloc)
    if toutes:
        ok = bool(files)
    else:
        ok = any(cle in files for cle in ensemble)
    if not ok:
        return _joindre(originaux), avertissements, False
    sorties: list[BlocSection] = []
    for bloc in originaux:
        cle = cle_section(bloc.nom)
        if not toutes and cle not in ensemble:
            sorties.append(bloc)
            continue
        if cle == "chorus" and files.get("chorus"):
            sorties.append(_garder_separation(files["chorus"][0], bloc))
            continue
        file = files.get(cle) or []
        if file:
            sorties.append(_garder_separation(file.pop(0), bloc))
        else:
            sorties.append(bloc)
    return _joindre(sorties), avertissements, True


def noms_nouveaux(originaux, ordre) -> list[str]:
    """Noms de `ordre` qui dépassent le nombre de blocs déjà présents."""
    comptes: dict[str, int] = {}
    for bloc in originaux:
        cle = cle_section(bloc.nom)
        comptes[cle] = comptes.get(cle, 0) + 1
    vus: dict[str, int] = {}
    nouveaux: list[str] = []
    for nom in ordre or []:
        cle = cle_section(str(nom))
        if not cle:
            continue
        vus[cle] = vus.get(cle, 0) + 1
        if vus[cle] > comptes.get(cle, 0):
            nouveaux.append(str(nom).strip())
    return nouveaux


def integrer_structure(originaux, ordre, reponse: str, a_reecrire) -> tuple[str, list[str], bool]:
    """Insère les blocs neufs, retire les absents, et réécrit seulement les noms visés.

    Les blocs déjà là et non réécrits sont recopiés caractère pour caractère,
    dans l'ordre des occurrences. Un [Chorus] réécrit est recopié à chaque refrain.
    """
    if not isinstance(originaux, list):
        originaux = decouper_sections(originaux)
    ordre_propre = [str(nom).strip() for nom in (ordre or []) if str(nom).strip()]
    avertissements: list[str] = []
    comptes: dict[str, int] = {}
    restants: dict[str, list[BlocSection]] = {}
    for bloc in originaux:
        cle = cle_section(bloc.nom)
        comptes[cle] = comptes.get(cle, 0) + 1
        restants.setdefault(cle, []).append(bloc)
    reecrire = {cle_section(str(nom)) for nom in (a_reecrire or []) if cle_section(str(nom))}
    vus: dict[str, int] = {}
    besoin: set[str] = set()
    for nom in ordre_propre:
        cle = cle_section(nom)
        vus[cle] = vus.get(cle, 0) + 1
        if vus[cle] > comptes.get(cle, 0) or cle in reecrire:
            besoin.add(cle)
    ia: dict[str, list[BlocSection]] = {}
    cles_ordre = {cle_section(nom) for nom in ordre_propre}
    for bloc in decouper_sections(reponse, sections_connues=ordre_propre):
        cle = cle_section(bloc.nom)
        if cle not in besoin:
            if cle not in cles_ordre or cle not in reecrire:
                avertissements.append(_avertir_ignoree(bloc.nom))
            continue
        ia.setdefault(cle, []).append(bloc)
    if any(cle not in ia for cle in besoin):
        return _joindre(originaux), avertissements, False
    refrain = ia.get("chorus", [None])[0] if "chorus" in reecrire else None
    ia_files = {cle: list(blocs) for cle, blocs in ia.items()}
    sorties: list[BlocSection] = []
    for nom in ordre_propre:
        cle = cle_section(nom)
        if refrain is not None and cle == "chorus":
            origine = restants[cle].pop(0) if restants.get(cle) else None
            sorties.append(_garder_separation(refrain, origine) if origine else refrain)
            continue
        if cle in reecrire and ia_files.get(cle):
            origine = restants[cle].pop(0) if restants.get(cle) else None
            nouveau = ia_files[cle].pop(0)
            sorties.append(_garder_separation(nouveau, origine) if origine else nouveau)
            continue
        if restants.get(cle):
            sorties.append(restants[cle].pop(0))
            continue
        if ia_files.get(cle):
            sorties.append(ia_files[cle].pop(0))
            continue
        return _joindre(originaux), avertissements, False
    return _joindre(sorties), avertissements, True


def filtrer_chant_des_blocs(texte: str) -> tuple[str, list[str]]:
    """Retire les lignes chantées de chaque bloc renvoyé, sans mélanger les sections."""
    avertissements: list[str] = []
    gardes: list[str] = []
    for bloc in decouper_sections(texte):
        propre, notes = garder_lignes_balises(bloc.texte)
        avertissements.extend(notes)
        if propre.strip():
            gardes.append(propre)
    return "\n".join(gardes), avertissements


def balises_entete(lignes) -> str:
    """Les lignes de balises en tête d'une section, ancien ou nouveau format.

    Une ligne vide entre le tag et la voix ne coupe pas. La ligne chantée,
    ou le tag de la section suivante, arrête la lecture.
    """
    prises: list[str] = []
    for ligne in lignes or []:
        brute = (ligne or "").strip()
        if not brute:
            continue
        if not _LIGNE_BALISES.fullmatch(brute):
            break
        if prises and _ligne_ouvre_section(brute):
            break
        prises.append(brute)
    return " ".join(prises)


def aligner_balises(source: str, traduction: str) -> str:
    """Si les lignes coïncident, remet les tags anglais d'origine sur les lignes de tags."""
    propre = nettoyer_paroles(traduction)
    source_lignes = (source or "").splitlines()
    trad_lignes = propre.splitlines()
    if not trad_lignes or len(source_lignes) != len(trad_lignes):
        return propre
    resultat = []
    for src, dst in zip(source_lignes, trad_lignes):
        if _LIGNE_BALISES.fullmatch(src.strip()) and _LIGNE_BALISES.fullmatch(dst.strip()):
            resultat.append(src.strip())
        else:
            resultat.append(dst)
    return "\n".join(resultat)


def nettoyer_titre(texte: str | None) -> str:
    """Garde la première ligne, sans « Titre : », guillemets ni point final."""
    lignes = [ligne.strip() for ligne in _sans_balises_code(texte or "").splitlines() if ligne.strip()]
    if not lignes:
        return ""
    titre = lignes[0]
    for _ in range(3):
        titre = _PREFIXE_TITRE.sub("", titre).strip()
        titre = re.sub(r"^#+\s*", "", titre).strip()
        titre = _NUMERO_TITRE.sub("", titre).strip()
        if titre.endswith("."):
            titre = titre[:-1].rstrip()
        titre = titre.strip(_GUILLEMETS)
    return " ".join(titre.split())


def construire_titre_auto(theme: str, moment: datetime | None = None) -> str:
    moment = moment or datetime.now()
    mots = (theme or "").split()
    prefixe = " ".join(mots[:5])
    if len(mots) > 5:
        prefixe += "..."
    return f"Auto - {prefixe} - {moment.strftime('%Y-%m-%d %H:%M:%S')}"


def titre_pour_sauvegarde(theme: str, titre_chanson: str = "", moment: datetime | None = None) -> str:
    """Le titre généré nomme la sauvegarde. Sans titre, on garde le nom automatique."""
    chanson = " ".join((titre_chanson or "").split())
    if chanson:
        return chanson[:120].rstrip()
    return construire_titre_auto(theme, moment)
