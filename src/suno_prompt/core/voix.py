"""Voix déclarées : migration à la lecture, et champs dérivés pour l'écran."""

from __future__ import annotations

import copy
import unicodedata

from .catalogues import timbres as catalogue_timbres
from .catalogues import voix_types
from .modeles import Projet, Section, VoixNommee

# Catégories du catalogue. Le geste Duo / Trio n'est pas une voix de plus.
_QUI = {"Registres / voix classiques", "Genres & âges"}
_FACON = {"Styles d'interprétation"}
_ENSEMBLE = {"Ensembles"}
_CHOEUR = "Choeur / Chorale"
_NUMEROS = {"Duo": ("1", "2"), "Trio": ("1", "2", "3")}


def _propre(valeur) -> str:
    return " ".join(str(valeur or "").split())


def _meme(gauche, droite) -> bool:
    return sorted(_propre(item).casefold() for item in gauche or []) == sorted(
        _propre(item).casefold() for item in droite or []
    )


def _classes() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    qui: dict[str, str] = {}
    facon: dict[str, str] = {}
    ensemble: dict[str, str] = {}
    for categorie, noms in voix_types().items():
        if categorie in _FACON:
            cible = facon
        elif categorie in _ENSEMBLE:
            cible = ensemble
        elif categorie in _QUI:
            cible = qui
        else:
            cible = qui
        for nom in noms or []:
            texte = _propre(nom)
            if texte:
                cible[texte.casefold()] = texte
    return qui, facon, ensemble


def cle_disponible(souhait: str, prises: set[str]) -> str:
    """Une clé unique. Le suffixe n'apparaît que si la clé est déjà prise."""
    base = _propre(souhait) or "voix"
    if base not in prises:
        return base
    numero = 2
    while f"{base}-{numero}" in prises:
        numero += 1
    return f"{base}-{numero}"


def normaliser_ensemble(valeur) -> list[str]:
    if isinstance(valeur, str):
        valeur = [valeur]
    if not isinstance(valeur, list):
        return []
    gestes = []
    for item in valeur:
        texte = _propre(item)
        if texte and texte not in gestes:
            gestes.append(texte)
    return gestes


def voix_depuis_liste(valeur) -> list[VoixNommee]:
    """Relit le bloc `voix`. Une clé déjà prise en reçoit une autre, une seule fois."""
    if not isinstance(valeur, list):
        return []
    prises: set[str] = set()
    voix: list[VoixNommee] = []
    for item in valeur:
        if not isinstance(item, (dict, VoixNommee)):
            continue
        personne = VoixNommee.depuis(item)
        souhait = personne.cle or personne.nom or personne.qui or "voix"
        if not personne.cle or personne.cle in prises:
            personne.cle = cle_disponible(souhait, prises)
        prises.add(personne.cle)
        voix.append(personne)
    return voix


def _prises(projet: Projet) -> set[str]:
    return {voix.cle for voix in projet.voix if voix.cle}


def _timbres_a_copier(projet: Projet) -> list[str]:
    if any(voix.timbres for voix in projet.voix):
        return deriver_timbres(projet)
    return [_propre(item) for item in projet.voix_timbres if _propre(item)]


def deriver_types(projet: Projet) -> list[str]:
    """Qui, façons, geste Duo ou Trio, chœur, puis les inconnues."""
    types: list[str] = []

    def ajouter(label: str) -> None:
        texte = _propre(label)
        if texte and texte.casefold() not in {item.casefold() for item in types}:
            types.append(texte)

    for voix in projet.voix:
        ajouter(voix.qui)
        for facon in voix.facon:
            ajouter(facon)
    for geste in projet.ensemble:
        ajouter(geste)
    if any(voix.effectif == "plusieurs" for voix in projet.voix):
        ajouter(_CHOEUR)
    for inconnu in projet.voix_hors:
        ajouter(inconnu)
    return types


def deriver_timbres(projet: Projet) -> list[str]:
    timbres: list[str] = []
    for voix in projet.voix:
        for timbre in voix.timbres:
            texte = _propre(timbre)
            if texte and texte.casefold() not in {item.casefold() for item in timbres}:
                timbres.append(texte)
    return timbres


