"""Voix nommées dans une proposition : nettoyage, fusion, lignes. Aucun appel."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from .catalogues import effets, techniques, voix_types
from .langues import langue_section_enregistree, lire_langue_voix, mode_langue_section, texte_langues
from .modeles import Section, VoixNommee
from .structure import aligner_lignes_liste, libelle_alternance
from .texte import cle_section
from .voix import (
    ajuster_ensemble,
    categories_facon,
    categories_qui,
    categories_timbres,
    cle_disponible,
    cle_est_choeur,
    libelle_voix,
    nettoyer_repliques,
    poser_champs_derives,
    repliques_automatiques,
)

_MAX_LIGNES = 80
_CHOEUR = "Choeur / Chorale"


def _propre(valeur) -> str:
    return " ".join(str(valeur or "").split())


def _pli(valeur) -> str:
    return _propre(valeur).casefold()


def _placeholder(valeur) -> bool:
    return _propre(valeur) in {"…", "..."}


def _entier(valeur) -> int | None:
    if isinstance(valeur, bool) or valeur is None:
        return None
    if isinstance(valeur, int):
        return valeur
    texte = _propre(valeur)
    if texte.isdigit():
        return int(texte)
    return None


def _plat(categories: dict) -> dict[str, str]:
    plat: dict[str, str] = {}
    for valeurs in categories.values():
        for valeur in valeurs or []:
            texte = _propre(valeur)
            if texte:
                plat[_pli(texte)] = texte
    return plat


def _aligner_texte(valeur, plat: dict[str, str]) -> str:
    texte = _propre(valeur)
    if not texte or _placeholder(texte):
        return ""
    return plat.get(_pli(texte), texte)


def _aligner_liste(valeur, plat: dict[str, str]) -> list[str]:
    if isinstance(valeur, str):
        valeur = [valeur]
    if not isinstance(valeur, list):
        return []
    resultat: list[str] = []
    vus: set[str] = set()
    for item in valeur:
        texte = _aligner_texte(item, plat)
        if texte and _pli(texte) not in vus:
            vus.add(_pli(texte))
            resultat.append(texte)
    return resultat


def _hors_de(valeurs, plat: dict[str, str]) -> list[str]:
    return [valeur for valeur in valeurs or [] if _propre(valeur) and _pli(valeur) not in plat]


def _base_nom(nom: str) -> str:
    return re.sub(r"\s+\d+$", "", cle_section(nom))


def _nom_de(item) -> str:
    if isinstance(item, Section):
        return _propre(item.nom)
    if isinstance(item, dict):
        return _propre(item.get("nom"))
    return _propre(item)


def _est_alterner(repliques) -> bool:
    return (
        isinstance(repliques, dict)
        and _propre(repliques.get("mode")) == "alterner"
        and set(repliques) <= {"mode", "lignes"}
    )


def _precis(repliques) -> bool:
    return isinstance(repliques, (list, dict)) and bool(repliques)


def repliques_identiques(gauche, droite) -> bool:
    return copy.deepcopy(gauche) == copy.deepcopy(droite)


def _noms(valeur) -> list[str]:
    if isinstance(valeur, str):
        valeur = [valeur]
    if not isinstance(valeur, list):
        return []
    noms: list[str] = []
    vus: set[str] = set()
    for item in valeur:
        texte = _propre(item)
        if not texte or _placeholder(texte) or _pli(texte) in vus:
            continue
        vus.add(_pli(texte))
        noms.append(texte)
    return noms


def assainir_repliques(valeur) -> tuple[object, bool]:
    """Forme acceptée, et vrai si la proposition fixe vraiment les répliques.

    Une liste vide, un texte inconnu, ou un dictionnaire inattendu ne s'écrivent pas.
    """
    if isinstance(valeur, dict):
        if _est_alterner(valeur):
            nombre = _entier(valeur.get("lignes"))
            if nombre is None or not 1 <= nombre <= _MAX_LIGNES:
                return "une voix", False
            return {"mode": "alterner", "lignes": nombre}, True
        return copy.deepcopy(valeur), False
    if isinstance(valeur, list):
        propre = []
        for item in valeur:
            if not isinstance(item, dict):
                continue
            voix = _propre(item.get("voix"))
            nombre = _entier(item.get("lignes"))
            if not voix or _placeholder(voix) or nombre is None or not 1 <= nombre <= _MAX_LIGNES:
                continue
            propre.append({"voix": voix, "lignes": nombre})
        if not propre:
            return "une voix", False
        return propre, True
    texte = _propre(valeur)
    if texte in {"une voix", "ensemble"}:
        return texte, True
    return "une voix", False


def annoter_section(item, section: dict) -> dict:
    """Ajoute les drapeaux de proposition. Ils ne vivent que dans ce dictionnaire."""
    resultat = dict(section)
    for cle in (
        "cite",
        "personnages",
        "cite_indique",
        "repliques_indique",
        "citations_non_reliees",
        "langue_mode",
    ):
        resultat.pop(cle, None)
    if isinstance(item, dict) and "cite_indique" in item and "repliques_indique" in item:
        resultat["cite_indique"] = bool(item.get("cite_indique"))
        resultat["repliques_indique"] = bool(item.get("repliques_indique"))
        brut = item.get("citations_non_reliees") or []
        resultat["citations_non_reliees"] = _noms(brut) if isinstance(brut, list) else []
        resultat["langue_mode"] = mode_langue_section(item)
        if resultat["langue_mode"] == "poser":
            resultat["langue"] = langue_section_enregistree(item.get("langue"))
        elif resultat["langue_mode"] in {"principale", "garder", "inutilisable"}:
            resultat["langue"] = ""
        return resultat
    if isinstance(item, dict) and "cite" in item:
        cites = _noms(item.get("cite"))
        indique = True
    elif isinstance(item, dict) and "voix_citees" in item:
        cites = _noms(item.get("voix_citees"))
        indique = True
    else:
        cites = []
        indique = False
    if isinstance(item, dict) and "repliques" in item:
        repliques, repliques_indique = assainir_repliques(item.get("repliques"))
    else:
        repliques, repliques_indique = "une voix", False
    resultat["voix_citees"] = cites
    resultat["cite_indique"] = indique
    resultat["repliques"] = repliques
    resultat["repliques_indique"] = repliques_indique
    resultat["citations_non_reliees"] = []
    resultat["langue_mode"] = mode_langue_section(item)
    if resultat["langue_mode"] == "poser":
        source = item.get("langue") if isinstance(item, dict) else getattr(item, "langue", "")
        resultat["langue"] = langue_section_enregistree(source)
    else:
        resultat["langue"] = ""
    return resultat


def assainir_personnages(valeur) -> list[dict]:
    """Cartes proposées, sans clé. Deux noms vides restent deux voix."""
    if not isinstance(valeur, list):
        return []
    qui = _plat(categories_qui())
    facon = _plat(categories_facon())
    timbres = _plat(categories_timbres())
    techniques_plat = _plat(techniques())
    effets_plat = _plat(effets())
    resultat: list[dict] = []
    noms_vus: set[str] = set()
    for item in valeur:
        if not isinstance(item, dict):
            continue
        nom = _aligner_texte(item.get("nom"), {})
        if nom and _pli(nom) in noms_vus:
            continue
        if nom:
            noms_vus.add(_pli(nom))
        balise = _propre(item.get("balise"))
        if _placeholder(balise):
            balise = ""
        qui_texte = ""
        brut_qui = item.get("qui")
        if isinstance(brut_qui, list):
            brut_qui = next((partie for partie in brut_qui if _propre(partie)), "")
        qui_texte = _aligner_texte(brut_qui, qui)
        facons = _aligner_liste(item.get("facon"), facon)
        timbre = _aligner_liste(item.get("timbres"), timbres)
        techniques_liste = _aligner_liste(item.get("techniques"), techniques_plat)
        effets_liste = _aligner_liste(item.get("effets"), effets_plat)
        carte = {
            "nom": nom,
            "balise": balise,
            "qui": qui_texte,
            "facon": facons,
            "timbres": timbre,
            "techniques": techniques_liste,
            "effets": effets_liste,
        }
        if item.get("langue_mode") in {"garder", "section", "poser", "inutilisable"}:
            mode = str(item.get("langue_mode"))
            carte["langue_mode"] = mode
            if mode == "poser":
                carte["langue"] = _propre(item.get("langue"))
                ecartees = item.get("langues_ecartees") or []
                if isinstance(ecartees, list):
                    propres = [_propre(nom) for nom in ecartees if _propre(nom)]
                    if propres:
                        carte["langues_ecartees"] = propres
            elif mode == "section":
                carte["langue"] = ""
            elif mode == "inutilisable" or item.get("langue_inutilisable"):
                carte["langue_inutilisable"] = True
        elif "langue" in item:
            mode, langue, ecartees = lire_langue_voix(item.get("langue"))
            carte["langue_mode"] = mode
            if mode == "poser":
                carte["langue"] = langue
                if ecartees:
                    carte["langues_ecartees"] = ecartees
            elif mode == "section":
                carte["langue"] = ""
            elif mode == "inutilisable":
                carte["langue_inutilisable"] = True
        if _pli(item.get("effectif")) == "plusieurs":
            carte["effectif"] = "plusieurs"
        if not any(
            (
                nom,
                balise,
                qui_texte,
                facons,
                timbre,
                techniques_liste,
                effets_liste,
                carte.get("effectif"),
                carte.get("langue"),
                carte.get("langue_mode") in {"poser", "section", "inutilisable"},
            )
        ):
            continue
        resultat.append(carte)
    return resultat


def _ensemble_plat() -> dict[str, str]:
    brut = voix_types().get("Ensembles") or []
    return {_pli(item): _propre(item) for item in brut if _propre(item)}


def apparier(actuelles, proposees) -> dict[int, int]:
    """Index proposé → index actuel. D'abord la clé et le rang, puis le nom sans numéro."""
    noms_actuels = [_nom_de(item) for item in actuelles or []]
    noms_proposes = [_nom_de(item) for item in proposees or []]
    files: dict[str, list[int]] = {}
    for index, nom in enumerate(noms_actuels):
        files.setdefault(cle_section(nom), []).append(index)
    paires: dict[int, int | None] = {}
    pris: set[int] = set()
    for index, nom in enumerate(noms_proposes):
        choisi = next((item for item in files.get(cle_section(nom), []) if item not in pris), None)
        if choisi is not None:
            pris.add(choisi)
        paires[index] = choisi
    files_base: dict[str, list[int]] = {}
    for index, nom in enumerate(noms_actuels):
        if index in pris:
            continue
        files_base.setdefault(_base_nom(nom), []).append(index)
    for index, nom in enumerate(noms_proposes):
        if paires[index] is not None:
            continue
        choisi = next((item for item in files_base.get(_base_nom(nom), []) if item not in pris), None)
        if choisi is not None:
            pris.add(choisi)
            paires[index] = choisi
    return {index: actuel for index, actuel in paires.items() if actuel is not None}


