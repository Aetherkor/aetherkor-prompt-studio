"""Lecture, comparaison et application des réponses de l'assistant. Sans Qt."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field

from .catalogues import (
    aplatir,
    auto,
    instruments,
    langue_connue,
    longueurs,
    musique,
    styles,
    timbres,
    tonalite_autre,
    voix_types,
)
from .langues import (
    langues_hors_liste,
    lire_langue_morceau,
    mention_hors_liste,
    mode_langue_section,
)
from .modeles import NIVEAUX_AUDACE, Projet, Section, niveau_audace
from .parametres_ia import (
    _est_placeholder,
    appliquer_contraintes_remplacees,
    assainir_parametres,
    formater_mention_hors,
    poser_signaux_hors_catalogue,
    reprendre_passages_cites,
)
from .structure import construire_ligne_structure, contexte_du_projet
from .texte import blocs_cites, cle_section, extraire_json
from .voix_proposition import (
    apparier,
    appliquer_spec_citation,
    appliquer_voix_ajoutee,
    appliquer_voix_modifiee,
    completer_reduction,
    detail_retrait,
    libelle_citation,
    ligne_types_soliste,
    lignes_personnages,
    noms_citations_gardees,
    preparer_citation,
    sections_fusionnees,
)

ECHANGES_MAX = 12
QUESTIONS_TOUR_1 = 5
QUESTIONS_TOUR_2 = 3
TOURS_QUESTIONS_MAX = 2
CHOIX_MAX = 5
CHOIX_LONGUEUR_MAX = 80
CHOIX_AUTRE = "Autre"
CHOIX_DECIDE = "L'assistant décide"
REPLI_CONTEXTE_JETONS = 16_000
_LIMITE_EXCLUDE = 200
_CHOIX_RESERVES = {CHOIX_AUTRE.casefold(), CHOIX_DECIDE.casefold()}

_ORDRE = (
    "theme",
    "styles",
    "instruments",
    "voix_types",
    "voix_timbres",
    "tempo_bpm",
    "tonalite",
    "mode_musical",
    "signature_rythmique",
    "langue",
    "longueur",
    "exclude",
    "instrumental",
    "voix_sans_paroles",
    "audace",
    "structure",
)


_CIBLES_RETOUCHE = ("paroles", "style", "titre", "interpretation")


@dataclass
class Question:
    """Une question posée avant d'écrire. choix reste celui de l'IA, sans les ajouts de l'appli."""

    id: str
    sujet: str
    texte: str
    choix: list[str] = field(default_factory=list)
    plusieurs: bool = False
    champ: str = ""


@dataclass
class ReponseAssistant:
    """Ce que l'assistant a dit. proposition est None tant que rien n'est proposé.

    questions garde les textes seuls. questions_detaillees porte les objets.
    retouche est une proposition à lancer à part. Rien ne part tout seul.
    """

    message: str
    questions: list[str] = field(default_factory=list)
    proposition: dict | None = None
    retouche: dict | None = None
    questions_detaillees: list[Question] = field(default_factory=list)
    etape: str = ""


@dataclass
class Changement:
    """Une différence affichée. Elle n'est appliquée que si coche est vrai."""

    champ: str
    ancien: object
    nouveau: object
    libelle: str
    coche: bool = True


@dataclass
class RapportApplication:
    """Citations laissées de côté parce que la voix ajoutée n'était pas cochée."""

    citations_non_appliquees: int = 0


@dataclass
class ResultatAssistant:
    """Un tour de discussion. Le projet n'est pas modifié ici."""

    reponse: ReponseAssistant
    usage: dict | None = None
    cout_usd: float | None = None
    fournisseur: str = ""
    modele: str = ""
    tronquee: bool = False
    avertissements: list[str] = field(default_factory=list)


def resumer_projet(projet) -> str:
    """Résumé envoyé à l'assistant. Un champ vide est écrit « non choisi »."""

    def champ(nom: str, valeur) -> str:
        texte = str(valeur or "").strip()
        return f"{nom} : {texte or 'non choisi'}"

    return "\n".join(
        (
            champ("Thème", getattr(projet, "theme", "")),
            champ("Styles", projet.style_musical()),
            champ("Contexte musical", contexte_du_projet(projet)),
            champ("Langue", getattr(projet, "langue", "")),
            champ("Longueur", getattr(projet, "longueur", "")),
            champ("Exclure", getattr(projet, "exclude", "")),
            "Instrumental : " + ("oui" if getattr(projet, "instrumental", False) else "non"),
            "Voix sans paroles : "
            + ("oui" if getattr(projet, "voix_sans_paroles", False) else "non"),
            champ("Audace", niveau_audace(getattr(projet, "audace", ""))),
            champ(
                "Structure",
                construire_ligne_structure(
                    getattr(projet, "structure", None),
                    bool(getattr(projet, "voix_sans_paroles", False)),
                    projet,
                ),
            ),
        )
    )