def poser_champs_derives(projet: Projet, *, forcer: bool = False) -> None:
    """Recalcule les listes de l'écran. L'ordre déjà affiché reste s'il dit la même chose."""
    types = deriver_types(projet)
    if forcer or not _meme(types, projet.voix_types):
        projet.voix_types = types
    if not projet.voix:
        return
    timbres = deriver_timbres(projet)
    if forcer or not _meme(timbres, projet.voix_timbres):
        projet.voix_timbres = timbres


def _assurer_geste(projet: Projet, canon: str) -> None:
    if canon == _CHOEUR:
        if any(voix.effectif == "plusieurs" for voix in projet.voix):
            return
        prises = _prises(projet)
        projet.voix.append(
            VoixNommee(
                cle=cle_disponible("choeur", prises),
                effectif="plusieurs",
                timbres=_timbres_a_copier(projet),
            )
        )
        return
    if canon not in projet.ensemble:
        projet.ensemble.append(canon)
    if any(voix.qui for voix in projet.voix):
        return
    prises = _prises(projet)
    for numero in _NUMEROS.get(canon, ("1", "2")):
        if numero in prises:
            continue
        cle = cle_disponible(numero, prises)
        projet.voix.append(VoixNommee(cle=cle, timbres=_timbres_a_copier(projet)))
        prises.add(cle)


def _cles_du_geste(projet: Projet, canon: str) -> list[str]:
    if canon == _CHOEUR:
        return [voix.cle for voix in projet.voix if voix.effectif == "plusieurs" and voix.cle]
    numeros = _NUMEROS.get(canon, ())
    par_cle = {voix.cle: voix for voix in projet.voix}
    trouvees = [numero for numero in numeros if numero in par_cle]
    if trouvees:
        return trouvees
    avec_qui = [voix.cle for voix in projet.voix if voix.qui and voix.cle]
    if avec_qui:
        return avec_qui
    return [voix.cle for voix in projet.voix if voix.effectif != "plusieurs" and voix.cle]


def _cle_du_qui(projet: Projet, qui: str) -> str:
    for voix in projet.voix:
        if voix.qui.casefold() == qui.casefold() and voix.cle:
            return voix.cle
    return ""


def _repliques_precises(repliques) -> bool:
    return isinstance(repliques, (list, dict))


def poser_cites(section: Section, projet: Projet) -> None:
    """Relie une section ancienne aux voix déclarées. Une réplique précise reste."""
    if _repliques_precises(section.repliques):
        return
    qui, _facon, ensemble = _classes()
    cites: list[str] = []
    a_ensemble = False
    for label in section.voix or []:
        bas = _propre(label).casefold()
        if not bas:
            continue
        if bas in ensemble:
            a_ensemble = True
            canon = ensemble[bas]
            _assurer_geste(projet, canon)
            for cle in _cles_du_geste(projet, canon):
                if cle not in cites:
                    cites.append(cle)
        elif bas in qui:
            cle = _cle_du_qui(projet, qui[bas])
            if cle and cle not in cites:
                cites.append(cle)
    section.voix_citees = cites
    if a_ensemble or len(cites) > 1:
        section.repliques = "ensemble"
    else:
        section.repliques = "une voix"


def migrer_depuis_champs(projet: Projet) -> None:
    """Ancien fichier : les cases deviennent des voix. Rien si le modèle est déjà là."""
    if projet.voix or projet.ensemble or projet.voix_hors:
        return
    qui, facon, ensemble = _classes()
    quis: list[str] = []
    facons: list[str] = []
    gestes: list[str] = []
    hors: list[str] = []
    for label in projet.voix_types or []:
        texte = _propre(label)
        if not texte:
            continue
        bas = texte.casefold()
        if bas in qui:
            quis.append(qui[bas])
        elif bas in facon:
            facons.append(facon[bas])
        elif bas in ensemble:
            gestes.append(ensemble[bas])
        elif texte not in hors:
            hors.append(texte)
    timbres = [_propre(item) for item in projet.voix_timbres or [] if _propre(item)]
    prises: set[str] = set()
    for nom in quis:
        cle = cle_disponible(nom, prises)
        projet.voix.append(VoixNommee(cle=cle, qui=nom, timbres=list(timbres)))
        prises.add(cle)
    for geste in gestes:
        _assurer_geste(projet, geste)
    if facons:
        cibles = [voix for voix in projet.voix if voix.effectif != "plusieurs"] or list(projet.voix)
        if not cibles:
            cle = cle_disponible("voix", _prises(projet))
            projet.voix.append(VoixNommee(cle=cle, facon=list(facons), timbres=list(timbres)))
        else:
            for voix in cibles:
                for nom in facons:
                    if nom not in voix.facon:
                        voix.facon.append(nom)
                if not voix.timbres and timbres:
                    voix.timbres = list(timbres)
    projet.voix_hors = hors
    for section in projet.structure or []:
        poser_cites(section, projet)
    poser_champs_derives(projet, forcer=True)


