"""Mise en forme de la structure, des balises Suno et du contexte musical."""

from __future__ import annotations

from .catalogues import (
    auto,
    formes_anglaises,
    variantes_de_nombre,
    structure_catalogue,
    tonalite_autre,
)
from .modeles import Section
from .texte import cle_section, indication_anglaise_courte, role_indication
from .voix import balise_voix, mot_balise_voix, tag_anglais


def normaliser_structure(structure) -> list[Section]:
    """Liste de sections. Vide ou None : on prend la structure par défaut."""
    if not structure:
        return [Section(nom=nom) for nom in structure_catalogue()["defaut"]]
    sections = []
    for item in structure:
        if isinstance(item, Section):
            sections.append(item)
        else:
            sections.append(Section.depuis(item))
    return sections


def construire_voix_section(section: Section) -> str:
    parties = []
    if section.voix:
        parties.append(", ".join(section.voix))
    if section.voix_libre:
        parties.append(section.voix_libre)
    return " + ".join(parties)


def _chant_par(section: Section) -> str:
    """Nom anglais du catalogue, le même que dans les balises prévues."""
    catalogue = structure_catalogue()
    tags_voix = catalogue["tags_voix"]
    tags_timbre = catalogue["tags_timbre"]
    parties = []
    if section.voix:
        noms = [
            tags_voix.get(nom) or tags_timbre.get(nom) or nom
            for nom in section.voix
        ]
        parties.append(", ".join(noms))
    libre = (section.voix_libre or "").strip()
    if libre:
        parties.append(libre)
    return " + ".join(parties)


def morceau_sans_mots(projet) -> bool:
    """Tout le morceau est chanté sans mots. L'instrumental pur reste à part."""
    if getattr(projet, "instrumental", False):
        return False
    if getattr(projet, "voix_sans_paroles", False):
        return True
    structure = list(getattr(projet, "structure", None) or [])
    return bool(structure) and all(section.paroles == "vocalises" for section in structure)


def indices_vocalises(projet) -> set[int]:
    """Sections sans mots dans une chanson qui a aussi des paroles."""
    if getattr(projet, "instrumental", False) or morceau_sans_mots(projet):
        return set()
    return {
        index
        for index, section in enumerate(getattr(projet, "structure", None) or [])
        if section.paroles == "vocalises"
    }


def construire_ligne_structure(structure, voix_sans_paroles: bool = False, projet=None) -> str:
    """Ex. « [Verse] (4 lignes; rimes ABAB; intensité douce) ».

    Une structure vide ne reçoit pas le gabarit chanson : l'IA choisit la forme.
    """
    if not structure:
        return ""
    resultats = []
    for section in normaliser_structure(structure):
        details = []
        instrumentale = section.paroles == "instrumental"
        if section.lignes and not instrumentale:
            details.append(f"{section.lignes} lignes")
        if section.rimes and not instrumentale:
            details.append(f"rimes {section.rimes}")
        if section.ambiance:
            details.append(f"ambiance : {section.ambiance}")
        interpretation = (section.interpretation or "").strip()
        if interpretation:
            details.append(f"interprétation : {interpretation}")
        if section.intensite and section.intensite != "auto":
            details.append(f"intensité {section.intensite}")
        if section.vocal and section.vocal != "auto":
            details.append(f"débit {section.vocal}")
        if voix_sans_paroles or section.paroles == "vocalises":
            details.append("voix sans paroles")
        elif instrumentale:
            details.append("instrumental (sans paroles)")
        elif section.paroles == "paroles":
            details.append("avec paroles")
        if (section.langue or "").strip():
            details.append(f"langue : {section.langue.strip()}")
        if not instrumentale:
            voix = _chant_par(section)
            if voix:
                details.append(f"chanté par : {voix}")
            precision = precision_repliques(section, projet)
            if precision:
                details.append(precision)
        if details:
            resultats.append(f"[{section.nom}] ({'; '.join(details)})")
        else:
            resultats.append(f"[{section.nom}]")
    return " - ".join(resultats)


def construire_tags_section(section: Section) -> list[str]:
    """Balises anglaises d'une section, sans doublon, dans l'ordre historique."""
    catalogue = structure_catalogue()
    tags_voix = catalogue["tags_voix"]
    tags_timbre = catalogue["tags_timbre"]
    tags_vocal = catalogue["tags_vocal"]
    tags_intensite = catalogue["tags_intensite"]
    tags: list[str] = []

    def ajouter(tag: str) -> None:
        if tag and tag not in tags:
            tags.append(tag)

    for voix in section.voix:
        ajouter(tags_voix.get(voix, tags_timbre.get(voix, voix)))
    for segment in (section.voix_libre or "").split(","):
        libre = " ".join(segment.split())
        traduit = tag_anglais(libre)
        if traduit:
            ajouter(traduit)
            continue
        if indication_anglaise_courte(libre):
            ajouter(libre)
    if section.vocal in tags_vocal:
        ajouter(tags_vocal[section.vocal])
    if section.intensite in tags_intensite:
        ajouter(tags_intensite[section.intensite])
    # L'ambiance et l'interprétation guident les paroles. Seule une indication
    # courte, sûrement anglaise, peut devenir une balise. Le reste reste entre
    # parenthèses : le modèle la traduit lui-même en une balise audible.
    for indication in (section.ambiance, section.interpretation):
        propre = " ".join((indication or "").split())
        if indication_anglaise_courte(propre):
            ajouter(propre)
    return tags