def _indice(item, cle: str, defaut):
    if isinstance(item, dict):
        return item.get(cle, defaut)
    return getattr(item, cle, defaut)


def _flag(item, cle: str) -> bool:
    return bool(item.get(cle)) if isinstance(item, dict) else False


def _section_copiee(item) -> Section:
    if isinstance(item, Section):
        return Section.depuis(item.vers_dict())
    return Section.depuis(item)


def _langue_fusionnee(item, actuel) -> str:
    """Vide ou absente : la langue déjà choisie reste. « Langue principale » l'efface."""
    mode = mode_langue_section(item)
    if mode == "principale":
        return ""
    if mode == "poser":
        if isinstance(item, dict):
            return langue_section_enregistree(item.get("langue"))
        return langue_section_enregistree(getattr(item, "langue", ""))
    if actuel is None:
        return ""
    return str(getattr(actuel, "langue", "") or "")


def _citees_valides(item, projet) -> list[str]:
    if projet is None:
        return []
    citees, _notes = _citer_noms(_noms(_indice(item, "voix_citees", [])), projet)
    return citees


def _repliques_valides(actuelles, item, projet):
    propose = _indice(item, "repliques", "une voix")
    if isinstance(propose, list) and projet is not None:
        traductions = {}
        for jeton in _tokens_repliques(propose):
            etat, cle = resoudre_jeton(jeton, projet.voix)
            if etat == "unique":
                traductions[_pli(jeton)] = cle
        propose = _traduire_repliques(propose, traductions)
        if not propose:
            return copy.deepcopy(actuelles)
    if _remplacer_repliques(actuelles, propose):
        return copy.deepcopy(propose)
    return copy.deepcopy(actuelles)