def charger_bloc_voix(projet: Projet, data: dict) -> None:
    """Le bloc `voix` l'emporte. Les cases sont recalculées depuis le modèle."""
    projet.voix = voix_depuis_liste(data.get("voix"))
    projet.ensemble = normaliser_ensemble(data.get("ensemble"))
    hors = data.get("voix_hors") or []
    projet.voix_hors = [_propre(item) for item in hors if _propre(item)] if isinstance(hors, list) else []
    poser_champs_derives(projet, forcer=True)


def assurer_modele(projet: Projet) -> None:
    """Construit le modèle s'il manque. Ne recalcule pas un modèle déjà chargé."""
    if projet.voix or projet.ensemble or projet.voix_hors:
        return
    migrer_depuis_champs(projet)


def accorder(projet: Projet) -> None:
    """Si les cases ont changé sur un modèle déjà là, ne met à jour que cet écart."""
    if not (projet.voix or projet.ensemble or projet.voix_hors):
        migrer_depuis_champs(projet)
        return
    timbres_modele = deriver_timbres(projet) if projet.voix else list(projet.voix_timbres)
    if _meme(deriver_types(projet), projet.voix_types) and _meme(timbres_modele, projet.voix_timbres):
        return
    types = list(projet.voix_types)
    timbres = list(projet.voix_timbres)
    appliquer_delta(projet, types, timbres)
    if _meme(deriver_types(projet), types):
        projet.voix_types = types
    else:
        projet.voix_types = deriver_types(projet)
    if projet.voix and _meme(deriver_timbres(projet), timbres):
        projet.voix_timbres = timbres
    elif projet.voix:
        projet.voix_timbres = deriver_timbres(projet)
    else:
        projet.voix_timbres = timbres


def _retirer_label(projet: Projet, label: str, qui: dict, facon: dict, ensemble: dict) -> None:
    bas = _propre(label).casefold()
    if not bas:
        return
    if bas in ensemble and ensemble[bas] == _CHOEUR:
        gardees = []
        for voix in projet.voix:
            if voix.effectif != "plusieurs":
                gardees.append(voix)
            elif voix.nom:
                voix.effectif = ""
                gardees.append(voix)
        projet.voix = gardees
        return
    if bas in ensemble:
        canon = ensemble[bas]
        projet.ensemble = [geste for geste in projet.ensemble if geste.casefold() != canon.casefold()]
        if not any(voix.qui for voix in projet.voix):
            projet.voix = [voix for voix in projet.voix if not _anonyme_vide(voix)]
        return
    projet.voix_hors = [item for item in projet.voix_hors if item.casefold() != bas]
    gardees = []
    for voix in projet.voix:
        if voix.qui.casefold() == bas and bas in qui:
            if voix.nom or voix.facon or voix.libre or voix.balise or voix.techniques or voix.effets:
                voix.qui = ""
                gardees.append(voix)
            continue
        if bas in facon:
            voix.facon = [item for item in voix.facon if item.casefold() != bas]
        gardees.append(voix)
    projet.voix = gardees


def _anonyme_vide(voix: VoixNommee) -> bool:
    return not any(
        (
            voix.nom,
            voix.qui,
            voix.facon,
            voix.libre,
            voix.balise,
            voix.techniques,
            voix.effets,
            voix.effectif == "plusieurs",
        )
    )