def _gestes() -> dict:
    brut = structure_catalogue().get("gestes") or {}
    return brut if isinstance(brut, dict) else {}


def _geste_exact(texte: str) -> str:
    """Le geste d'un libellé entier. Un morceau de phrase ne compte pas."""
    propre = " ".join((texte or "").split()).casefold()
    if not propre or propre == "auto":
        return ""
    gestes = _gestes()
    for cle in ("voix", "vocal"):
        table = gestes.get(cle) or {}
        if not isinstance(table, dict):
            continue
        for nom, geste in table.items():
            if " ".join(str(nom).split()).casefold() == propre and str(geste or "").strip():
                return str(geste).strip()
    return ""


def _paires_opposees() -> list[tuple[str, str]]:
    paires = []
    for item in _gestes().get("opposes") or []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            gauche, droite = str(item[0]).strip(), str(item[1]).strip()
            if gauche and droite:
                paires.append((gauche, droite))
    return paires


def avertissement_section(section: Section | None) -> str:
    """Avertissement court si une même voix réunit deux gestes incompatibles.

    Le geste vient du catalogue, et seulement quand l'indication est exactement
    ce libellé. Plusieurs voix citées, un ensemble, ou des répliques qui citent
    plusieurs voix, peuvent faire des gestes différents. Le qui et les façons
    d'une seule voix citée ne comptent pas comme plusieurs voix. Ne corrige
    rien et n'appelle pas l'IA.
    """
    if section is None:
        return ""
    voix = [str(item) for item in (section.voix or []) if str(item).strip()]
    citees = [str(item) for item in (getattr(section, "voix_citees", None) or []) if str(item).strip()]
    repliques = getattr(section, "repliques", "une voix")
    if any(_geste_exact(item) == "ensemble" for item in voix):
        return ""
    if repliques == "ensemble" or len(citees) > 1 or isinstance(repliques, dict):
        return ""
    if isinstance(repliques, list) and len(repliques) > 1:
        return ""
    trouves: dict[str, str] = {}

    def noter(texte: str) -> None:
        propre = " ".join((texte or "").split())
        geste = _geste_exact(propre)
        if geste and geste != "ensemble":
            trouves.setdefault(geste, propre)

    for item in voix:
        noter(item)
    noter(section.vocal or "")
    noter(section.voix_libre or "")
    for gauche, droite in _paires_opposees():
        if gauche in trouves and droite in trouves and trouves[gauche] != trouves[droite]:
            nom = section.nom or "Section"
            return f"{nom} : {trouves[gauche]} et {trouves[droite]} se contredisent."
    return ""


def avertissements_structure(structure) -> list[str]:
    notes: list[str] = []
    for item in structure or []:
        section = item if isinstance(item, Section) else Section.depuis(item)
        note = avertissement_section(section)
        if note and note not in notes:
            notes.append(note)
    return notes


def _aiguilles_instrument(instrument: str) -> list[str]:
    """Le nom du catalogue, ses formes anglaises, et le singulier ou le pluriel simple."""
    nom = " ".join((instrument or "").split())
    if len(nom) < 2:
        return []
    aiguilles = [nom.casefold()]
    for forme in formes_anglaises(nom, "instruments"):
        if not forme or forme.casefold() == nom.casefold():
            continue
        for variante in (forme, *variantes_de_nombre(forme)):
            plie = variante.casefold()
            if len(plie) >= 2 and plie not in aiguilles:
                aiguilles.append(plie)
    return aiguilles


def _cite_instrument(texte: str, aiguilles: list[str]) -> bool:
    bas = (texte or "").casefold()
    return any(aiguille in bas for aiguille in aiguilles)


def citations_instrument(structure, instrument: str) -> dict[str, list[str]]:
    """Sections qui citent l'instrument, dans l'ambiance et dans l'interprétation."""
    aiguilles = _aiguilles_instrument(instrument)
    cites = {"ambiance": [], "interpretation": []}
    if not aiguilles:
        return cites
    for section in normaliser_structure(structure):
        if _cite_instrument(section.ambiance, aiguilles):
            cites["ambiance"].append(section.nom)
        if _cite_instrument(section.interpretation, aiguilles):
            cites["interpretation"].append(section.nom)
    return cites