def sections_fusionnees(
    actuelles,
    proposees,
    *,
    conserver_citations: bool = False,
    projet=None,
) -> list[Section]:
    """Apparie les sections. Une section nouvelle part sans citation.

    conserver_citations : la ligne Structure ne touche pas les citations.
    Sinon, la proposition ne les remplace que si elle les fixe et qu'elles sont valides.
    """
    actuelles = list(actuelles or [])
    proposees = list(proposees or [])
    paires = apparier(actuelles, proposees)
    resultat: list[Section] = []
    for index, item in enumerate(proposees):
        section = _section_copiee(item)
        actuel = actuelles[paires[index]] if index in paires else None
        if actuel is None:
            if conserver_citations or not _flag(item, "cite_indique"):
                section.voix_citees = []
            else:
                section.voix_citees = _citees_valides(item, projet)
            if conserver_citations or not _flag(item, "repliques_indique"):
                section.repliques = "une voix"
            else:
                section.repliques = _repliques_valides("une voix", item, projet)
            section.langue = _langue_fusionnee(item, None)
            resultat.append(section)
            continue
        if conserver_citations or not _flag(item, "cite_indique"):
            section.voix_citees = list(actuel.voix_citees)
        else:
            valides = _citees_valides(item, projet)
            section.voix_citees = valides or list(actuel.voix_citees)
        if conserver_citations or not _flag(item, "repliques_indique"):
            section.repliques = copy.deepcopy(actuel.repliques)
        else:
            section.repliques = _repliques_valides(actuel.repliques, item, projet)
        section.langue = _langue_fusionnee(item, actuel)
        resultat.append(section)
    return resultat


def _remplacer_repliques(actuelles, proposees) -> bool:
    """Une liste précise, une alternance, ou un dictionnaire inattendu ne s'aplatit pas."""
    if isinstance(actuelles, dict) and not _est_alterner(actuelles):
        return False
    if isinstance(proposees, dict) and not _est_alterner(proposees):
        return False
    if isinstance(actuelles, list) and not isinstance(proposees, (list, dict)):
        return False
    if _est_alterner(actuelles) and not isinstance(proposees, (list, dict)):
        return False
    if isinstance(proposees, list) and not proposees:
        return False
    return True


def _nom_cle(cle: str, projet=None) -> str:
    for voix in getattr(projet, "voix", None) or []:
        if voix.cle == cle:
            return libelle_voix(voix)
    return cle


def decrire_repliques(repliques, projet=None) -> str:
    """Même formule que le bilan et les prompts."""
    if repliques == "ensemble":
        return "ensemble"
    if _est_alterner(repliques):
        nombre = int(repliques.get("lignes") or 2)
        return libelle_alternance(nombre)
    if isinstance(repliques, list) and repliques:
        morceaux = []
        for item in repliques:
            if not isinstance(item, dict):
                continue
            cle = _propre(item.get("voix"))
            if not cle:
                continue
            nombre = int(item.get("lignes") or 2)
            morceaux.append(f"{_nom_cle(cle, projet)} ({nombre})")
        if morceaux:
            return "répliques : " + ", ".join(morceaux)
    if isinstance(repliques, dict):
        return "réglage de répliques conservé"
    return "une voix"


def detail_retrait(section, projet=None) -> str:
    """Précision d'une section retirée qui emporte des citations ou des répliques précises."""
    citees = list(getattr(section, "voix_citees", None) or [])
    repliques = getattr(section, "repliques", "une voix")
    if not citees and not _precis(repliques):
        return ""
    morceaux = []
    if citees:
        morceaux.append("citations " + ", ".join(_nom_cle(cle, projet) for cle in citees))
    if _precis(repliques):
        morceaux.append(decrire_repliques(repliques, projet))
    return " (" + ", ".join(morceaux) + ")"


def noms_citations_gardees(actuelles, proposees) -> list[str]:
    """Sections appariées dont la proposition ne refixe ni les citations ni les répliques."""
    paires = apparier(actuelles, proposees)
    noms = []
    for index, actuel_index in paires.items():
        item = proposees[index]
        actuel = actuelles[actuel_index]
        if _flag(item, "cite_indique") or _flag(item, "repliques_indique"):
            continue
        if list(actuel.voix_citees) or _precis(actuel.repliques):
            noms.append(_nom_de(item) or actuel.nom)
    return noms


def _pris(projet) -> set[str]:
    return {voix.cle for voix in projet.voix if voix.cle}


def _une_groupe(projet) -> bool:
    return any(voix.effectif == "plusieurs" for voix in projet.voix)


def _souhait(carte: dict) -> str:
    return _propre(carte.get("nom")) or _propre(carte.get("qui")) or "voix"


def _priorite(carte: dict) -> int:
    if carte.get("effectif") == "plusieurs":
        return 0
    if _propre(carte.get("nom")):
        return 1
    if _propre(carte.get("qui")):
        return 2
    return 3