def preparer_historique(historique) -> list[dict]:
    """Les 12 derniers échanges. Les réponses de l'assistant repartent en JSON compact."""
    propres = []
    for item in historique or []:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        if role not in ("user", "assistant"):
            continue
        contenu = _contenu_historique(item)
        if not str(contenu).strip():
            continue
        propres.append({"role": role, "content": contenu})
    return propres[-ECHANGES_MAX:]


def lire_reponse_assistant(
    texte,
    contexte: str = "",
    theme_utilisateur: str = "",
    historique=None,
    *,
    autres_questions: bool = False,
) -> ReponseAssistant:
    """Lit le JSON. Un texte illisible reste un message, sans proposition et sans erreur.

    Le nombre de questions gardées suit le tour : 5 au premier, 3 ensuite.
    Un tour supplémentaire demandé par l'utilisateur en garde au plus 3.
    Une proposition reçue en même temps est gardée telle quelle.
    """
    brut = "" if texte is None else str(texte)
    try:
        data = extraire_json(brut)
    except Exception:
        data = None
    if not isinstance(data, dict):
        return ReponseAssistant(message=brut.strip(), questions=[], proposition=None)
    message = data.get("message")
    if not isinstance(message, str):
        message = ""
    proposition = None
    if isinstance(data.get("proposition"), dict):
        brut_proposition = data["proposition"]
        if contexte:
            from .parametres_ia import ajuster_intention_voix

            brut_proposition = ajuster_intention_voix(brut_proposition, contexte)
        proposition = valider_proposition(brut_proposition, theme_utilisateur)
    if autres_questions:
        plafond = QUESTIONS_TOUR_2
    else:
        plafond = plafond_questions(tours_de_questions(historique))
    detaillees = _lire_questions(data.get("questions"), plafond)
    return ReponseAssistant(
        message=message.strip(),
        questions=[question.texte for question in detaillees],
        proposition=proposition,
        retouche=valider_retouche(data.get("retouche")),
        questions_detaillees=detaillees,
        etape=_etape(data.get("etape")),
    )


def valider_retouche(data) -> dict | None:
    """Cible, sections, consigne, et structure seulement si elle est valide.

    Une cible inconnue donne None : le message de l'assistant reste affiché,
    et aucune retouche n'est proposée.
    """
    if not isinstance(data, dict):
        return None
    cible = str(data.get("cible") or "").strip().lower()
    if cible not in _CIBLES_RETOUCHE:
        return None
    sections: list[str] = []
    brut = data.get("sections")
    if isinstance(brut, list):
        for item in brut:
            nom = str(item or "").strip()
            if nom and nom not in sections:
                sections.append(nom)
    consigne = data.get("consigne")
    if not isinstance(consigne, str):
        consigne = ""
    structure = None
    if data.get("structure") not in (None, "", []):
        propre = assainir_parametres({"structure": data.get("structure")})
        if isinstance(propre.get("structure"), list) and propre["structure"]:
            structure = propre["structure"]
    return {
        "cible": cible,
        "sections": sections,
        "consigne": consigne.strip(),
        "structure": structure,
    }


def libelle_retouche(retouche) -> str:
    """Texte court pour la carte, par exemple « paroles → Chorus »."""
    if not isinstance(retouche, dict):
        return "retouche"
    cible = str(retouche.get("cible") or "paroles")
    sections = [str(nom) for nom in (retouche.get("sections") or []) if str(nom).strip()]
    if sections:
        return f"{cible} → {', '.join(sections)}"
    if retouche.get("structure"):
        return f"{cible} → structure"
    return cible


def _nom_structure(item) -> str:
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict):
        return str(item.get("nom") or "").strip()
    return str(getattr(item, "nom", "") or "").strip()


def decrire_structure_retouche(actuelle, proposee, projet=None) -> str:
    """Ordre proposé, avec les sections nouvelles et retirées. Aucun appel."""
    actuels = list(actuelle or [])
    prochains = list(proposee or [])
    noms = [_nom_structure(item) for item in prochains]
    if not any(noms):
        return ""
    paires = apparier(actuels, prochains)
    ordre: list[str] = []
    for index, nom in enumerate(noms):
        if not nom:
            continue
        if index not in paires:
            ordre.append(f"{nom} (nouvelle)")
        else:
            ordre.append(nom)
    pris = set(paires.values())
    retirees: list[str] = []
    for index, item in enumerate(actuels):
        nom = _nom_structure(item)
        if not nom or index in pris:
            continue
        retirees.append(nom + detail_retrait(item, projet))
    texte = "Ordre proposé : " + ", ".join(ordre)
    if retirees:
        mot = "Retirée" if len(retirees) == 1 else "Retirées"
        texte += f"\n{mot} : " + ", ".join(retirees)
    gardees = noms_citations_gardees(actuels, prochains)
    if gardees:
        texte += "\nCitations gardées : " + ", ".join(gardees)
    fusionnees = sections_fusionnees(actuels, prochains, projet=projet)
    langues = _precisions_langues(actuels, fusionnees, prochains)
    if langues:
        texte += "\n" + " ; ".join(langues)
    return texte