def sections_qui_citent(structure, instrument: str) -> list[str]:
    """Sections dont l'ambiance ou l'interprétation cite encore l'instrument."""
    aiguilles = _aiguilles_instrument(instrument)
    if not aiguilles:
        return []
    noms = []
    for section in normaliser_structure(structure):
        if (
            _cite_instrument(section.ambiance, aiguilles)
            or _cite_instrument(section.interpretation, aiguilles)
        ):
            noms.append(section.nom)
    return noms


def _ajouter_mot(mots: list[str], mot: str) -> None:
    propre = " ".join((mot or "").split())
    if propre and propre.casefold() not in {item.casefold() for item in mots}:
        mots.append(propre)


def _mot_catalogue(segment: str) -> str:
    traduit = tag_anglais(segment)
    if traduit:
        return traduit
    return " ".join((segment or "").split())


def _segments_indication(texte: str) -> list[str]:
    """Morceaux audibles. Une phrase courte reste entière. Pas de plafond à deux mots."""
    propre = " ".join((texte or "").split())
    if not propre:
        return []
    if role_indication(propre) or indication_anglaise_courte(propre):
        return [propre]
    morceaux = []
    for part in propre.split(","):
        part = " ".join(part.split())
        if part and (role_indication(part) or indication_anglaise_courte(part)):
            morceaux.append(part)
    return morceaux


def _section_chantee(section: Section) -> bool:
    """Une section qui porte une voix. L'instrumental pur reste à part."""
    if getattr(section, "paroles", "") == "instrumental":
        return False
    if getattr(section, "paroles", "") in {"paroles", "vocalises"}:
        return True
    if list(getattr(section, "voix", None) or []):
        return True
    if list(getattr(section, "voix_citees", None) or []):
        return True
    if " ".join((getattr(section, "voix_libre", "") or "").split()):
        return True
    vocal = getattr(section, "vocal", "") or ""
    return bool(vocal) and vocal != "auto"


def repartir_balises(section: Section) -> tuple[list[str], list[str], list[str]]:
    """Ambiance du tag de section, balise de voix, et ce qu'on entend sans voix.

    L'intensité et l'atmosphère vont dans le tag de section. La façon de chanter
    va dans la balise de voix. Sans voix, l'interprétation devient la balise de
    ce qu'on entend. Rien d'audible n'est coupé au deuxième mot.
    """
    catalogue = structure_catalogue()
    tags_voix = catalogue["tags_voix"]
    tags_timbre = catalogue["tags_timbre"]
    tags_vocal = catalogue["tags_vocal"]
    tags_intensite = catalogue["tags_intensite"]
    ambiance: list[str] = []
    voix: list[str] = []
    entendu: list[str] = []
    chantee = _section_chantee(section)

    def poser_voix(mot: str) -> None:
        if chantee:
            _ajouter_mot(voix, mot)
        else:
            _ajouter_mot(entendu, mot)

    if chantee:
        for nom in section.voix:
            _ajouter_mot(voix, tags_voix.get(nom, tags_timbre.get(nom, nom)))
        for segment in _segments_indication(section.voix_libre):
            _ajouter_mot(voix, _mot_catalogue(segment))
        if section.vocal in tags_vocal:
            _ajouter_mot(voix, tags_vocal[section.vocal])
    if section.intensite in tags_intensite:
        _ajouter_mot(ambiance, tags_intensite[section.intensite])
    for segment in _segments_indication(section.ambiance):
        # L'ambiance reste dans le tag de section, même si le mot est aussi un timbre.
        _ajouter_mot(ambiance, _mot_catalogue(segment))
    for segment in _segments_indication(section.interpretation):
        mot = _mot_catalogue(segment)
        role = role_indication(segment)
        if not chantee:
            if role == "energie":
                _ajouter_mot(ambiance, mot)
            else:
                _ajouter_mot(entendu, mot)
            continue
        if role == "voix":
            poser_voix(mot)
        else:
            _ajouter_mot(ambiance, mot)
    return ambiance, voix, entendu


def crochet_section(section: Section) -> str:
    """Le tag de section : le nom, et l'ambiance audible s'il y en a."""
    ambiance, _voix, _entendu = repartir_balises(section)
    if ambiance:
        return f"[{section.nom}: {', '.join(ambiance)}]"
    return f"[{section.nom}]"


def construire_ligne_tags(structure) -> str:
    """Ex. « [Verse: Soft, Melancholic] / [Female Vocal, Whisper] ».

    La barre sépare le tag de section, la balise de voix, et ce qu'on entend
    quand la section n'a pas de voix. Dans les paroles, la voix passe à la ligne.
    """
    if not structure:
        return ""
    lignes = []
    for section in normaliser_structure(structure):
        ambiance, voix, entendu = repartir_balises(section)
        cites = [
            item
            for item in (getattr(section, "voix_citees", None) or [])
            if str(item).strip()
        ]
        if len(cites) >= 2:
            # Chaque personnage a sa balise dans la forme. On ne les fond pas ici.
            voix = []
        if not ambiance and not voix and not entendu:
            continue
        morceaux = [crochet_section(section)]
        if voix:
            morceaux.append(f"[{', '.join(voix)}]")
        if entendu:
            morceaux.append(f"[{', '.join(entendu)}]")
        lignes.append(" / ".join(morceaux))
    return "; ".join(lignes)