def ajouter_une(projet, carte: dict) -> VoixNommee | None:
    """Crée une carte. La clé suit l'ordre de l'onglet Voix. Aucun Duo ni Trio inventé."""
    if carte.get("effectif") == "plusieurs":
        if _une_groupe(projet):
            return None
        cle = cle_disponible("choeur", _pris(projet))
    else:
        souhait = _souhait(carte)
        prises = _pris(projet)
        if cle_est_choeur(souhait):
            prises = set(prises)
            prises.add(souhait)
            prises.add("choeur")
        cle = cle_disponible(souhait, prises)
    voix = VoixNommee(
        cle=cle,
        nom=_propre(carte.get("nom")),
        balise=_propre(carte.get("balise")),
        qui=_propre(carte.get("qui")),
        facon=list(carte.get("facon") or []),
        timbres=list(carte.get("timbres") or []),
        techniques=list(carte.get("techniques") or []),
        effets=list(carte.get("effets") or []),
        effectif="plusieurs" if carte.get("effectif") == "plusieurs" else "",
        langue=texte_langues(carte.get("langue") or "") if carte.get("langue_mode") == "poser" else "",
    )
    projet.voix.append(voix)
    projet.ensemble = ajuster_ensemble(projet.ensemble, projet.voix)
    return voix


def ajouter_personnages(projet, personnages: list[dict]) -> list[VoixNommee]:
    crees = []
    for carte in sorted(enumerate(personnages or []), key=lambda paire: (_priorite(paire[1]), paire[0])):
        voix = ajouter_une(projet, carte[1])
        if voix is not None:
            crees.append(voix)
    if projet.voix:
        poser_champs_derives(projet, forcer=True)
    return crees


def _modification(carte: dict, voix: list[VoixNommee]) -> VoixNommee | None:
    nom = _propre(carte.get("nom"))
    if not nom:
        return None
    trouvees = [personne for personne in voix if _pli(personne.nom) == _pli(nom)]
    if len(trouvees) == 1:
        return trouvees[0]
    return None


def _correspond_carte(jeton: str, carte: dict) -> bool:
    cible = _pli(jeton)
    if not cible:
        return False
    return cible in {_pli(carte.get("nom")), _pli(carte.get("balise"))} - {""}


def resoudre_jeton(jeton: str, voix: list[VoixNommee]) -> tuple[str, str]:
    """« unique » et la clé, « ambigu », ou « aucune ». Nom, balise ou clé, sans la casse."""
    cible = _pli(jeton)
    if not cible:
        return "aucune", ""
    trouvees = []
    for personne in voix:
        candidats = {_pli(personne.nom), _pli(personne.balise), _pli(personne.cle)} - {""}
        if cible in candidats and personne.cle not in {item.cle for item in trouvees}:
            trouvees.append(personne)
    if len(trouvees) == 1:
        return "unique", trouvees[0].cle
    if len(trouvees) > 1:
        return "ambigu", ""
    return "aucune", ""


def classer_jeton(jeton: str, voix: list[VoixNommee], personnages: list[dict]) -> tuple[str, str]:
    etat, cle = resoudre_jeton(jeton, voix)
    nouveaux = [
        carte
        for carte in personnages or []
        if _correspond_carte(jeton, carte) and _modification(carte, voix) is None
    ]
    if etat == "unique" and nouveaux:
        return "ambigu", ""
    if etat == "unique":
        return "unique", cle
    if etat == "ambigu" or len(nouveaux) > 1:
        return "ambigu", ""
    if len(nouveaux) == 1:
        return "attente", jeton
    return "aucune", ""


def _libelle_carte(carte: dict, numero: int) -> str:
    if carte.get("effectif") == "plusieurs":
        return _propre(carte.get("nom")) or _propre(carte.get("qui")) or "Voix de groupe"
    if _propre(carte.get("nom")):
        return _propre(carte.get("nom"))
    if _propre(carte.get("qui")):
        return _propre(carte.get("qui"))
    return f"Voix {numero}" if numero else "Voix"


def _details_carte(carte: dict) -> str:
    morceaux = []
    if _propre(carte.get("qui")):
        morceaux.append(_propre(carte.get("qui")))
    if carte.get("facon"):
        morceaux.append(", ".join(carte["facon"]))
    if carte.get("timbres"):
        morceaux.append(", ".join(carte["timbres"]))
    if carte.get("techniques"):
        morceaux.append(", ".join(carte["techniques"]))
    if carte.get("effets"):
        morceaux.append(", ".join(carte["effets"]))
    if carte.get("langue_mode") == "poser" and carte.get("langue"):
        morceaux.append(f"langue {carte['langue']}")
    elif carte.get("langue_mode") == "section":
        morceaux.append("langue de la section")
    ecartees = list(carte.get("langues_ecartees") or [])
    if ecartees:
        morceaux.append(", ".join(f"{nom} non appliquée" for nom in ecartees))
    return ", ".join(morceaux)


def _mention(noms: list[str]) -> str:
    from .parametres_ia import formater_mention_hors

    return formater_mention_hors(noms)


def _hors_carte(carte: dict) -> list[str]:
    hors = []
    if carte.get("qui"):
        hors.extend(_hors_de([carte["qui"]], _plat(categories_qui())))
    hors.extend(_hors_de(carte.get("facon"), _plat(categories_facon())))
    hors.extend(_hors_de(carte.get("timbres"), _plat(categories_timbres())))
    hors.extend(_hors_de(carte.get("techniques"), _plat(techniques())))
    hors.extend(_hors_de(carte.get("effets"), _plat(effets())))
    return hors


@dataclass
class RapportPrefill:
    notes: list[str] = field(default_factory=list)
    voix_ajoutees: list = field(default_factory=list)


def _soloistes(projet) -> list[VoixNommee]:
    return [voix for voix in projet.voix if voix.effectif != "plusieurs"]


def _classer_types(types: list[str]) -> tuple[list[str], list[str], list[str]]:
    qui_plat = _plat(categories_qui())
    facon_plat = _plat(categories_facon())
    ensemble = _ensemble_plat()
    qui: list[str] = []
    facon: list[str] = []
    hors: list[str] = []
    for item in types or []:
        texte = _propre(item)
        if not texte:
            continue
        bas = _pli(texte)
        if bas in qui_plat and qui_plat[bas] not in qui:
            qui.append(qui_plat[bas])
        elif bas in facon_plat and facon_plat[bas] not in facon:
            facon.append(facon_plat[bas])
        elif bas in ensemble:
            continue
        elif texte not in hors:
            hors.append(texte)
    return qui, facon, hors