def libelle_version_retouche(retouche) -> str:
    """Libellé d'historique, par exemple « Retouche : Chorus »."""
    if not isinstance(retouche, dict):
        return "Retouche"
    sections = [str(nom) for nom in (retouche.get("sections") or []) if str(nom).strip()]
    if sections:
        return "Retouche : " + ", ".join(sections)
    cible = str(retouche.get("cible") or "")
    noms = {
        "style": "Retouche : style",
        "titre": "Retouche : titre",
        "interpretation": "Retouche : interprétation",
        "paroles": "Retouche : paroles",
    }
    return noms.get(cible, "Retouche")


def valider_proposition(data, theme_utilisateur: str = "") -> dict | None:
    """Mêmes nettoyeurs que le préremplissage, plus les champs propres à l'assistant."""
    if not isinstance(data, dict):
        return None
    propre = assainir_parametres(data)
    propre = appliquer_contraintes_remplacees(
        propre,
        theme_utilisateur,
        str(data.get("theme") or ""),
    )
    if theme_utilisateur and "theme" in data:
        texte = reprendre_passages_cites(str(propre.get("theme") or ""), theme_utilisateur)
        if texte:
            propre["theme"] = texte
    if "styles" in data:
        alignes, _hors = _aligner(propre.get("styles") or [], aplatir(styles()))
        propre["styles"] = alignes
    if "instruments" in data:
        alignes, _hors = _aligner(propre.get("instruments") or [], aplatir(instruments()))
        propre["instruments"] = alignes
    if "voix_types" in data:
        alignes, _hors = _aligner(propre.get("voix_types") or [], aplatir(voix_types()))
        propre["voix_types"] = alignes
    if "voix_timbres" in data:
        alignes, _hors = _aligner(propre.get("voix_timbres") or [], aplatir(timbres()))
        propre["voix_timbres"] = alignes
    hors_langue: list[str] = []
    if "langue" in data:
        langue, hors_langue, ecartee = lire_langue_morceau(data.get("langue"))
        if ecartee:
            propre["langue_ecartee"] = ecartee
        elif langue:
            propre["langue"] = langue
    elif data.get("langue_ecartee"):
        propre["langue_ecartee"] = str(data.get("langue_ecartee"))
    if "longueur" in data:
        longueur = _connue(data.get("longueur"), list(longueurs()))
        if longueur:
            propre["longueur"] = longueur
    if "exclude" in data and not _est_placeholder(data.get("exclude")):
        propre["exclude"] = _texte_court(data.get("exclude"), _LIMITE_EXCLUDE)
    if "instrumental" in data:
        drapeau = _booleen(data.get("instrumental"))
        if drapeau is not None:
            propre["instrumental"] = drapeau
    if "voix_sans_paroles" in data:
        drapeau_voix = _booleen(data.get("voix_sans_paroles"))
        if drapeau_voix is not None:
            propre["voix_sans_paroles"] = drapeau_voix
    if "audace" in data:
        niveau = str(data.get("audace") or "").strip().lower()
        if niveau in NIVEAUX_AUDACE:
            propre["audace"] = niveau
    poser_signaux_hors_catalogue(propre)
    if hors_langue:
        hors = dict(propre.get("hors_catalogue") or {})
        hors["langue"] = hors_langue
        propre["hors_catalogue"] = hors
    if not any(cle != "hors_catalogue" for cle in propre):
        return None
    return propre


def comparer(projet, proposition) -> list[Changement]:
    """Différences seulement. Un champ identique n'apparaît pas."""
    if projet is None:
        return []
    propre = (
        valider_proposition(proposition, getattr(projet, "theme", "") or "")
        if isinstance(proposition, dict)
        else None
    )
    if not propre:
        return []
    hors = propre.get("hors_catalogue") or {}
    changements = []
    sauter_types = _sauter_lignes_types(projet, propre)
    for champ in _ORDRE:
        if champ == "structure" or champ not in propre:
            continue
        if sauter_types and champ in ("voix_types", "voix_timbres"):
            continue
        changement = _changement(projet, champ, propre[champ], hors.get(champ) or [])
        if changement is not None:
            changements.append(changement)
    if propre.get("langue_ecartee"):
        changements.append(
            Changement(
                "langue_ecartee",
                projet.langue,
                projet.langue,
                str(propre.get("langue_ecartee")),
                coche=False,
            )
        )
    if not _instrumental_vise(projet, propre):
        if propre.get("personnages"):
            changements.extend(lignes_personnages(projet, propre["personnages"]))
        else:
            ligne = ligne_types_soliste(projet, propre)
            if ligne is not None:
                changements.append(ligne)
    if isinstance(propre.get("structure"), list):
        changement = _si_structure(
            projet,
            projet.structure,
            propre["structure"],
            hors.get("structure") or [],
        )
        if changement is not None:
            changements.append(changement)
        if not _instrumental_vise(projet, propre):
            changements.extend(_lignes_citations(projet, propre))
    return changements


