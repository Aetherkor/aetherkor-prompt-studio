"""Prévision de coût avant l'appel. Les prix viennent de la config fournie.

La barre du bas et la fenêtre utilisent ce calcul, y compris quand les
paramètres ont remplacé les prix du catalogue.

Les plafonds et le découpage d'une retouche vivent ici, pour que la prévision
ne dépende pas du module qui appelle le modèle.
"""

from __future__ import annotations

from .catalogues import max_tokens_longueur
from .cout import estimer_cout
from .langues import a_besoin_de_traduction
from .modeles import Section
from .prompts import (
    messages_paroles,
    messages_retouche_interpretation,
    messages_retouche_paroles,
    messages_structure_instrumentale,
    messages_style,
    messages_titre,
    messages_traduction,
)
from .texte import cle_section, decouper_sections, noms_nouveaux

MAX_TOKENS_STYLE = 450
MAX_TOKENS_TITRE = 64
MAX_TOKENS_INTERPRETATION = 400


def _sections_proposees(structure) -> list[Section]:
    sections: list[Section] = []
    for item in structure or []:
        section = item if isinstance(item, Section) else Section.depuis(item)
        if section.nom:
            sections.append(section)
    return sections


def _plan_sections(paroles: str, sections, structure):
    """Blocs actuels, noms à faire écrire, ordre nouveau, noms déjà là à réécrire."""
    connus = [section.nom for section in _sections_proposees(structure)]
    originaux = decouper_sections(paroles, sections_connues=connus)
    if not structure:
        return originaux, list(sections or []), None, []
    ordre = [section.nom for section in _sections_proposees(structure)]
    creer = noms_nouveaux(originaux, ordre)
    existants = {cle_section(bloc.nom) for bloc in originaux}
    reecrire: list[str] = []
    vus: set[str] = set()
    for nom in sections or []:
        cle = cle_section(str(nom))
        if cle in existants and cle not in vus:
            vus.add(cle)
            reecrire.append(str(nom).strip())
    cibles: list[str] = []
    vus = set()
    for nom in list(creer) + reecrire:
        cle = cle_section(nom)
        if cle and cle not in vus:
            vus.add(cle)
            cibles.append(nom)
    return originaux, cibles, ordre, reecrire


def _tout_le_morceau(originaux, sections) -> bool:
    noms = {cle_section(bloc.nom) for bloc in originaux if cle_section(bloc.nom)}
    if not noms:
        return False
    if not sections:
        return True
    cibles = {cle_section(str(nom)) for nom in sections if cle_section(str(nom))}
    return noms <= cibles


def appels_estimes_retouche(projet, retouche, paroles: str, style: str) -> list[tuple[list, int]]:
    """Messages qui seraient envoyés, pour l'estimation avant le clic."""
    if not isinstance(retouche, dict):
        return []
    cible = retouche.get("cible")
    consigne = retouche.get("consigne") or ""
    sections = list(retouche.get("sections") or [])
    if cible == "style":
        return [(messages_style(projet, consigne), MAX_TOKENS_STYLE)]
    if cible == "titre":
        return [(messages_titre(projet, consigne, paroles), MAX_TOKENS_TITRE)]
    plafond = max_tokens_longueur(getattr(projet, "longueur", "") or "Moyenne")
    if cible == "interpretation":
        appels = [
            (
                messages_retouche_interpretation(paroles or "", sections, consigne),
                MAX_TOKENS_INTERPRETATION,
            )
        ]
        if _tout_le_morceau(
            decouper_sections(
                paroles or "",
                sections_connues=[
                    section.nom
                    for section in _sections_proposees(getattr(projet, "structure", None))
                ],
            ),
            sections,
        ) and not getattr(
            projet, "instrumental", False
        ):
            appels.append((messages_style(projet, consigne), MAX_TOKENS_STYLE))
        return appels
    _originaux, cibles, ordre, _reecrire = _plan_sections(
        paroles or "", sections, retouche.get("structure")
    )
    appels = []
    if not (ordre is not None and not cibles):
        appels.append(
            (
                messages_retouche_paroles(
                    projet, paroles or "", cibles, consigne, style or ""
                ),
                plafond,
            )
        )
    if a_besoin_de_traduction(projet):
        appels.append((messages_traduction(paroles or " "), plafond))
    return appels


def _ajouter(config, appels) -> float:
    total = 0.0
    for messages, plafond in appels:
        total += estimer_cout(config, messages, plafond) or 0
    return total


def _appels_texte(projet) -> list:
    plafond = max_tokens_longueur(getattr(projet, "longueur", "") or "Moyenne")
    if getattr(projet, "instrumental", False):
        return [(messages_structure_instrumentale(projet, ""), plafond)]
    appels = [(messages_paroles(projet, ""), plafond)]
    if a_besoin_de_traduction(projet):
        appels.append((messages_traduction(""), plafond))
    return appels


def estimer_generation(projet, config) -> float:
    """Coût prévu de « Générer les prompts »."""
    return estimer_etape(projet, config, "generer")


def estimer_etape(
    projet,
    config,
    mode: str,
    *,
    retouche=None,
    paroles: str = "",
    style: str = "",
) -> float:
    """Même découpage que la génération : style, paroles, traduction, titre, retouche."""
    appels = []
    if mode in ("generer", "style"):
        appels.append((messages_style(projet), MAX_TOKENS_STYLE))
    if mode in ("generer", "paroles"):
        appels.extend(_appels_texte(projet))
    if mode == "generer" and getattr(projet, "generer_titre", False):
        appels.append((messages_titre(projet), MAX_TOKENS_TITRE))
    if mode == "retouche":
        appels.extend(appels_estimes_retouche(projet, retouche, paroles, style))
    return _ajouter(config if isinstance(config, dict) else {}, appels)