def _ajouter_label(projet: Projet, label: str, qui: dict, facon: dict, ensemble: dict) -> None:
    texte = _propre(label)
    bas = texte.casefold()
    if not bas:
        return
    if bas in ensemble:
        _assurer_geste(projet, ensemble[bas])
        return
    if bas in qui:
        canon = qui[bas]
        if any(voix.qui.casefold() == bas for voix in projet.voix):
            return
        prises = _prises(projet)
        projet.voix.append(
            VoixNommee(cle=cle_disponible(canon, prises), qui=canon, timbres=_timbres_a_copier(projet))
        )
        return
    if bas in facon:
        canon = facon[bas]
        cibles = [voix for voix in projet.voix if voix.effectif != "plusieurs"] or list(projet.voix)
        if not cibles:
            projet.voix.append(
                VoixNommee(
                    cle=cle_disponible("voix", _prises(projet)),
                    facon=[canon],
                    timbres=_timbres_a_copier(projet),
                )
            )
            return
        for voix in cibles:
            if canon not in voix.facon:
                voix.facon.append(canon)
        return
    if texte not in projet.voix_hors:
        projet.voix_hors.append(texte)


def appliquer_delta(projet: Projet, types: list[str], timbres: list[str]) -> None:
    """Part du modèle actuel et n'ajoute ou retire que les cases qui ont bougé."""
    qui, facon, ensemble = _classes()
    actuels = deriver_types(projet)
    voulu = {_propre(item).casefold() for item in types}
    for label in actuels:
        if label.casefold() not in voulu:
            _retirer_label(projet, label, qui, facon, ensemble)
    presents = {label.casefold() for label in deriver_types(projet)}
    for label in types:
        if _propre(label).casefold() not in presents:
            _ajouter_label(projet, label, qui, facon, ensemble)
            presents = {item.casefold() for item in deriver_types(projet)}
    if projet.voix and not _meme(deriver_timbres(projet), timbres):
        copie = [_propre(item) for item in timbres if _propre(item)]
        for voix in projet.voix:
            voix.timbres = list(copie)


def capturer_memoire(projet: Projet) -> dict:
    return {
        "voix": [voix.vers_dict() for voix in projet.voix],
        "ensemble": list(projet.ensemble),
        "voix_hors": list(projet.voix_hors),
        "types": list(projet.voix_types),
        "timbres": list(projet.voix_timbres),
        "sections": [
            {
                "nom": section.nom,
                "voix": list(section.voix),
                "voix_citees": list(section.voix_citees),
                "repliques": copy.deepcopy(section.repliques)
                if isinstance(section.repliques, (list, dict))
                else section.repliques,
            }
            for section in projet.structure or []
        ],
    }


def _copier_repliques(valeur):
    if isinstance(valeur, (list, dict)):
        return copy.deepcopy(valeur)
    return valeur


def realigner_sections(projet: Projet, memoire: list[dict] | None) -> None:
    if not memoire:
        for section in projet.structure or []:
            if not section.voix_citees and not _repliques_precises(section.repliques):
                poser_cites(section, projet)
        return
    utilises: set[int] = set()
    for index, section in enumerate(projet.structure or []):
        base = None
        if (
            index < len(memoire)
            and memoire[index]["nom"] == section.nom
            and _meme(section.voix, memoire[index]["voix"])
        ):
            base = memoire[index]
            utilises.add(index)
        else:
            for numero, candidat in enumerate(memoire):
                if numero in utilises:
                    continue
                if candidat["nom"] == section.nom and _meme(section.voix, candidat["voix"]):
                    base = candidat
                    utilises.add(numero)
                    break
        if base is None:
            if not _repliques_precises(section.repliques):
                poser_cites(section, projet)
            continue
        precises = bool(base["voix_citees"]) or _repliques_precises(base["repliques"])
        if precises:
            section.voix = list(base["voix"])
            section.voix_citees = list(base["voix_citees"])
            section.repliques = _copier_repliques(base["repliques"])
        else:
            section.voix = list(base["voix"])
            poser_cites(section, projet)