def appliquer_changements(projet: Projet, changements, rapport: RapportApplication | None = None) -> Projet:
    """Copie le projet et n'applique que les changements cochés.

    Un champ déjà rempli ne change que si l'utilisateur a accepté cette ligne.
    """
    copie = copy.deepcopy(projet)
    for changement in changements or []:
        if not getattr(changement, "coche", False):
            continue
        if getattr(changement, "champ", "") == "citations":
            appliquer_spec_citation(copie, changement.nouveau, rapport)
        else:
            _appliquer_un(copie, changement)
    return copie


def _instrumental_vise(projet, propre: dict) -> bool:
    if "instrumental" in propre:
        return bool(propre.get("instrumental"))
    return bool(getattr(projet, "instrumental", False))


def _sauter_lignes_types(projet, propre: dict) -> bool:
    """Avec des cartes, ou des personnages, la ligne « Type de voix » ne s'écrit plus."""
    if _instrumental_vise(projet, propre):
        return True
    if propre.get("personnages"):
        return True
    return bool(getattr(projet, "voix", None))


def _lignes_citations(projet, propre: dict) -> list[Changement]:
    structure = list(propre.get("structure") or [])
    personnages = list(propre.get("personnages") or [])
    paires = apparier(projet.structure, structure)
    noms = [_nom_structure(item) for item in structure]
    lignes = []
    for index, item in enumerate(structure):
        if not isinstance(item, dict):
            continue
        if index in paires:
            actuelle = projet.structure[paires[index]]
        else:
            actuelle = Section(nom=_nom_structure(item))
        spec = preparer_citation(actuelle, item, projet, personnages)
        if spec is None:
            continue
        if index in paires:
            completer_reduction(spec, actuelle)
        if not spec["poser_citees"] and not spec["poser_repliques"] and not spec["notes"]:
            continue
        spec["noms"] = noms
        spec["index"] = index
        lignes.append(
            Changement(
                "citations",
                {
                    "citees": list(spec["anciennes_citees"]),
                    "repliques": copy.deepcopy(spec["anciennes_repliques"]),
                },
                spec,
                libelle_citation(spec, projet),
            )
        )
    return lignes


def raccourcir_contexte(messages: list[dict], config, nom: str) -> tuple[list[dict], str]:
    """Retire les échanges les plus anciens si la fenêtre de contexte est dépassée."""
    plafond = _plafond_contexte(config)
    copies = [dict(message) for message in messages or []]
    retires = 0
    while len(copies) > 2 and _tokens(copies) > plafond:
        del copies[1]
        retires += 1
    if not retires:
        return copies, ""
    return copies, f"historique raccourci pour tenir dans le contexte de {nom}"


def _contenu_historique(item: dict) -> str:
    if item.get("role") == "assistant":
        brut = item.get("json_brut") or item.get("content") or item.get("texte") or ""
        try:
            data = extraire_json(str(brut))
        except Exception:
            data = None
        if isinstance(data, dict):
            return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        return str(brut)
    return str(item.get("content") or item.get("texte") or "")


def tours_de_questions(historique) -> int:
    """Tours de questions depuis la dernière proposition, plafonnés à 2.

    Une réponse qui propose remet le compte à zéro. Au-delà du plafond,
    un tour de questions supplémentaire n'est pas compté.
    """
    compte = 0
    for item in historique or []:
        if not isinstance(item, dict) or item.get("role") != "assistant":
            continue
        data = _objet_historique(item)
        if not isinstance(data, dict):
            continue
        if _a_une_proposition(data):
            compte = 0
            continue
        if _a_des_questions(data) and compte < TOURS_QUESTIONS_MAX:
            compte += 1
    return compte


def tour_supplementaire_en_cours(historique) -> bool:
    """Vrai si le dernier tour de questions a été demandé en plus, sans proposition depuis."""
    actif = False
    for item in historique or []:
        if not isinstance(item, dict) or item.get("role") != "assistant":
            continue
        data = _objet_historique(item)
        if isinstance(data, dict) and _a_une_proposition(data):
            actif = False
            continue
        if item.get("tour_supplementaire"):
            actif = True
        elif isinstance(data, dict) and _a_des_questions(data):
            actif = False
    return actif


