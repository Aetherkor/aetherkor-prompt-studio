"""Contrôle la sortie : termes exclus, synonymes évidents, gabarits entre chevrons."""

from __future__ import annotations

import re
import unicodedata

# Famille « cri » : le mot, ses flexions et les traductions anglaises usuelles.
_FORMES_CRI = frozenset(
    {
        "cri",
        "cris",
        "crier",
        "crie",
        "cries",
        "crient",
        "criant",
        "criee",
        "criees",
        "cry",
        "crying",
        "cried",
        "scream",
        "screams",
        "screaming",
        "screamed",
        "shout",
        "shouts",
        "shouting",
        "shouted",
        "yell",
        "yells",
        "yelling",
        "yelled",
    }
)
_A_CITER = ("cris", "scream", "shout", "shouted", "yell")
_GABARIT = re.compile(r"<[^>\n]*>")


def _plier(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", (texte or "").casefold())
    return "".join(caractere for caractere in decompose if not unicodedata.combining(caractere))


def _morceaux(exclude: str) -> list[list[str]]:
    morceaux = []
    for part in re.split(r"[,;\n]+", exclude or ""):
        mots = re.findall(r"[a-z0-9]+", _plier(part))
        if mots:
            morceaux.append(mots)
    return morceaux


def _famille_touchee(exclude: str) -> bool:
    return any(mot in _FORMES_CRI for mots in _morceaux(exclude) for mot in mots)


def _parties_pliees(exclude: str) -> list[str]:
    parties = []
    for part in re.split(r"[,;\n]+", exclude or ""):
        mots = re.findall(r"[a-z0-9]+", _plier(part))
        if mots:
            parties.append(" ".join(mots))
    return parties


def _ambigus() -> list[dict]:
    from .catalogues import correspondances

    brut = correspondances().get("ambigus") or []
    return [item for item in brut if isinstance(item, dict)]


def _mot_ambigu(forme: str) -> dict | None:
    cible = _phrase_plise(forme)
    if not cible:
        return None
    for item in _ambigus():
        if _phrase_plise(item.get("mot")) == cible:
            return item
    return None


def avertissements_sens_ambigu(exclude: str) -> list[str]:
    """Une phrase par mot qui désigne à la fois une voix et un instrument.

    Rien n'est bloqué. La phrase propose la forme précise.
    """
    parties = set(_parties_pliees(exclude))
    notes: list[str] = []
    for item in _ambigus():
        if _phrase_plise(item.get("mot")) not in parties:
            continue
        message = " ".join(str(item.get("message") or "").split())
        if message and message not in notes:
            notes.append(message)
    return notes


def _formes_precises(exclude: str, cle: str) -> list[str]:
    parties = set(_parties_pliees(exclude))
    formes: list[str] = []
    for item in _ambigus():
        if _phrase_plise(item.get(cle)) not in parties:
            continue
        for forme in item.get("formes_voix" if cle == "voix_precise" else "formes_instrument") or []:
            propre = " ".join(str(forme).split())
            if propre and propre not in formes:
                formes.append(propre)
    return formes


def _traductions_a_citer(exclude: str) -> list[str]:
    """Anglais d'un nom français exclu : tag de voix, de timbre, ou instrument."""
    parties = set(_parties_pliees(exclude))
    if not parties:
        return []
    from .catalogues import (
        aplatir,
        formes_anglaises,
        instruments,
        structure_catalogue,
        styles,
        variantes_de_nombre,
    )

    trouves: list[str] = []

    def ajouter(forme: str) -> None:
        propre = " ".join(str(forme).split())
        if propre and propre not in trouves:
            trouves.append(propre)

    for domaine, noms in (
        ("instruments", aplatir(instruments())),
        ("styles", aplatir(styles())),
    ):
        for nom in noms:
            cle = " ".join(re.findall(r"[a-z0-9]+", _plier(str(nom))))
            formes = formes_anglaises(nom, domaine)
            faces = {cle} if cle else set()
            for forme in formes:
                face = " ".join(re.findall(r"[a-z0-9]+", _plier(forme)))
                if face:
                    faces.add(face)
            if not faces.intersection(parties):
                continue
            for anglais in formes:
                if not anglais or str(nom).strip().casefold() == anglais.casefold():
                    continue
                ajouter(anglais)
                for variante in variantes_de_nombre(anglais):
                    ajouter(variante)
    catalogue = structure_catalogue()
    for table in (
        catalogue.get("tags_voix") or {},
        catalogue.get("tags_timbre") or {},
        catalogue.get("tags_vocal") or {},
    ):
        for francais, anglais in table.items():
            cle = " ".join(re.findall(r"[a-z0-9]+", _plier(str(francais))))
            if cle not in parties:
                continue
            if str(francais).strip().casefold() != str(anglais).strip().casefold():
                ajouter(str(anglais))
            for forme in _formes_de_la_balise(str(anglais)):
                ajouter(forme)
    return trouves


def _formes_de_la_balise(anglais: str) -> tuple[str, ...]:
    """Deux balises ont un participe et un gérondif. Les autres mots restent tels quels."""
    mot = " ".join(str(anglais or "").split()).casefold()
    if mot == "whisper":
        return ("whispered", "whispering")
    if mot == "growl":
        return ("growled", "growling")
    return ()


# Mots trop généraux pour devenir, à eux seuls, un terme exclu.
_MOTS_COURANTS = frozenset(
    {
        "voix",
        "voice",
        "vocal",
        "vocals",
        "the",
        "and",
        "with",
        "pour",
        "dans",
        "homme",
        "femme",
        "male",
        "female",
    }
)
_INTRO_TERME = r"no|not|without|sans|pas(?:\s+de)?|aucun|aucune|ni|non"
_LIEN_BORD = re.compile(
    r"(?i)(?:^(?:with|and|et|ou|or|de|du|des|sans|no|not|without|pas|au|aux)\b[\s,;:-]*|"
    r"[\s,;:-]*\b(?:with|and|et|ou|or|de|du|des|sans|no|not|without|pas|au|aux)$)"
)


def _phrase_plise(texte: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", _plier(texte)))


def _pliage(texte: str) -> tuple[str, list[int]]:
    """Texte plié, et l'index d'origine de chaque caractère plié."""
    morceaux: list[str] = []
    origines: list[int] = []
    for index, caractere in enumerate(texte or ""):
        plat = "".join(
            item
            for item in unicodedata.normalize("NFKD", caractere.casefold())
            if not unicodedata.combining(item)
        )
        if not plat:
            continue
        morceaux.append(plat)
        origines.extend([index] * len(plat))
    return "".join(morceaux), origines


def _effacer_terme(texte: str, terme: str) -> str:
    """Retire le terme, et le mot de négation collé juste devant."""
    cible = _phrase_plise(terme)
    if not cible or not texte:
        return texte
    plie, origines = _pliage(texte)
    if not plie or not origines:
        return texte
    motif = re.compile(
        r"(?:(?<![a-z0-9])(?:"
        + _INTRO_TERME
        + r")(?![a-z0-9])\s+)?"
        r"(?<![a-z0-9])"
        + re.escape(cible)
        + r"(?![a-z0-9])"
    )
    spans = []
    for match in motif.finditer(plie):
        if match.end() <= match.start():
            continue
        spans.append((origines[match.start()], origines[match.end() - 1] + 1))
    fusionnes: list[tuple[int, int]] = []
    for debut, fin in sorted(spans):
        if fusionnes and debut < fusionnes[-1][1]:
            fusionnes[-1] = (fusionnes[-1][0], max(fusionnes[-1][1], fin))
        else:
            fusionnes.append((debut, fin))
    courant = texte
    for debut, fin in reversed(fusionnes):
        courant = courant[:debut] + " " + courant[fin:]
    return courant


def _faces_libelle(libelle: str, anglais: str) -> set[str]:
    """Faces exactes : libellé, côté du slash, parenthèse, tag anglais."""
    brut = " ".join(str(libelle).split())
    faces = set()
    if brut:
        faces.add(_phrase_plise(brut))
        if " / " in brut:
            gauche, droite = brut.split(" / ", 1)
            faces.add(_phrase_plise(gauche))
            faces.add(_phrase_plise(droite))
        for paren in re.findall(r"\(([^)]*)\)", brut):
            faces.add(_phrase_plise(paren))
    if str(anglais or "").strip():
        faces.add(_phrase_plise(anglais))
    faces.discard("")
    return faces


def _mots_distinctifs(texte: str) -> list[str]:
    return [
        mot
        for mot in re.findall(r"[A-Za-zÀ-ÿ0-9]+", texte or "")
        if len(_plier(mot)) >= 3 and _plier(mot) not in _MOTS_COURANTS
    ]


def _habituel_libelle(libelle: str, anglais: str) -> list[str]:
    brut = " ".join(str(libelle).split())
    francais = re.sub(r"\([^)]*\)", " ", brut.split(" / ", 1)[0])
    francais = " ".join(francais.split())
    candidats: list[str] = []
    if _mots_distinctifs(francais):
        candidats.append(francais)
        candidats.extend(_mots_distinctifs(francais))
    if " / " in brut:
        droite = " ".join(brut.split(" / ", 1)[1].split())
        if _mots_distinctifs(droite):
            candidats.append(droite)
    for paren in re.findall(r"\(([^)]*)\)", brut):
        paren = " ".join(paren.split())
        if _mots_distinctifs(paren):
            candidats.append(paren)
    tag = " ".join(str(anglais or "").split())
    if _mots_distinctifs(tag):
        candidats.append(tag)
    vus: set[str] = set()
    uniques: list[str] = []
    for forme in candidats:
        cle = forme.casefold()
        if cle in vus:
            continue
        vus.add(cle)
        uniques.append(forme)
    return uniques


def _mots_de_libelle(exclude: str) -> list[str]:
    """Mots d'un libellé dont l'exclu est une face exacte, pas un sous-mot.

    « batterie » n'atteint pas « Batterie acoustique ». « voix » seul n'est pas
    un terme exclu.
    """
    parties = set(_parties_pliees(exclude))
    if not parties:
        return []
    mots_exclus = {mot for partie in parties for mot in partie.split()}
    from .catalogues import aplatir, formes_anglaises, instruments, nom_anglais_instrument, structure_catalogue

    catalogue = structure_catalogue()
    entrees: list[tuple[str, str]] = []
    for table in (catalogue.get("tags_voix") or {}, catalogue.get("tags_timbre") or {}):
        for francais, anglais in table.items():
            entrees.append((str(francais), str(anglais)))
    for nom in aplatir(instruments()):
        entrees.append((str(nom), nom_anglais_instrument(str(nom))))
    trouves: list[str] = []
    deja: set[str] = set()
    for libelle, anglais in entrees:
        faces = _faces_libelle(libelle, anglais)
        for forme in formes_anglaises(libelle, "instruments"):
            plie = _phrase_plise(forme)
            if plie:
                faces.add(plie)
        if not parties.intersection(faces):
            continue
        for forme in _habituel_libelle(libelle, anglais):
            cle = forme.casefold()
            if cle in deja:
                continue
            # Une forme précise ne répète pas le mot court qui a deux sens.
            court = _mot_ambigu(forme)
            if court and _phrase_plise(libelle) != _phrase_plise(court.get("mot")):
                continue
            phrase = _phrase_plise(forme)
            if not phrase or phrase in parties:
                continue
            jetons = phrase.split()
            if not jetons or all(
                jeton in mots_exclus or jeton in _MOTS_COURANTS for jeton in jetons
            ):
                continue
            deja.add(cle)
            trouves.append(forme)
    return trouves


def synonymes_a_citer(exclude: str) -> tuple[str, ...]:
    """Synonymes, traductions et mots du libellé. Vide si rien de connu."""
    deja = {mot for mots in _morceaux(exclude) for mot in mots}
    formes: list[str] = []
    if _famille_touchee(exclude):
        formes.extend(forme for forme in _A_CITER if forme not in deja)
    for forme in (
        list(_traductions_a_citer(exclude))
        + _mots_de_libelle(exclude)
        + _formes_precises(exclude, "voix_precise")
        + _formes_precises(exclude, "mot")
    ):
        if forme.casefold() not in deja and forme not in formes:
            formes.append(forme)
    return tuple(formes)


def _ranger_reste(texte: str) -> str:
    courant = " ".join((texte or "").split())
    courant = re.sub(r"\s+([,.;:!?…])", r"\1", courant)
    courant = re.sub(r"([,;])(?:\s*[,;])+", r"\1", courant)
    while True:
        suivant = _LIEN_BORD.sub("", courant).strip(" ,;:-")
        if suivant == courant:
            break
        courant = suivant
    return courant.strip()


def _reste_utile(texte: str, exclude: str) -> str:
    """Retire seulement la mention exclue quand tout le champ aurait disparu."""
    termes: list[str] = []
    vus: set[str] = set()
    for terme in list(termes_interdits(exclude)) + list(synonymes_a_citer(exclude)):
        propre = " ".join(str(terme).split())
        cle = _phrase_plise(propre)
        if propre and cle and cle not in vus:
            vus.add(cle)
            termes.append(propre)
    termes.sort(key=len, reverse=True)
    courant = texte
    for terme in termes:
        courant = _effacer_terme(courant, terme)
    return _ranger_reste(courant)


def retirer_segments_exclus(texte: str | None, exclude: str | None) -> str:
    """Retire un segment qui nomme l'exclu, un synonyme ou une traduction.

    Si un segment reste, il est gardé tel quel. Si tout partirait, seule la
    mention exclue est retirée et le reste utile de la description demeure.
    """
    propre = " ".join((texte or "").split())
    if not propre or not (exclude or "").strip():
        return propre
    synonymes = synonymes_a_citer(exclude or "")
    gardes = []
    for segment in re.split(r"[,;]", propre):
        morceau = segment.strip()
        if not morceau:
            continue
        if contient_terme_exclu(morceau, exclude):
            continue
        if any(contient_terme_exclu(morceau, synonyme) for synonyme in synonymes):
            continue
        gardes.append(morceau)
    if gardes:
        return ", ".join(gardes)
    return _reste_utile(propre, exclude or "")


def termes_interdits(exclude: str) -> set[str]:
    """Le texte exclu, et la famille de synonymes si un mot en fait partie."""
    interdits: set[str] = set()
    for mots in _morceaux(exclude):
        interdits.add(" ".join(mots))
        if len(mots) == 1:
            interdits.add(mots[0])
        if any(mot in _FORMES_CRI for mot in mots):
            interdits.update(_FORMES_CRI)
    return interdits


def exclusions_du_projet(projet) -> str:
    """Le champ Exclure et les mots usés, pour la même règle."""
    parties = []
    for valeur in (
        getattr(projet, "exclude", "") or "",
        getattr(projet, "mots_uses", "") or "",
    ):
        texte = str(valeur).strip()
        if texte:
            parties.append(texte)
    return "\n".join(parties)


def contient_terme_exclu(texte: str | None, exclude: str) -> bool:
    plie = _plier(texte or "")
    for terme in termes_interdits(exclude):
        motif = r"(?<![a-z0-9])" + re.escape(terme) + r"(?![a-z0-9])"
        if re.search(motif, plie):
            return True
    return False


def contient_gabarit(texte: str | None) -> bool:
    return "<" in (texte or "") or ">" in (texte or "")


def retirer_gabarits(texte: str | None) -> str:
    """Enlève les passages entre chevrons. Les crochets Suno ordinaires restent."""
    sans = _GABARIT.sub(" ", texte or "")
    sans = sans.replace("<", " ").replace(">", " ")
    sans = re.sub(r"\[\s*\]", "", sans)
    sans = re.sub(r"\(\s*\)", "", sans)
    lignes = [" ".join(ligne.split()) for ligne in sans.splitlines()]
    return "\n".join(ligne for ligne in lignes if ligne).strip()