def decrire_voix(types: list[str], timbres: list[str]) -> str:
    """Format historique : « type : … ; timbre : … »."""
    elements = []
    if types:
        elements.append("type : " + ", ".join(types))
    if timbres:
        elements.append("timbre : " + ", ".join(timbres))
    return " ; ".join(elements)


def _est_alternance(repliques) -> bool:
    return (
        isinstance(repliques, dict)
        and str(repliques.get("mode") or "").strip() == "alterner"
        and set(repliques) <= {"mode", "lignes"}
    )


def _reglage_inattendu(repliques) -> bool:
    return isinstance(repliques, dict) and not _est_alternance(repliques)


def _nombre_relique(valeur) -> int:
    if valeur is None:
        return 2
    try:
        nombre = int(valeur)
    except (TypeError, ValueError):
        return 2
    if nombre < 1:
        return 2
    return nombre


def _mot_lignes(nombre: int) -> str:
    return "ligne" if nombre == 1 else "lignes"


def libelle_alternance(nombre: int) -> str:
    """Formule affichée. Une ligne devient « à chaque ligne »."""
    if int(nombre) == 1:
        return "à chaque ligne"
    return f"alternance toutes les {int(nombre)} {_mot_lignes(int(nombre))}"


def libelle_mode_repliques(repliques) -> str:
    """Nom du mode à l'écran. Un réglage inconnu ne reçoit pas de nom."""
    if repliques == "une voix":
        return "Une voix"
    if repliques == "ensemble":
        return "Un ensemble"
    if _est_alternance(repliques):
        return "Une alternance"
    if isinstance(repliques, list):
        return "Liste manuelle"
    return ""


def detail_somme_liste(repliques) -> tuple[int, str] | None:
    """Total et détail « 8 + 1 » d'une liste manuelle. None si elle est vide."""
    if not isinstance(repliques, list) or not repliques:
        return None
    nombres = []
    for item in repliques:
        if not isinstance(item, dict):
            continue
        if not str(item.get("voix") or "").strip():
            continue
        nombres.append(_nombre_relique(item.get("lignes", 2)))
    if not nombres:
        return None
    return sum(nombres), " + ".join(str(nombre) for nombre in nombres)


def aligner_lignes_liste(section) -> str:
    """Pose le total des répliques manuelles dans le nombre de lignes.

    Une alternance, ou une liste vide, ne change rien. La note est vide si le
    nombre était déjà le total.
    """
    if getattr(section, "paroles", "") == "instrumental":
        return ""
    somme = detail_somme_liste(getattr(section, "repliques", None))
    if somme is None:
        return ""
    total, detail = somme
    try:
        ancien = int(getattr(section, "lignes", 0) or 0)
    except (TypeError, ValueError):
        ancien = 0
    if ancien == total:
        return ""
    section.lignes = total
    mot = _mot_lignes(total)
    if ancien <= 0:
        return (
            f"Total des répliques : {total} {mot} ({detail}). "
            f"Le nombre de lignes était au choix, il passe à {total}."
        )
    return (
        f"Total des répliques : {total} {mot} ({detail}). "
        f"Le nombre de lignes passe de {ancien} à {total}."
    )


def ecart_lignes_liste(section) -> str:
    """Signale un écart déjà enregistré, sans modifier la section."""
    if getattr(section, "paroles", "") == "instrumental":
        return ""
    somme = detail_somme_liste(getattr(section, "repliques", None))
    if somme is None:
        return ""
    total, _detail = somme
    try:
        indique = int(getattr(section, "lignes", 0) or 0)
    except (TypeError, ValueError):
        indique = 0
    if indique == total:
        return ""
    mot = _mot_lignes(total)
    if indique <= 0:
        return f"écart : {total} {mot} dans les répliques, nombre au choix"
    return f"écart : {total} {mot} dans les répliques, {indique} indiquées"


def _index_voix(projet) -> dict:
    return {
        voix.cle: voix
        for voix in (getattr(projet, "voix", None) or [])
        if getattr(voix, "cle", "")
    }


def mot_pour_citation(cle: str, projet) -> str:
    """Balise ou nom de la carte. Une clé 1 ou 2 sans carte devient Voice N."""
    voix = _index_voix(projet).get(cle)
    if voix is not None:
        return mot_balise_voix(voix)
    if str(cle).strip() in {"1", "2"}:
        return f"Voice {str(cle).strip()}"
    return str(cle).strip()


def _mots_cites(section, projet) -> list[str]:
    mots = []
    for cle in section.voix_citees or []:
        mot = mot_pour_citation(cle, projet)
        if mot and mot not in mots:
            mots.append(mot)
    return mots