def ligne_types_soliste(projet, propre: dict):
    """Une seule carte soliste : la ligne dit ce qui change sur cette carte."""
    from .assistant import Changement

    if len(_soloistes(projet)) != 1 or propre.get("personnages"):
        return None
    voix = _soloistes(projet)[0]
    nouveau: dict = {"cle": voix.cle}
    ancien_morceaux = []
    nouveau_morceaux = []
    if "voix_types" in propre:
        qui, facon, hors = _classer_types(list(propre.get("voix_types") or []))
        if len(qui) > 1:
            return None
        if len(qui) == 1 and _pli(qui[0]) != _pli(voix.qui):
            nouveau["qui"] = qui[0]
            if voix.qui:
                ancien_morceaux.append(voix.qui)
            nouveau_morceaux.append(qui[0])
        if facon and [_pli(item) for item in facon] != [_pli(item) for item in voix.facon]:
            nouveau["facon"] = facon
            if voix.facon:
                ancien_morceaux.append(", ".join(voix.facon))
            nouveau_morceaux.append(", ".join(facon))
        if hors:
            nouveau["hors"] = hors
    if "voix_timbres" in propre:
        timbres = [ _propre(item) for item in (propre.get("voix_timbres") or []) if _propre(item)]
        if timbres and [_pli(item) for item in timbres] != [_pli(item) for item in voix.timbres]:
            nouveau["timbres"] = timbres
            if voix.timbres:
                ancien_morceaux.append(", ".join(voix.timbres))
            nouveau_morceaux.append(", ".join(timbres))
    if len(nouveau) == 1:
        return None
    libelle = libelle_voix(voix) + " : " + ", ".join(ancien_morceaux or ["vide"])
    libelle += " → " + ", ".join(nouveau_morceaux)
    if nouveau.get("hors"):
        libelle += _mention(nouveau["hors"])
    return Changement("voix_modifiee", {"cle": voix.cle}, nouveau, libelle)


def lignes_personnages(projet, personnages: list[dict]):
    from .assistant import Changement

    lignes = []
    numero = len(_soloistes(projet))
    groupe_emis = _une_groupe(projet)
    classes = []
    for index, carte in enumerate(personnages or []):
        classes.append((_priorite(carte), index, carte))
    for _priorite_carte, _index, carte in sorted(classes):
        existante = _modification(carte, projet.voix)
        if existante is not None:
            changement = _ligne_modification(existante, carte)
            if changement is not None:
                lignes.append(changement)
            continue
        if carte.get("effectif") == "plusieurs":
            if groupe_emis:
                continue
            groupe_emis = True
        if carte.get("effectif") != "plusieurs":
            numero += 1
            libelle_nom = _libelle_carte(carte, numero)
        else:
            libelle_nom = _libelle_carte(carte, 0)
        details = _details_carte(carte)
        texte = f"Voix ajoutée : {libelle_nom}"
        if details:
            texte += " — " + details
        hors = _hors_carte(carte)
        if hors:
            texte += _mention(hors)
        lignes.append(Changement("voix_ajoutee", None, dict(carte), texte))
    return lignes


def _ligne_modification(voix: VoixNommee, carte: dict):
    from .assistant import Changement

    nouveau: dict = {"cle": voix.cle}
    ancien = []
    apres = []
    if _propre(carte.get("qui")) and _pli(carte.get("qui")) != _pli(voix.qui):
        nouveau["qui"] = _propre(carte.get("qui"))
        ancien.append(voix.qui or "vide")
        apres.append(nouveau["qui"])
    if carte.get("facon") and [_pli(item) for item in carte["facon"]] != [_pli(item) for item in voix.facon]:
        nouveau["facon"] = list(carte["facon"])
        ancien.append(", ".join(voix.facon) if voix.facon else "vide")
        apres.append(", ".join(nouveau["facon"]))
    if carte.get("timbres") and [_pli(item) for item in carte["timbres"]] != [_pli(item) for item in voix.timbres]:
        nouveau["timbres"] = list(carte["timbres"])
        ancien.append(", ".join(voix.timbres) if voix.timbres else "vide")
        apres.append(", ".join(nouveau["timbres"]))
    if carte.get("techniques") and [_pli(item) for item in carte["techniques"]] != [
        _pli(item) for item in voix.techniques
    ]:
        nouveau["techniques"] = list(carte["techniques"])
        ancien.append(", ".join(voix.techniques) if voix.techniques else "vide")
        apres.append(", ".join(nouveau["techniques"]))
    if carte.get("effets") and [_pli(item) for item in carte["effets"]] != [_pli(item) for item in voix.effets]:
        nouveau["effets"] = list(carte["effets"])
        ancien.append(", ".join(voix.effets) if voix.effets else "vide")
        apres.append(", ".join(nouveau["effets"]))
    mode = carte.get("langue_mode")
    ecartees = list(carte.get("langues_ecartees") or [])
    if mode == "poser":
        langue = texte_langues(carte.get("langue") or "")
        actuelle = texte_langues(getattr(voix, "langue", "") or "")
        if langue and langue.casefold() != actuelle.casefold():
            nouveau["langue"] = langue
            ancien.append(f"langue {actuelle}" if actuelle else "langue de la section")
            apres.append(f"langue {langue}")
        elif langue and ecartees:
            nouveau["langue"] = langue
    elif mode == "section" and str(getattr(voix, "langue", "") or "").strip():
        nouveau["langue"] = ""
        ancien.append(f"langue {texte_langues(voix.langue) or voix.langue}")
        apres.append("langue de la section")
    if carte.get("langue_inutilisable") and len(nouveau) == 1 and not ecartees:
        return Changement(
            "voix_modifiee",
            voix.vers_dict(),
            {"cle": voix.cle},
            f"{libelle_voix(voix)} : langue non appliquée",
        )
    if len(nouveau) == 1 and not (ecartees and mode == "poser"):
        return None
    if not ancien and ecartees and mode == "poser":
        texte = (
            f"{libelle_voix(voix)} : langue {texte_langues(carte.get('langue') or '')} ("
            + ", ".join(f"{nom} non appliquée" for nom in ecartees)
            + ")"
        )
        return Changement("voix_modifiee", voix.vers_dict(), nouveau, texte)
    texte = f"{libelle_voix(voix)} : {', '.join(ancien)} → {', '.join(apres)}"
    if ecartees:
        texte += " (" + ", ".join(f"{nom} non appliquée" for nom in ecartees) + ")"
    hors = _hors_carte(
        {
            cle: nouveau.get(cle, carte.get(cle))
            for cle in ("qui", "facon", "timbres", "techniques", "effets")
        }
    )
    if hors:
        texte += _mention(hors)
    return Changement("voix_modifiee", voix.vers_dict(), nouveau, texte)