def plafond_questions(tours: int) -> int:
    """5 questions au premier tour, 3 à partir du second. Elles restent lisibles."""
    if int(tours or 0) <= 0:
        return QUESTIONS_TOUR_1
    return QUESTIONS_TOUR_2


def choix_complets(question: Question) -> list[str]:
    """Les choix de l'IA, puis « Autre » et « L'assistant décide » ajoutés par l'appli."""
    choix = list(question.choix or [])
    presents = {item.casefold() for item in choix}
    for extra in (CHOIX_AUTRE, CHOIX_DECIDE):
        if extra.casefold() not in presents:
            choix.append(extra)
    return choix


def formater_reponses(questions, reponses) -> str:
    """Message renvoyé à l'IA : une ligne par question, texte libre gardé tel quel."""
    lignes = ["Mes réponses :"]
    donnees = list(reponses or [])
    for index, question in enumerate(questions or []):
        reponse = donnees[index] if index < len(donnees) else ""
        texte = question.texte if isinstance(question, Question) else str(question or "")
        lignes.append(f"{index + 1}. {texte} → {_texte_reponse(reponse)}")
    return "\n".join(lignes)


def message_ecrire_maintenant() -> str:
    """Demande d'arrêter les questions et de proposer."""
    return "Écris maintenant : décide de ce qui reste et propose"


def message_autres_questions() -> str:
    """Demande un seul tour de questions en plus."""
    return "Pose-moi d'autres questions avant de continuer"


def _objet_historique(item: dict) -> dict | None:
    for cle in ("json_brut", "content", "texte"):
        brut = item.get(cle)
        if brut is None or brut == "":
            continue
        try:
            data = extraire_json(str(brut))
        except Exception:
            data = None
        if isinstance(data, dict):
            return data
    return None


def _a_une_proposition(data: dict) -> bool:
    proposition = data.get("proposition")
    return isinstance(proposition, dict) and bool(proposition)


def _a_des_questions(data: dict) -> bool:
    return bool(_lire_questions(data.get("questions"), QUESTIONS_TOUR_1))


def _etape(valeur) -> str:
    texte = str(valeur or "").strip().casefold()
    if texte in {"questions", "proposition"}:
        return texte
    return ""


def _lire_questions(valeur, plafond: int) -> list[Question]:
    if isinstance(valeur, str):
        valeur = [valeur]
    if not isinstance(valeur, list):
        return []
    resultat: list[Question] = []
    vus: set[str] = set()
    for item in valeur:
        if len(resultat) >= plafond:
            break
        question = _une_question(item, len(resultat), vus)
        if question is not None:
            resultat.append(question)
    return resultat


def _une_question(item, index: int, vus: set[str]) -> Question | None:
    if isinstance(item, str):
        texte = item.strip()
        if not texte:
            return None
        return Question(id=_identifiant_unique("", index, vus), sujet="", texte=texte)
    if not isinstance(item, dict):
        return None
    texte = " ".join(str(item.get("question") or "").split())
    if not texte:
        return None
    return Question(
        id=_identifiant_unique(item.get("id"), index, vus),
        sujet=" ".join(str(item.get("sujet") or "").split()),
        texte=texte,
        choix=_nettoyer_choix(item.get("choix")),
        plusieurs=_plusieurs(item.get("plusieurs")),
        champ=" ".join(str(item.get("champ") or "").split()),
    )


def _identifiant_unique(propose, index: int, vus: set[str]) -> str:
    base = " ".join(str(propose or "").split()) or f"q{index + 1}"
    if base not in vus:
        vus.add(base)
        return base
    numero = 2
    while f"{base}-{numero}" in vus:
        numero += 1
    choisi = f"{base}-{numero}"
    vus.add(choisi)
    return choisi


def _nettoyer_choix(valeur) -> list[str]:
    if isinstance(valeur, str):
        valeur = [valeur]
    if not isinstance(valeur, list):
        return []
    propres: list[str] = []
    vus: set[str] = set()
    for item in valeur:
        texte = " ".join(str(item or "").split())
        if not texte or len(texte) > CHOIX_LONGUEUR_MAX:
            continue
        cle = texte.casefold()
        if cle in _CHOIX_RESERVES or cle in vus:
            continue
        vus.add(cle)
        propres.append(texte)
        if len(propres) >= CHOIX_MAX:
            break
    return propres


def _plusieurs(valeur) -> bool:
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
        return valeur == 1
    return str(valeur or "").strip().casefold() in {"1", "true", "vrai", "oui", "yes"}