def fusionner_affichage(projet: Projet, memoire: dict | None) -> None:
    """Garde le modèle chargé. Les cases ne changent que ce qu'elles ont vraiment modifié."""
    if not memoire:
        accorder(projet)
        realigner_sections(projet, None)
        return
    types = list(projet.voix_types)
    timbres = list(projet.voix_timbres)
    projet.voix = voix_depuis_liste(memoire.get("voix"))
    projet.ensemble = normaliser_ensemble(memoire.get("ensemble"))
    projet.voix_hors = [_propre(item) for item in memoire.get("voix_hors") or [] if _propre(item)]
    if not (_meme(types, memoire.get("types")) and _meme(timbres, memoire.get("timbres"))):
        appliquer_delta(projet, types, timbres)
        if _meme(deriver_types(projet), types):
            projet.voix_types = types
        else:
            projet.voix_types = deriver_types(projet)
        if projet.voix and _meme(deriver_timbres(projet), timbres):
            projet.voix_timbres = timbres
        elif projet.voix:
            projet.voix_timbres = deriver_timbres(projet)
        else:
            projet.voix_timbres = timbres
    else:
        projet.voix_types = types
        projet.voix_timbres = timbres
    realigner_sections(projet, memoire.get("sections") or [])


def _pli_cle(texte: str) -> str:
    brut = unicodedata.normalize("NFKD", _propre(texte).casefold())
    return "".join(caractere for caractere in brut if not unicodedata.combining(caractere))


def cle_est_choeur(texte: str) -> bool:
    """La clé « choeur » est réservée à la voix de groupe."""
    return _pli_cle(texte) == "choeur"


def categories_qui() -> dict:
    """Registres, genres et âges, et toute catégorie future qui n'est pas une façon."""
    return {
        nom: list(valeurs or [])
        for nom, valeurs in voix_types().items()
        if nom not in _FACON and nom not in _ENSEMBLE
    }


def categories_facon() -> dict:
    return {
        nom: list(valeurs or [])
        for nom, valeurs in voix_types().items()
        if nom in _FACON
    }


def categories_timbres() -> dict:
    return {nom: list(valeurs or []) for nom, valeurs in catalogue_timbres().items()}


def _tables_tags() -> tuple[dict[str, str], dict[str, str]]:
    """Libellé français vers le tag anglais, et la forme canonique de chaque tag."""
    from .catalogues import structure_catalogue

    francais: dict[str, str] = {}
    anglais: dict[str, str] = {}
    catalogue = structure_catalogue()
    for cle in ("tags_voix", "tags_vocal", "tags_timbre", "tags_intensite"):
        for nom, tag in (catalogue.get(cle) or {}).items():
            mot = _propre(tag)
            if not mot:
                continue
            francais[_propre(nom).casefold()] = mot
            anglais[mot.casefold()] = mot
    return francais, anglais


def tag_anglais(libelle: str) -> str:
    """Tag Suno d'un libellé du catalogue. Vide si le mot n'y est pas."""
    propre = _propre(libelle)
    if not propre:
        return ""
    francais, anglais = _tables_tags()
    if propre.casefold() in francais:
        return francais[propre.casefold()]
    return anglais.get(propre.casefold(), "")


def traduire_mot_francais(libelle: str) -> str:
    """Tag anglais d'un libellé français. Un mot déjà anglais reste tel quel."""
    propre = _propre(libelle)
    if not propre:
        return ""
    francais, _anglais = _tables_tags()
    traduit = francais.get(propre.casefold(), "")
    if traduit and traduit.casefold() != propre.casefold():
        return traduit
    return ""


def _est_voice_n(mot: str) -> bool:
    propre = _propre(mot)
    if propre == "Voice":
        return True
    return propre.startswith("Voice ") and propre[6:].isdigit()


def _court_anglais(texte: str) -> bool:
    """Technique ou effet déjà court, sans accent et sans mot français courant."""
    mots = _propre(texte).split()
    if not mots or len(mots) > 4:
        return False
    courants = {"de", "du", "des", "la", "le", "les", "et", "ou", "une", "un", "voix"}
    for mot in mots:
        if any(ord(caractere) > 127 for caractere in mot):
            return False
        if mot.casefold() in courants:
            return False
    return True