def _tokens_repliques(repliques) -> list[str]:
    if not isinstance(repliques, list):
        return []
    return [_propre(item.get("voix")) for item in repliques if isinstance(item, dict) and _propre(item.get("voix"))]


def _traduire_repliques(repliques, traductions: dict[str, str]):
    if not isinstance(repliques, list):
        return copy.deepcopy(repliques)
    resultat = []
    for item in repliques:
        if not isinstance(item, dict):
            continue
        jeton = _propre(item.get("voix"))
        cle = traductions.get(_pli(jeton), "")
        if not cle:
            continue
        resultat.append({"voix": cle, "lignes": int(item.get("lignes") or 2)})
    return resultat


def _paroles_de(section, item) -> str:
    if isinstance(item, dict) and _propre(item.get("paroles")):
        return _propre(item.get("paroles"))
    if section is not None:
        return _propre(getattr(section, "paroles", ""))
    return ""


def _section_chantee(section, item) -> bool:
    """Une section instrumentale ne reçoit pas de voix déduites."""
    return _paroles_de(section, item) != "instrumental"


def _cles_voix(projet, *, groupe: bool | None = None) -> list[str]:
    if projet is None:
        return []
    cles: list[str] = []
    for voix in getattr(projet, "voix", None) or []:
        if groupe is True and getattr(voix, "effectif", "") != "plusieurs":
            continue
        if groupe is False and getattr(voix, "effectif", "") == "plusieurs":
            continue
        cle = _propre(getattr(voix, "cle", ""))
        if cle and cle not in cles:
            cles.append(cle)
    return cles


def _voix_impliquees(repliques, projet) -> list[str]:
    """Voix à cocher quand la proposition ne cite personne.

    En ensemble : la voix de groupe, ou toutes les voix s'il y en a au moins
    deux et pas de groupe. Une seule voix solo ne suffit pas.
    En alternance : toutes les voix du projet, dans leur ordre.
    """
    if repliques == "ensemble":
        groupes = _cles_voix(projet, groupe=True)
        if groupes:
            return groupes
        toutes = _cles_voix(projet)
        if len(toutes) >= 2:
            return toutes
        return []
    if _est_alterner(repliques):
        return _cles_voix(projet)
    return []


def _voix_a_completer(actuelles, item, projet, section=None) -> list[str]:
    if list(actuelles or []):
        return []
    if not isinstance(item, dict) or not _flag(item, "repliques_indique"):
        return []
    if not _section_chantee(section, item):
        return []
    if _flag(item, "cite_indique") and _noms(item.get("voix_citees")):
        return []
    return _voix_impliquees(item.get("repliques"), projet)


def preparer_citation(section_actuelle, item, projet, personnages: list[dict]) -> dict | None:
    """Ce que la ligne de la section peut changer, sans rien aplatir en silence."""
    if not _flag(item, "cite_indique") and not _flag(item, "repliques_indique"):
        return None
    notes: list[str] = []
    citees: list[str] = []
    attente: list[str] = []
    if _flag(item, "cite_indique"):
        for jeton in _noms(item.get("voix_citees")):
            etat, cle = classer_jeton(jeton, projet.voix, personnages)
            if etat == "unique" and cle not in citees:
                citees.append(cle)
            elif etat == "attente" and jeton not in attente:
                attente.append(jeton)
            elif etat == "ambigu":
                notes.append(f"citation ambiguë : {jeton}")
            else:
                notes.append(f"citation non reliée : {jeton}")
    else:
        citees = list(section_actuelle.voix_citees)
    poser_citees = bool(
        _flag(item, "cite_indique")
        and (citees != list(section_actuelle.voix_citees) or attente)
    )
    if not citees and not attente:
        poser_citees = False
        impliquees = _voix_a_completer(
            section_actuelle.voix_citees, item, projet, section_actuelle
        )
        if impliquees:
            citees = list(impliquees)
            poser_citees = True

    poser_repliques = False
    repliques_ecrites = None
    repliques_affichees = None
    if _flag(item, "repliques_indique"):
        propose = item.get("repliques")
        decision = _decision_repliques(section_actuelle, propose, citees, attente, projet, personnages, notes)
        poser_repliques = decision["poser"]
        repliques_ecrites = decision["ecrites"]
        repliques_affichees = decision["affichees"]
        notes.extend(decision["notes"])

    if not poser_citees and not poser_repliques and not notes:
        return None
    return {
        "nom": _nom_de(item) or section_actuelle.nom,
        "citees": citees,
        "attente": attente,
        "poser_citees": poser_citees,
        "poser_repliques": poser_repliques,
        "repliques": repliques_ecrites,
        "repliques_affichees": repliques_affichees,
        "notes": notes,
        "anciennes_citees": list(section_actuelle.voix_citees),
        "anciennes_repliques": copy.deepcopy(section_actuelle.repliques),
        "repliques_indique": bool(_flag(item, "repliques_indique")),
    }