def _texte_reponse(reponse) -> str:
    if isinstance(reponse, (list, tuple)):
        morceaux = [str(item) for item in reponse if str(item).strip()]
        return ", ".join(morceaux) if morceaux else CHOIX_DECIDE
    if reponse is None:
        return CHOIX_DECIDE
    texte = str(reponse)
    if not texte.strip():
        return CHOIX_DECIDE
    return texte


def _connue(valeur, autorisees: list[str]) -> str:
    texte = str(valeur or "").strip()
    par_casse = {item.casefold(): item for item in autorisees}
    return par_casse.get(texte.casefold(), "")


def _aligner(valeurs, autorisees: list[str]) -> tuple[list[str], list[str]]:
    par_casse = {item.casefold(): item for item in autorisees}
    alignes: list[str] = []
    hors: list[str] = []
    for valeur in valeurs or []:
        texte = str(valeur or "").strip()
        if not texte:
            continue
        connu = par_casse.get(texte.casefold())
        choisi = connu or texte
        if choisi not in alignes:
            alignes.append(choisi)
        if connu is None and texte not in hors:
            hors.append(texte)
    return alignes, hors


def _texte_court(valeur, limite: int) -> str:
    texte = " ".join(str(valeur or "").split())
    return texte[:limite].rstrip()


def _booleen(valeur):
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
        if valeur in (0, 1):
            return bool(valeur)
        return None
    texte = str(valeur or "").strip().casefold()
    if texte in {"oui", "true", "vrai"}:
        return True
    if texte in {"non", "false", "faux"}:
        return False
    return None


def _plafond_contexte(config) -> int:
    if not isinstance(config, dict):
        return REPLI_CONTEXTE_JETONS
    try:
        nombre = int(config.get("contexte_jetons"))
    except (TypeError, ValueError):
        return REPLI_CONTEXTE_JETONS
    if nombre <= 0:
        return REPLI_CONTEXTE_JETONS
    return nombre


def _tokens(messages: list[dict]) -> float:
    total = 0
    for message in messages:
        total += len(str(message.get("content") or "")) / 4
    return total


def _changement(projet, champ: str, nouveau, hors: list[str]):
    if champ == "theme":
        return _si_theme(projet.theme, nouveau)
    if champ == "styles":
        return _si_liste(champ, "Styles", projet.styles, nouveau, hors)
    if champ == "instruments":
        return _si_liste(champ, "Instruments", projet.instruments, nouveau, hors)
    if champ == "voix_types":
        return _si_liste(champ, "Type de voix", projet.voix_types, nouveau, hors)
    if champ == "voix_timbres":
        return _si_liste(champ, "Timbres", projet.voix_timbres, nouveau, hors)
    if champ == "tempo_bpm":
        ancien = int(projet.tempo_bpm or 0)
        valeur = int(nouveau or 0)
        if ancien == valeur:
            return None
        return Changement(
            champ,
            ancien,
            valeur,
            f"Tempo : {_tempo(ancien)} → {_tempo(valeur)}",
        )
    if champ == "tonalite":
        return _si_tonalite(projet, nouveau)
    if champ == "mode_musical":
        return _si_reglage(champ, "Mode", projet.mode_musical, nouveau, hors)
    if champ == "signature_rythmique":
        return _si_reglage(champ, "Signature", projet.signature_rythmique, nouveau, hors)
    if champ == "langue":
        changement = _si_texte(champ, "Langue", projet.langue, nouveau)
        if changement is not None and hors:
            changement.libelle += mention_hors_liste(hors)
        return changement
    if champ == "longueur":
        return _si_texte(champ, "Longueur", projet.longueur, nouveau)
    if champ == "exclude":
        return _si_texte(champ, "Exclure", projet.exclude, nouveau)
    if champ == "instrumental":
        ancien = bool(projet.instrumental)
        valeur = bool(nouveau)
        if ancien == valeur:
            return None
        return Changement(
            champ,
            ancien,
            valeur,
            f"Instrumental : {_oui_non(ancien)} → {_oui_non(valeur)}",
        )
    if champ == "voix_sans_paroles":
        ancien = bool(getattr(projet, "voix_sans_paroles", False))
        valeur = bool(nouveau)
        if ancien == valeur:
            return None
        return Changement(
            champ,
            ancien,
            valeur,
            f"Voix sans paroles : {_oui_non(ancien)} → {_oui_non(valeur)}",
        )
    if champ == "audace":
        ancien = niveau_audace(projet.audace)
        if ancien == nouveau:
            return None
        return Changement(champ, ancien, nouveau, f"Audace : {ancien} → {nouveau}")
    if champ == "structure":
        return _si_structure(projet, projet.structure, nouveau, hors)
    return None