def section_porte_des_personnages(section, projet) -> bool:
    """Vrai si les paroles doivent porter un personnage, pas seulement un type."""
    if projet is None or getattr(section, "paroles", "") == "instrumental":
        return False
    repliques = section.repliques
    if isinstance(repliques, list) or _est_alternance(repliques):
        return True
    if str(repliques or "").strip() == "ensemble":
        return True
    for cle in section.voix_citees or []:
        voix = _index_voix(projet).get(cle)
        if voix is None:
            continue
        if " ".join(str(voix.balise or "").split()) or " ".join(str(voix.nom or "").split()):
            return True
    return False


def precision_repliques(section, projet) -> str:
    """Le personnage ou le décompte, ajouté à côté du total de la section."""
    if projet is None or not section_porte_des_personnages(section, projet):
        return ""
    if _reglage_inattendu(section.repliques):
        return ""
    repliques = section.repliques
    mots = _mots_cites(section, projet)
    if _est_alternance(repliques):
        nombre = _nombre_relique(repliques.get("lignes", 2))
        texte = libelle_alternance(nombre)
        if mots:
            return "personnages : " + ", ".join(mots) + "; " + texte
        return texte
    if isinstance(repliques, list):
        morceaux = []
        for item in repliques:
            if not isinstance(item, dict):
                continue
            cle = " ".join(str(item.get("voix") or "").split())
            if not cle:
                continue
            nombre = _nombre_relique(item.get("lignes", 2))
            morceaux.append(f"{mot_pour_citation(cle, projet)} ({nombre})")
        if morceaux:
            return "répliques : " + ", ".join(morceaux)
        return ""
    if str(repliques or "").strip() == "ensemble":
        if mots:
            return "personnages : " + ", ".join(mots) + "; répliques : ensemble"
        return "répliques : ensemble"
    if mots:
        return "personnages : " + ", ".join(mots)
    return ""


def _balise_pour(cle: str, projet) -> str:
    """Balise anglaise de la carte. Sans carte, Voice N ou la clé."""
    voix = _index_voix(projet).get(cle)
    if voix is not None:
        return balise_voix(voix)
    if str(cle).strip() in {"1", "2"}:
        return f"Voice {str(cle).strip()}"
    return str(cle).strip()


def _balises_citees(section, projet) -> list[str]:
    mots = []
    for cle in section.voix_citees or []:
        mot = _balise_pour(cle, projet)
        if mot and mot not in mots:
            mots.append(mot)
    return mots


def _facon_a_joindre(section, mot: str) -> str:
    """La façon de chanter de la section, sans y coller les autres chanteurs."""
    tag = structure_catalogue()["tags_vocal"].get(section.vocal or "", "")
    if not tag:
        return mot
    presents = {part.strip().casefold() for part in mot.split(",") if part.strip()}
    if tag.casefold() in presents:
        return mot
    return mot + ", " + tag


def _demande_harmonies(*textes: str) -> bool:
    """Vrai si l'utilisateur parle d'harmonies, même avec ses propres mots."""
    return "harmoni" in " ".join(textes).casefold()


def _demande_adlibs(texte: str) -> bool:
    bas = (texte or "").casefold()
    compact = bas.replace("-", "").replace(" ", "")
    return "ad-lib" in bas or "adlib" in compact


def _balise_ensemble(section, projet) -> str:
    """Une seule balise : les voix chantent ensemble, sans « & » ni doublon."""
    noms = _mots_cites(section, projet)
    if len(noms) < 2:
        return ""
    index = _index_voix(projet)
    personnes = []
    for cle in section.voix_citees or []:
        voix = index.get(cle)
        if voix is not None and voix not in personnes:
            personnes.append(voix)
    male = female = False
    for personne in personnes:
        tag = tag_anglais(getattr(personne, "qui", "") or "").casefold()
        if tag == "male vocal":
            male = True
        elif tag == "female vocal":
            female = True
    if len(noms) == 2 and len(personnes) == 2 and male and female:
        coeur = "Duet, Male and Female Vocals"
    elif (
        len(noms) == 2
        and len(personnes) == 2
        and all(
            tag_anglais(getattr(personne, "qui", "") or "").casefold() == "male vocal"
            for personne in personnes
        )
    ):
        coeur = "Duet, Male Vocals"
    elif (
        len(noms) == 2
        and len(personnes) == 2
        and all(
            tag_anglais(getattr(personne, "qui", "") or "").casefold() == "female vocal"
            for personne in personnes
        )
    ):
        coeur = "Duet, Female Vocals"
    else:
        prefixe = {2: "Duet", 3: "Trio"}.get(len(noms), "Ensemble")
        coeur = prefixe + ", " + ", ".join(noms)
    if _demande_harmonies(section.voix_libre or "", section.interpretation or ""):
        if "harmonized" not in coeur.casefold():
            coeur += ", Harmonized"
    return coeur