def _decision_repliques(section, propose, citees, attente, projet, personnages, notes_deja) -> dict:
    """N'écrit pas une liste vide. Nomme les voix retirées. Montre l'avant et l'après."""
    del notes_deja
    actuelles = section.repliques
    if isinstance(actuelles, dict) and not _est_alterner(actuelles):
        return {"poser": False, "ecrites": None, "affichees": None, "notes": ["réglage de répliques conservé"]}
    if isinstance(propose, dict) and not _est_alterner(propose):
        return {"poser": False, "ecrites": None, "affichees": None, "notes": []}
    if isinstance(propose, list):
        traductions = {}
        inconnues = []
        ambigues = []
        for jeton in _tokens_repliques(propose):
            etat, cle = classer_jeton(jeton, projet.voix, personnages)
            if etat == "unique":
                traductions[_pli(jeton)] = cle
            elif etat == "attente":
                traductions[_pli(jeton)] = jeton
            elif etat == "ambigu":
                ambigues.append(jeton)
            else:
                inconnues.append(jeton)
        traduites = _traduire_repliques(propose, traductions)
        if not traduites:
            return {
                "poser": False,
                "ecrites": None,
                "affichees": None,
                "notes": ["liste de répliques non appliquée : toutes les voix sont inconnues"],
            }
        notes = []
        if inconnues or ambigues:
            notes.append("voix retirées de la liste : " + ", ".join(inconnues + ambigues))
        if isinstance(actuelles, list) or _est_alterner(actuelles):
            if repliques_identiques(actuelles, traduites):
                return {"poser": False, "ecrites": None, "affichees": None, "notes": notes}
        return {"poser": True, "ecrites": traduites, "affichees": traduites, "notes": notes}
    if isinstance(actuelles, list) or _est_alterner(actuelles):
        return {
            "poser": False,
            "ecrites": None,
            "affichees": None,
            "notes": ["répliques précises conservées"],
        }
    if _est_alterner(propose):
        if repliques_identiques(actuelles, propose):
            return {"poser": False, "ecrites": None, "affichees": None, "notes": []}
        return {"poser": True, "ecrites": copy.deepcopy(propose), "affichees": copy.deepcopy(propose), "notes": []}
    if propose in {"une voix", "ensemble"} and propose != (actuelles if isinstance(actuelles, str) else None):
        return {"poser": True, "ecrites": propose, "affichees": propose, "notes": []}
    return {"poser": False, "ecrites": None, "affichees": None, "notes": []}


def _liste_reduite(repliques, anciennes: list[str], nouvelles: list[str]):
    if not isinstance(repliques, list):
        return repliques
    retirees = {cle for cle in anciennes if cle not in nouvelles}
    nettoyee = nettoyer_repliques(repliques, retirees)
    return nettoyee


def completer_reduction(spec: dict, section) -> None:
    """Une citation qui retire une voix d'une liste montre la liste avant et après."""
    if not spec.get("poser_citees") or spec.get("poser_repliques"):
        return
    actuelles = section.repliques
    if not isinstance(actuelles, list):
        return
    nouvelles = list(spec["citees"])
    reduite = _liste_reduite(actuelles, spec["anciennes_citees"], nouvelles)
    if not isinstance(reduite, list):
        return
    if not reduite:
        spec["notes"].append("liste de répliques non appliquée : la liste deviendrait vide")
        return
    if reduite == actuelles:
        return
    spec["poser_repliques"] = True
    spec["repliques"] = reduite
    spec["repliques_affichees"] = reduite
    retirees = [cle for cle in spec["anciennes_citees"] if cle not in nouvelles]
    if retirees:
        spec["notes"].append("voix retirées de la liste : " + ", ".join(retirees))


def libelle_citation(spec: dict, projet=None) -> str:
    morceaux = [spec["nom"] + " :"]
    if spec.get("poser_citees"):
        avant = ", ".join(_nom_cle(cle, projet) for cle in spec["anciennes_citees"]) or "vide"
        apres_cles = [_nom_cle(cle, projet) for cle in spec["citees"]]
        apres_cles.extend(spec.get("attente") or [])
        apres = ", ".join(apres_cles) or "vide"
        morceaux.append(f"citations {avant} → {apres}")
    if spec.get("poser_repliques"):
        morceaux.append(
            decrire_repliques(spec["anciennes_repliques"], projet)
            + " → "
            + decrire_repliques(spec.get("repliques_affichees"), projet)
        )
    if spec.get("notes"):
        morceaux.append("; ".join(spec["notes"]))
    if len(morceaux) == 1:
        return morceaux[0]
    return morceaux[0] + " " + " — ".join(morceaux[1:])


def appliquer_spec_citation(projet, spec: dict, rapport=None) -> None:
    """Écrit les clés résolues. Une voix ajoutée non cochée n'est pas citée."""
    paires = apparier(projet.structure, [{"nom": nom} for nom in spec.get("noms") or []])
    index = paires.get(spec.get("index"))
    if index is None:
        _compter(rapport, len(spec.get("citees") or []) + len(spec.get("attente") or []))
        return
    section = projet.structure[index]
    citees = list(spec.get("citees") or [])
    echouees = 0
    for jeton in spec.get("attente") or []:
        etat, cle = resoudre_jeton(jeton, projet.voix)
        if etat == "unique" and cle not in citees:
            citees.append(cle)
        else:
            echouees += 1
    if spec.get("poser_citees") and (citees or not echouees):
        section.voix_citees = citees
    if spec.get("poser_repliques"):
        repliques = copy.deepcopy(spec.get("repliques"))
        if isinstance(repliques, list):
            traduites = []
            for item in repliques:
                jeton = _propre(item.get("voix"))
                etat, cle = resoudre_jeton(jeton, projet.voix)
                if etat == "unique":
                    traduites.append({"voix": cle, "lignes": int(item.get("lignes") or 2)})
                elif any(voix.cle == jeton for voix in projet.voix):
                    traduites.append({"voix": jeton, "lignes": int(item.get("lignes") or 2)})
                else:
                    echouees += 1
            if traduites:
                section.repliques = traduites
        else:
            section.repliques = repliques
    elif (
        spec.get("poser_citees")
        and not spec.get("repliques_indique")
        and not isinstance(section.repliques, (list, dict))
    ):
        mode = repliques_automatiques(
            section.repliques,
            list(section.voix_citees or []),
            list(getattr(projet, "voix", None) or []),
            list(getattr(projet, "ensemble", None) or []),
        )
        if mode != section.repliques:
            section.repliques = mode
    if spec.get("poser_repliques") and isinstance(section.repliques, list):
        aligner_lignes_liste(section)
    _compter(rapport, echouees)