_SEUIL_MOTS_PASSAGE = 40
_SEUIL_LIGNES_PASSAGE = 3
_MENTION_PASSAGES = " — des passages écrits ne sont pas repris"


def _si_theme(ancien, nouveau):
    gauche = str(ancien or "").strip()
    droite = str(nouveau or "").strip()
    if gauche == droite:
        return None
    libelle = f"Thème : {_ou_vide(gauche)} → {_ou_vide(droite)}"
    if _theme_perd_des_passages(gauche, droite):
        return Changement("theme", gauche, droite, libelle + _MENTION_PASSAGES, coche=False)
    return Changement("theme", gauche, droite, libelle)


def _theme_perd_des_passages(ancien: str, nouveau: str) -> bool:
    """Un passage cité, ou un passage écrit assez long, absent de la proposition."""
    for bloc in blocs_cites(ancien):
        if bloc not in nouveau:
            return True
    reste = ancien
    for bloc in blocs_cites(ancien):
        reste = reste.replace(bloc, "\n", 1)
    if not _est_un_passage(reste):
        return False
    return " ".join(reste.split()).casefold() not in " ".join(nouveau.split()).casefold()


def _est_un_passage(texte: str) -> bool:
    lignes = [ligne for ligne in (texte or "").splitlines() if ligne.strip()]
    return len((texte or "").split()) > _SEUIL_MOTS_PASSAGE or len(lignes) >= _SEUIL_LIGNES_PASSAGE


def _si_texte(champ: str, libelle: str, ancien, nouveau):
    gauche = str(ancien or "").strip()
    droite = str(nouveau or "").strip()
    if gauche == droite:
        return None
    return Changement(
        champ,
        gauche,
        droite,
        f"{libelle} : {_ou_vide(gauche)} → {_ou_vide(droite)}",
    )


def _si_liste(champ: str, libelle: str, ancien, nouveau, hors: list[str]):
    gauche = [str(valeur) for valeur in (ancien or [])]
    droite = [str(valeur) for valeur in (nouveau or [])]
    if gauche == droite:
        return None
    texte = f"{libelle} : {_liste(gauche)} → {_liste(droite)}"
    if hors:
        texte += formater_mention_hors(hors)
    return Changement(champ, gauche, droite, texte)


def _si_reglage(champ: str, libelle: str, ancien, nouveau, hors: list[str] | None = None):
    gauche = str(ancien or "").strip()
    droite = str(nouveau or "").strip()
    if gauche == droite:
        return None
    texte = f"{libelle} : {_ou_vide_auto(gauche)} → {_ou_vide_auto(droite)}"
    if hors:
        texte += formater_mention_hors(hors)
    return Changement(champ, gauche, droite, texte)


def _si_tonalite(projet, nouveau):
    ancien = (projet.tonalite, (projet.tonalite_libre or "").strip())
    valeur = _tonalite_appliquee(nouveau)
    if ancien == valeur:
        return None
    return Changement(
        "tonalite",
        {"tonalite": ancien[0], "libre": ancien[1]},
        {"tonalite": valeur[0], "libre": valeur[1]},
        "Tonalité : "
        + _afficher_tonalite(ancien[0], ancien[1])
        + " → "
        + _afficher_tonalite(valeur[0], valeur[1]),
    )


def _tonalite_appliquee(texte) -> tuple[str, str]:
    propre = str(texte or "").strip()
    connue = _connue(propre, musique()["tonalites"])
    if connue:
        return connue, ""
    if propre.casefold() == auto().casefold():
        return auto(), ""
    return tonalite_autre(), propre


def _si_structure(projet, ancienne, nouvelle, hors: list[str] | None = None):
    fusionnees = sections_fusionnees(
        ancienne,
        nouvelle,
        conserver_citations=True,
        projet=projet,
    )
    gauche = [section.vers_dict() for section in (ancienne or [])]
    droite = [section.vers_dict() for section in fusionnees]
    langues = _precisions_langues(ancienne, fusionnees, nouvelle)
    if gauche == droite and not any("non appliquée" in item for item in langues):
        return None
    libelle = _libelle_structure(gauche, droite)
    precisions = _precisions_lignes(droite)
    if precisions:
        libelle += " (" + precisions + ")"
    if langues:
        libelle += " — " + " ; ".join(langues)
    paires = apparier(ancienne, nouvelle)
    pris = set(paires.values())
    retraits = []
    for index, section in enumerate(ancienne or []):
        if index in pris:
            continue
        detail = detail_retrait(section, projet)
        if detail:
            retraits.append(f"{section.nom} retirée{detail}")
    if retraits:
        libelle += " — " + " ; ".join(retraits)
    gardees = noms_citations_gardees(ancienne or [], nouvelle or [])
    if gardees:
        libelle += " — citations gardées : " + ", ".join(gardees)
    if hors:
        libelle += formater_mention_hors(hors)
    return Changement("structure", gauche, droite, libelle)