def _forme_alternance(section, projet) -> str:
    mots = [_facon_a_joindre(section, mot) for mot in _balises_citees(section, projet)]
    if not mots:
        return ""
    nombre = _nombre_relique(section.repliques.get("lignes", 2))
    mot_ligne = _mot_lignes(nombre)
    morceaux = [crochet_section(section), f"[{mots[0]}]", f"{nombre} {mot_ligne} chantées"]
    for mot in mots[1:]:
        morceaux.append(f"puis [{mot}]")
        morceaux.append(f"puis {nombre} {mot_ligne} chantées")
    fin = libelle_alternance(nombre)
    if nombre != 1:
        fin = fin[0].upper() + fin[1:]
    else:
        fin = "À chaque ligne"
    return ", ".join(morceaux) + f". {fin}."


def _forme_liste(section, repliques, projet) -> str:
    morceaux = [crochet_section(section)]
    premiere = True
    for item in repliques:
        if not isinstance(item, dict):
            continue
        cle = " ".join(str(item.get("voix") or "").split())
        if not cle:
            continue
        mot = _facon_a_joindre(section, _balise_pour(cle, projet))
        nombre = _nombre_relique(item.get("lignes", 2))
        if premiere:
            morceaux.append(f"[{mot}] ({nombre} {_mot_lignes(nombre)})")
            premiere = False
            continue
        morceaux.append(f"puis [{mot}] ({nombre} {_mot_lignes(nombre)})")
    if len(morceaux) == 1:
        return ""
    return ", ".join(morceaux)


def forme_balises_section(section, projet) -> str:
    """La forme des tags de voix de cette section. Vide si le format actuel suffit."""
    if projet is None or not section_porte_des_personnages(section, projet):
        return ""
    if _reglage_inattendu(section.repliques):
        return ""
    repliques = section.repliques
    if isinstance(repliques, list):
        return _forme_liste(section, repliques, projet)
    if _est_alternance(repliques):
        return _forme_alternance(section, projet)
    mots = [_facon_a_joindre(section, mot) for mot in _balises_citees(section, projet)]
    tete = crochet_section(section)
    if str(repliques or "").strip() == "ensemble":
        if len(mots) >= 2:
            balise = _balise_ensemble(section, projet)
            if balise:
                return f"{tete}, [{balise}]"
            return ""
        if len(mots) == 1:
            return f"{tete}, [{mots[0]}]. Une seule voix est citée."
        return ""
    if mots:
        return f"{tete}, [{mots[0]}]"
    return ""


PRINCIPE_VOIX_DANS_LA_BALISE = (
    "Chaque personnage porte sa balise sur sa propre ligne, avant chacune de ses "
    "répliques, la première comprise. "
    "Son nom s'il en a un, puis son type, toutes ses façons, ses timbres "
    "et ses techniques, en anglais, dans un seul crochet. "
    "Le tag de section porte le nom de la section et son ambiance : "
    "les mots anglais courts qui s'entendent, autant que l'ambiance en demande, "
    "sans remplissage. "
    "Une interprétation traduite reste : l'atmosphère et l'énergie rejoignent "
    "le tag de section, la façon de chanter rejoint la balise de voix. "
    "Une ligne vide sépare deux sections, et deux changements de voix. "
    "La balise de voix est suivie tout de suite de sa première ligne chantée, "
    "sans ligne vide. "
    "Les lignes chantées ne contiennent que ce qu'on entend. "
    "Si le nom du personnage est aussi un nom de section, le type de voix "
    "reste dans le même crochet, sur sa propre ligne."
)


def consigne_forme_voix(projet, sections=None) -> str:
    """La forme à écrire. Vide tant qu'aucune section ne porte de personnage."""
    vises = None
    if sections:
        vises = {cle_section(str(nom)) for nom in sections if cle_section(str(nom))}
    lignes = []
    a_decompte = False
    for section in getattr(projet, "structure", None) or []:
        if vises is not None and cle_section(section.nom) not in vises:
            continue
        forme = forme_balises_section(section, projet)
        if not forme:
            continue
        precision = precision_repliques(section, projet)
        if precision and precision not in forme:
            forme = f"{forme} — {precision}"
        lignes.append(forme)
        if isinstance(section.repliques, list) or _est_alternance(section.repliques):
            a_decompte = True
    if not lignes:
        return ""
    texte = "Forme des voix dans les paroles :\n" + "".join(f"- {ligne}\n" for ligne in lignes)
    texte += f"- {PRINCIPE_VOIX_DANS_LA_BALISE}\n"
    if a_decompte:
        texte += (
            "- Le nombre de lignes de la section est le total. "
            "Le décompte par voix s'ajoute : il dit qui chante combien de lignes.\n"
        )
    return texte