def _compter(rapport, nombre: int) -> None:
    if rapport is not None and nombre:
        rapport.citations_non_appliquees += nombre


def appliquer_voix_ajoutee(projet, carte: dict) -> None:
    ajouter_une(projet, carte)
    if projet.voix:
        poser_champs_derives(projet, forcer=True)


def appliquer_voix_modifiee(projet, nouveau: dict) -> None:
    for voix in projet.voix:
        if voix.cle != nouveau.get("cle"):
            continue
        if _propre(nouveau.get("qui")):
            voix.qui = _propre(nouveau.get("qui"))
        if nouveau.get("facon"):
            voix.facon = list(nouveau["facon"])
        if nouveau.get("timbres"):
            voix.timbres = list(nouveau["timbres"])
        if nouveau.get("techniques"):
            voix.techniques = list(nouveau["techniques"])
        if nouveau.get("effets"):
            voix.effets = list(nouveau["effets"])
        if "langue" in nouveau:
            voix.langue = texte_langues(nouveau.get("langue") or "")
        break
    for valeur in nouveau.get("hors") or []:
        texte = _propre(valeur)
        if texte and texte not in projet.voix_hors:
            projet.voix_hors.append(texte)
    if projet.voix:
        poser_champs_derives(projet, forcer=True)


def _qui_unique(label: str, projet) -> str:
    canon = _plat(categories_qui()).get(_pli(label), "")
    if not canon:
        return ""
    trouvees = [voix.cle for voix in projet.voix if _pli(voix.qui) == _pli(canon) and voix.cle]
    if len(trouvees) == 1:
        return trouvees[0]
    return ""


def lier_sections_prefill(projet, sections: list[Section], items: list[dict], rapport=None) -> None:
    """Relie une section neuve seulement quand une seule carte correspond."""
    if projet.instrumental:
        return
    for section, item in zip(sections, items):
        if not isinstance(item, dict):
            item = {}
        if _flag(item, "cite_indique"):
            citees, notes = _citer_noms(item.get("voix_citees") or [], projet)
            section.voix_citees = citees
            if rapport is not None:
                rapport.notes.extend(notes)
            if not _flag(item, "repliques_indique") and not isinstance(section.repliques, (list, dict)):
                section.repliques = repliques_automatiques(
                    section.repliques,
                    list(section.voix_citees or []),
                    list(projet.voix or []),
                    list(getattr(projet, "ensemble", None) or []),
                )
        elif not section.voix_citees and not _precis(section.repliques):
            citees, mode = _lien_catalogue(section, projet)
            if citees:
                section.voix_citees = citees
                if mode and not _flag(item, "repliques_indique"):
                    section.repliques = mode
        if _flag(item, "repliques_indique"):
            propose = item.get("repliques")
            if isinstance(propose, list):
                traductions = {}
                for jeton in _tokens_repliques(propose):
                    etat, cle = resoudre_jeton(jeton, projet.voix)
                    if etat == "unique":
                        traductions[_pli(jeton)] = cle
                traduites = _traduire_repliques(propose, traductions)
                if traduites and not (isinstance(section.repliques, dict) and not _est_alterner(section.repliques)):
                    section.repliques = traduites
                elif rapport is not None:
                    rapport.notes.append(
                        f"{section.nom} : liste de répliques non appliquée : toutes les voix sont inconnues"
                    )
            elif _remplacer_repliques(section.repliques, propose):
                section.repliques = copy.deepcopy(propose)
        if _flag(item, "repliques_indique") and isinstance(section.repliques, list):
            aligner_lignes_liste(section)
        if not section.voix_citees:
            impliquees = _voix_a_completer(section.voix_citees, item, projet, section)
            if impliquees:
                section.voix_citees = impliquees


def _citer_noms(noms, projet) -> tuple[list[str], list[str]]:
    citees = []
    notes = []
    for jeton in _noms(noms):
        etat, cle = resoudre_jeton(jeton, projet.voix)
        if etat == "unique" and cle not in citees:
            citees.append(cle)
        elif etat == "ambigu":
            notes.append(f"citation ambiguë : {jeton}")
        else:
            notes.append(f"citation non reliée : {jeton}")
    return citees, notes


def _lien_catalogue(section: Section, projet) -> tuple[list[str], str]:
    """Qui, chœur ou geste, seulement s'il n'y a qu'une lecture."""
    if not projet.voix:
        return [], ""
    ensemble = _ensemble_plat()
    citees: list[str] = []
    mode = ""
    for label in section.voix or []:
        texte = _propre(label)
        if not texte:
            continue
        geste = ensemble.get(_pli(texte), "")
        if geste == _CHOEUR:
            groupes = [voix.cle for voix in projet.voix if voix.effectif == "plusieurs" and voix.cle]
            if len(groupes) != 1:
                return [], ""
            if groupes[0] not in citees:
                citees.append(groupes[0])
            mode = "ensemble"
            continue
        if geste in {"Duo", "Trio"}:
            numeros = ("1", "2") if geste == "Duo" else ("1", "2", "3")
            cles = {voix.cle for voix in projet.voix}
            if not all(numero in cles for numero in numeros):
                return [], ""
            for numero in numeros:
                if numero not in citees:
                    citees.append(numero)
            mode = "ensemble"
            continue
        cle = _qui_unique(texte, projet)
        if not cle:
            return [], ""
        if cle not in citees:
            citees.append(cle)
    if len(citees) > 1 and not mode:
        mode = "ensemble"
    elif len(citees) == 1 and not mode:
        mode = "une voix"
    return citees, mode