def _nom_langue_affiche(langue: str) -> str:
    texte = str(langue or "").strip()
    return texte or "langue principale"


def _precisions_langues(ancienne, fusionnees, proposees) -> list[str]:
    paires = apparier(ancienne, proposees)
    morceaux: list[str] = []
    hors: list[str] = []
    for index, section in enumerate(fusionnees):
        actuel = ancienne[paires[index]] if index in paires else None
        avant = str(getattr(actuel, "langue", "") or "").strip() if actuel is not None else ""
        apres = str(getattr(section, "langue", "") or "").strip()
        nom = getattr(section, "nom", "") or "?"
        if avant != apres:
            morceaux.append(
                f"langue {nom} : {_nom_langue_affiche(avant)} → {_nom_langue_affiche(apres)}"
            )
        if apres:
            for hors_nom in langues_hors_liste(apres):
                if hors_nom not in hors:
                    hors.append(hors_nom)
        item = proposees[index] if index < len(proposees or []) else None
        if mode_langue_section(item) == "inutilisable":
            morceaux.append(f"langue {nom} non appliquée")
    if hors:
        morceaux.append(mention_hors_liste(hors).strip())
    return [morceau for morceau in morceaux if morceau]


def _precisions_lignes(droite: list) -> str:
    precisions = []
    for section in droite:
        nombre = int(section.get("lignes") or 0)
        if nombre > 12:
            precisions.append(f"{section.get('nom') or '?'} : {nombre} lignes")
    return ", ".join(precisions)


def _libelle_structure(gauche: list, droite: list) -> str:
    if not gauche:
        return f"Structure : {_compte(len(droite))} proposée{'' if len(droite) == 1 else 's'}"
    if len(gauche) != len(droite):
        return f"Structure : {_compte(len(gauche))} → {_compte(len(droite))}"
    noms = ", ".join(section.get("nom") or "?" for section in droite)
    return f"Structure : détails modifiés ({noms})"


def _compte(nombre: int) -> str:
    if nombre == 1:
        return "1 section"
    return f"{nombre} sections"


def _appliquer_un(projet: Projet, changement: Changement) -> None:
    champ = changement.champ
    nouveau = changement.nouveau
    if champ == "theme":
        projet.theme = str(nouveau or "")
    elif champ == "styles":
        projet.styles = list(nouveau or [])
    elif champ == "instruments":
        projet.instruments = list(nouveau or [])
    elif champ == "voix_types":
        projet.voix_types = list(nouveau or [])
    elif champ == "voix_timbres":
        projet.voix_timbres = list(nouveau or [])
    elif champ == "tempo_bpm":
        projet.tempo_bpm = int(nouveau or 0)
    elif champ == "tonalite":
        projet.tonalite = nouveau["tonalite"]
        projet.tonalite_libre = nouveau["libre"]
    elif champ == "mode_musical":
        projet.mode_musical = str(nouveau or "")
    elif champ == "signature_rythmique":
        projet.signature_rythmique = str(nouveau or "")
    elif champ == "langue":
        projet.langue = str(nouveau or "")
        projet.langue_personnalisee = bool(projet.langue) and not langue_connue(projet.langue)
    elif champ == "longueur":
        projet.longueur = str(nouveau or "")
    elif champ == "exclude":
        projet.exclude = str(nouveau or "")
    elif champ == "instrumental":
        projet.instrumental = bool(nouveau)
        if projet.instrumental:
            projet.voix_sans_paroles = False
    elif champ == "voix_sans_paroles":
        projet.voix_sans_paroles = bool(nouveau)
        if projet.voix_sans_paroles:
            projet.instrumental = False
    elif champ == "audace":
        projet.audace = str(nouveau or "")
    elif champ == "voix_ajoutee":
        appliquer_voix_ajoutee(projet, nouveau)
    elif champ == "voix_modifiee":
        appliquer_voix_modifiee(projet, nouveau)
    elif champ == "structure":
        projet.structure = [Section.depuis(item) for item in (nouveau or [])]


def _ou_vide(texte: str) -> str:
    return texte if texte else "vide"


def _ou_vide_auto(texte: str) -> str:
    if not texte or texte == auto():
        return "vide"
    return texte


def _liste(valeurs: list[str]) -> str:
    return ", ".join(valeurs) if valeurs else "vide"


def _tempo(bpm: int) -> str:
    return "vide" if not bpm else f"{bpm} BPM"


def _oui_non(valeur: bool) -> str:
    return "oui" if valeur else "non"


def _afficher_tonalite(tonalite: str, libre: str) -> str:
    if tonalite == tonalite_autre() and libre:
        return libre
    return _ou_vide_auto(tonalite)