def consigne_indications_audibles(projet) -> str:
    """Voix libre, interprétation et indication de carte, hors des parenthèses."""
    if projet is None:
        return ""
    lignes = []
    for section in getattr(projet, "structure", None) or []:
        libre = " ".join((section.voix_libre or "").split())
        interpretation = " ".join((section.interpretation or "").split())
        if libre:
            lignes.append(f"{section.nom}, voix libre : {libre}")
        if interpretation:
            lignes.append(f"{section.nom}, interprétation : {interpretation}")
        if _demande_adlibs(libre) or _demande_adlibs(interpretation):
            lignes.append(
                f"{section.nom} : les ad-libs demandées s'écrivent entre parenthèses "
                "dans les paroles de cette section"
            )
    for personne in getattr(projet, "voix", None) or []:
        libre = " ".join((getattr(personne, "libre", "") or "").split())
        if not libre:
            continue
        nom = mot_balise_voix(personne)
        lignes.append(
            f"{nom}, indication libre : {libre}. "
            "Elle rejoint la balise de cette voix, traduite en anglais audible"
        )
    if not lignes:
        return ""
    return "Indications à faire entendre :\n" + "".join(f"- {ligne}.\n" for ligne in lignes)


def _contraste_de_section(section, projet) -> bool:
    personnes = [
        voix
        for cle in (section.voix_citees or [])
        if (voix := _index_voix(projet).get(cle)) is not None
    ]
    if len(personnes) < 2:
        return False
    quis = {" ".join(str(voix.qui or "").split()).casefold() for voix in personnes}
    quis.discard("")
    facons = {
        tuple(" ".join(str(item).split()).casefold() for item in (voix.facon or []))
        for voix in personnes
    }
    return len(quis) > 1 or len(facons) > 1


def relation_des_voix(projet) -> str:
    """La relation à nommer dans le style. Vide pour une seule voix."""
    if projet is None or getattr(projet, "instrumental", False):
        return ""
    if not getattr(projet, "voix", None):
        return ""
    morceaux = []
    contraste = False
    for section in projet.structure or []:
        if getattr(section, "paroles", "") == "instrumental":
            continue
        if not section_porte_des_personnages(section, projet):
            continue
        if _reglage_inattendu(section.repliques):
            continue
        repliques = section.repliques
        if _est_alternance(repliques):
            nombre = _nombre_relique(repliques.get("lignes", 2))
            morceaux.append(f"{section.nom} : {libelle_alternance(nombre)}")
        elif isinstance(repliques, list) and repliques:
            morceaux.append(f"{section.nom} : questions-réponses")
        elif str(repliques or "").strip() == "ensemble":
            morceaux.append(f"{section.nom} : ensemble")
        elif str(repliques or "").strip() == "une voix":
            morceaux.append(f"{section.nom} : une voix")
        if _contraste_de_section(section, projet):
            contraste = True
    if contraste:
        morceaux.append("contraste")
    return "; ".join(morceaux)


def _famille_section(nom: str) -> str:
    """Nom de rôle sans le numéro final : « Verse 2 » et « Verse » vont ensemble."""
    texte = " ".join((nom or "").split())
    morceaux = texte.split(" ")
    if len(morceaux) >= 2 and morceaux[-1].isdigit():
        morceaux.pop()
    return " ".join(morceaux).casefold()


def _pluriel_role(famille: str) -> str:
    if famille.endswith(("s", "x", "z", "ch", "sh")):
        return famille + "es"
    if len(famille) > 1 and famille.endswith("y") and famille[-2] not in "aeiou":
        return famille[:-1] + "ies"
    return famille + "s"


def _nombre_cites(section) -> int:
    vus = []
    for cle in getattr(section, "voix_citees", None) or []:
        propre = " ".join(str(cle).split())
        if propre and propre not in vus:
            vus.append(propre)
    return len(vus)


def _voix_distinctes_liste(repliques) -> list[str]:
    vues = []
    for item in repliques:
        if not isinstance(item, dict):
            continue
        cle = " ".join(str(item.get("voix") or "").split())
        if cle and cle not in vues:
            vues.append(cle)
    return vues


def _mode_deroule(section) -> str:
    """Mode anglais du réglage. Vide si le réglage ne dit pas qui chante."""
    repliques = section.repliques
    if _est_alternance(repliques):
        return "call-and-response"
    if isinstance(repliques, list) and repliques:
        voix = _voix_distinctes_liste(repliques)
        if len(voix) >= 2:
            return "call-and-response"
        if len(voix) == 1:
            return "solo"
        return ""
    if str(repliques or "").strip() == "ensemble":
        nombre = _nombre_cites(section)
        if nombre == 2:
            return "duet"
        if nombre == 3:
            return "trio"
        return "ensemble"
    if str(repliques or "").strip() == "une voix":
        return "solo"
    return ""


def _tag_deroule(groupe: dict) -> str:
    if groupe["nombre"] == 1:
        role = " ".join(str(groupe["nom"]).split()).casefold()
    else:
        role = _pluriel_role(groupe["famille"])
    return f"{groupe['mode']} {role}"