def traits_anglais(voix: VoixNommee) -> list[str]:
    """Type, toutes les façons, timbres, techniques, effets et indication libre.

    Rien n'est inventé. Une façon du catalogue est traduite, pas seulement la première.
    L'indication libre rejoint la balise quand elle est déjà un anglais court.
    """
    liste: list[str] = []
    vus: set[str] = set()

    def prendre(libelle: str, libre: bool = False) -> None:
        propre = _propre(libelle)
        if not propre:
            return
        traduit = tag_anglais(propre)
        if traduit:
            mot = traduit
        elif libre and _court_anglais(propre):
            mot = propre
        else:
            return
        cle = mot.casefold()
        if cle in vus:
            return
        vus.add(cle)
        liste.append(mot)

    prendre(voix.qui)
    for facon in voix.facon or []:
        prendre(facon)
    for timbre in voix.timbres or []:
        prendre(timbre)
    for technique in voix.techniques or []:
        prendre(technique, libre=True)
    for effet in voix.effets or []:
        prendre(effet, libre=True)
    prendre(voix.libre, libre=True)
    return liste


def identite_balise(voix: VoixNommee) -> str:
    """Nom ou balise qui distingue le personnage.

    Un mot du catalogue part dans les traits. Voice N ne reste que si la carte
    n'a aucun trait.
    """
    traits = {item.casefold() for item in traits_anglais(voix)}
    for candidat in (_propre(voix.balise), _propre(voix.nom)):
        if not candidat or _est_voice_n(candidat):
            continue
        if tag_anglais(candidat):
            continue
        return candidat
    if voix.effectif == "plusieurs" and "choir" not in traits:
        return "Choir"
    if traits:
        return ""
    return mot_balise_voix(voix)


def balise_voix(voix: VoixNommee) -> str:
    """Un seul crochet, en anglais : nom, type, façons, timbres, techniques, effets."""
    mots: list[str] = []
    vus: set[str] = set()
    identite = identite_balise(voix)
    if identite:
        mots.append(identite)
        vus.add(identite.casefold())
    for trait in traits_anglais(voix):
        if trait.casefold() in vus:
            continue
        vus.add(trait.casefold())
        mots.append(trait)
    if mots:
        return ", ".join(mots)
    return mot_balise_voix(voix)


def mot_balise_voix(voix: VoixNommee) -> str:
    """Mot court du tag : balise, sinon nom, sinon Choir ou Voice N.

    Voice N prend le numéro de la clé 1 ou 2, sinon celui de la carte.
    Aucun nom de personnage n'est inventé.
    """
    balise = _propre(voix.balise)
    if balise:
        return balise
    nom = _propre(voix.nom)
    if nom:
        return nom
    if voix.effectif == "plusieurs":
        return "Choir"
    cle = _propre(voix.cle)
    if cle in {"1", "2"}:
        return f"Voice {cle}"
    try:
        numero = int(getattr(voix, "numero_affiche", 0) or 0)
    except (TypeError, ValueError):
        numero = 0
    if numero:
        return f"Voice {numero}"
    return "Voice"


def libelle_voix(voix: VoixNommee, numero: int = 0) -> str:
    """Nom, sinon qui, sinon « Voix N ». Le chœur sans nom reste « Voix de groupe »."""
    if voix.effectif == "plusieurs":
        return _propre(voix.nom) or _propre(voix.qui) or "Voix de groupe"
    if _propre(voix.nom):
        return _propre(voix.nom)
    if _propre(voix.qui):
        return _propre(voix.qui)
    if numero:
        return f"Voix {numero}"
    return "Voix"


def ajuster_ensemble(ensemble: list[str], voix: list[VoixNommee]) -> list[str]:
    """Garde Duo ou Trio seulement s'ils décrivent encore le nombre de solistes.

    On n'en invente pas. Une valeur inconnue reste. Le chœur n'est pas un soliste.
    """
    solistes = [personne for personne in voix if personne.effectif != "plusieurs"]
    nombre = len(solistes)
    garde: list[str] = []
    for geste in ensemble or []:
        texte = _propre(geste)
        if not texte:
            continue
        bas = texte.casefold()
        if bas == "duo":
            if nombre == 2 and texte not in garde:
                garde.append(texte)
            continue
        if bas == "trio":
            if nombre == 3 and texte not in garde:
                garde.append(texte)
            continue
        if texte not in garde:
            garde.append(texte)
    return garde