def deroule_des_voix(projet) -> str:
    """Tags anglais du déroulé réel. Vide quand le morceau n'a qu'une voix.

    Les sections de même rôle et de même mode se regroupent, dans l'ordre
    de leur première apparition. Un couplet d'un autre mode garde son tag.
    """
    if projet is None or getattr(projet, "instrumental", False):
        return ""
    if len(getattr(projet, "voix", None) or []) < 2:
        return ""
    groupes: list[dict] = []
    for section in getattr(projet, "structure", None) or []:
        if getattr(section, "paroles", "") == "instrumental":
            continue
        if _reglage_inattendu(section.repliques):
            continue
        mode = _mode_deroule(section)
        famille = _famille_section(getattr(section, "nom", ""))
        if not mode or not famille:
            continue
        groupe = None
        for candidat in groupes:
            if candidat["famille"] == famille and candidat["mode"] == mode:
                groupe = candidat
                break
        if groupe is None:
            groupes.append({
                "famille": famille,
                "mode": mode,
                "nombre": 1,
                "nom": section.nom,
            })
            continue
        groupe["nombre"] += 1
    if not groupes:
        return ""
    return ", ".join(_tag_deroule(groupe) for groupe in groupes)


def caracteriser_personnages(projet) -> str:
    """Chaque voix, en anglais, pour que le style Suno les sépare."""
    mots = []
    for personne in getattr(projet, "voix", None) or []:
        mot = balise_voix(personne)
        if mot and mot not in mots:
            mots.append(mot)
    if not mots:
        return ""
    return "voix à distinguer : " + " ; ".join(mots)


def decrire_personnages(projet) -> str:
    """Les cartes, puis le mode des sections qui n'est pas « une voix »."""
    voix = getattr(projet, "voix", None) or []
    if not voix:
        return ""
    mots = []
    for personne in voix:
        mot = mot_balise_voix(personne)
        notes = []
        qui = " ".join(str(personne.qui or "").split())
        if qui:
            notes.append(qui)
        if personne.facon:
            notes.append(", ".join(personne.facon))
        langue = " ".join(str(getattr(personne, "langue", "") or "").split())
        if langue:
            notes.append(f"langue {langue}")
        mots.append(f"{mot} ({'; '.join(notes)})" if notes else mot)
    texte = "personnages : " + ", ".join(mots)
    precisions = []
    for section in getattr(projet, "structure", None) or []:
        precision = precision_repliques(section, projet)
        if precision and not precision.startswith("personnages :"):
            precisions.append(f"{section.nom} : {precision}")
        elif precision.startswith("personnages :") and ";" in precision:
            precisions.append(f"{section.nom} : {precision.split(';', 1)[1].strip()}")
    if precisions:
        texte += "; " + " ; ".join(precisions)
    return texte


def decrire_liste(valeurs) -> str:
    return ", ".join(
        str(valeur).strip() for valeur in (valeurs or []) if str(valeur).strip()
    )


def decrire_tempo(bpm, tempo_min, tempo_max, fourchette: bool) -> str:
    if not bpm:
        return ""
    if fourchette and tempo_min and tempo_max:
        return f"{int(tempo_min)}-{int(tempo_max)} BPM"
    return f"{int(bpm)} BPM"


def decrire_tonalite(tonalite: str, libre: str, mode: str) -> str:
    """« Do mineur », ou la saisie libre si la tonalité est « Autre ».

    Comme dans l'ancienne application, le mode n'est pas ajouté à une tonalité libre.
    """
    if tonalite == tonalite_autre():
        return (libre or "").strip()
    if tonalite and tonalite != auto():
        description = tonalite
        if mode and mode != auto():
            description += " " + mode.lower()
        return description
    return ""


def construire_contexte_musical(voix, instruments, tempo, tonalite_desc, signature) -> str:
    parties = []
    if voix:
        parties.append(f"voix : {voix}")
    if instruments:
        parties.append(f"instruments : {instruments}")
    if tempo:
        parties.append(f"tempo : {tempo}")
    if tonalite_desc:
        parties.append(f"tonalité : {tonalite_desc}")
    if signature and signature != auto():
        parties.append(f"signature : {signature}")
    return "; ".join(parties)


def paroles_instrumentales(structure) -> str:
    sections = normaliser_structure(structure)
    return "\n".join(f"[{section.nom}]" for section in sections)


def contexte_du_projet(projet) -> str:
    voix = ""
    if not projet.instrumental:
        voix = decrire_voix(projet.voix_types, projet.voix_timbres)
        personnages = decrire_personnages(projet)
        if personnages:
            voix = f"{voix}; {personnages}" if voix else personnages
    return construire_contexte_musical(
        voix,
        decrire_liste(projet.instruments),
        decrire_tempo(
            projet.tempo_bpm,
            projet.tempo_min,
            projet.tempo_max,
            projet.utiliser_fourchette_tempo,
        ),
        decrire_tonalite(projet.tonalite, projet.tonalite_libre, projet.mode_musical),
        projet.signature_rythmique,
    )