def labels_depuis_citations(
    voix: list[VoixNommee],
    citees: list[str],
    ensemble: list[str],
) -> list[str]:
    """Qui et façons des voix cochées, le chœur cité, et le geste s'il s'applique."""
    labels: list[str] = []

    def ajouter(label: str) -> None:
        texte = _propre(label)
        if texte and texte.casefold() not in {item.casefold() for item in labels}:
            labels.append(texte)

    presentes = {_propre(cle) for cle in citees or [] if _propre(cle)}
    for personne in voix:
        if personne.cle not in presentes:
            continue
        ajouter(personne.qui)
        for facon in personne.facon:
            ajouter(facon)
        if personne.effectif == "plusieurs":
            ajouter(_CHOEUR)
    projet = Projet(voix=list(voix), ensemble=list(ensemble or []))
    for geste in ensemble or []:
        cles = _cles_du_geste(projet, _propre(geste))
        if cles and all(cle in presentes for cle in cles):
            ajouter(geste)
    return labels


def orphelines_initiales(
    section: Section,
    voix: list[VoixNommee],
    ensemble: list[str],
) -> list[str]:
    """Façons déjà écrites qu'aucune voix cochée n'explique encore."""
    expliquees = {
        label.casefold()
        for label in labels_depuis_citations(voix, section.voix_citees, ensemble)
    }
    reste: list[str] = []
    for label in section.voix or []:
        texte = _propre(label)
        if texte and texte.casefold() not in expliquees and texte not in reste:
            reste.append(texte)
    return reste


def voix_de_section(
    voix: list[VoixNommee],
    citees: list[str],
    ensemble: list[str],
    orphelines: list[str],
) -> list[str]:
    """Les voix cochées, plus les façons orphelines, sans en retirer."""
    labels = labels_depuis_citations(voix, citees, ensemble)
    connus = {label.casefold() for label in labels}
    for label in orphelines or []:
        texte = _propre(label)
        if texte and texte.casefold() not in connus:
            labels.append(texte)
            connus.add(texte.casefold())
    return labels


def cles_dans_repliques(repliques) -> list[str]:
    trouvees: list[str] = []
    if isinstance(repliques, list):
        for item in repliques:
            if isinstance(item, dict):
                cle = _propre(item.get("voix"))
                if cle and cle not in trouvees:
                    trouvees.append(cle)
    elif isinstance(repliques, dict):
        cle = _propre(repliques.get("voix"))
        if cle:
            trouvees.append(cle)
    return trouvees


def nettoyer_repliques(repliques, absentes: set[str]):
    """Retire d'une liste précise les entrées qui citent une clé partie.

    Un dictionnaire (alternance, par exemple) n'est pas réécrit.
    """
    if not absentes or not isinstance(repliques, list):
        return repliques
    return [
        item
        for item in repliques
        if not (isinstance(item, dict) and _propre(item.get("voix")) in absentes)
    ]


def repliques_automatiques(repliques, citees: list[str], voix: list[VoixNommee], ensemble: list[str]):
    """« une voix » ou « ensemble ». Une réplique précise n'est pas convertie."""
    if isinstance(repliques, (list, dict)):
        return repliques
    texte = _propre(repliques) or "une voix"
    if texte not in {"une voix", "ensemble"}:
        return repliques
    presentes = {_propre(cle) for cle in citees or [] if _propre(cle)}
    if len(presentes) > 1:
        return "ensemble"
    for personne in voix:
        if personne.cle in presentes and personne.effectif == "plusieurs":
            return "ensemble"
    projet = Projet(voix=list(voix), ensemble=list(ensemble or []))
    for geste in ensemble or []:
        cles = _cles_du_geste(projet, _propre(geste))
        if cles and all(cle in presentes for cle in cles):
            return "ensemble"
    return "une voix"
