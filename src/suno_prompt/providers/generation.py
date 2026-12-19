"""Enchaîne style, paroles, traduction et titre. Les appels passent par le client injecté."""

from __future__ import annotations

import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime

from ..core.catalogues import (
    aplatir,
    instruments,
    max_caracteres_style,
    max_tokens_longueur,
    structure_catalogue,
)
from ..core.langues import (
    a_besoin_de_traduction,
    a_traduction_mixte,
    formule_langues_style,
    indices_deja_en_francais,
    preparer_traduction_mixte,
    recoller_traduction_mixte,
)
from ..core.cout import arrondir_cout, calculer_cout, sommer_usages
from ..core.modeles import Projet, ResultatGeneration, Section
from ..core.prompts import (
    messages_compression_style,
    messages_paroles,
    messages_retouche_interpretation,
    messages_retouche_paroles,
    messages_structure_instrumentale,
    messages_style,
    messages_titre,
    messages_traduction,
)
from ..core.sortie import (
    contient_gabarit,
    contient_terme_exclu,
    exclusions_du_projet,
    retirer_gabarits,
)
from ..core.structure import indices_vocalises, paroles_instrumentales
from ..core.voix import orphelines_initiales, poser_champs_derives, tag_anglais, voix_de_section
from ..core.texte import (
    aligner_balises,
    balises_contiennent_du_francais,
    balises_entete,
    cle_section,
    contient_francais,
    decouper_sections,
    extraire_json,
    filtrer_chant_des_blocs,
    garder_lignes_balises,
    garder_sections_vocales,
    integrer_structure,
    limiter_caracteres,
    mettre_en_forme_paroles,
    nettoyer_paroles,
    nettoyer_style,
    nettoyer_titre,
    noms_de_sections,
    recoller_sections,
    retirer_mentions_de_voix,
    avertir_phrases_absentes,
    titre_pour_sauvegarde,
)
from ..core.validation import exiger_saisie
from ..core.estimation import (
    MAX_TOKENS_INTERPRETATION,
    MAX_TOKENS_STYLE,
    MAX_TOKENS_TITRE,
    _plan_sections,
    _sections_proposees,
    _tout_le_morceau,
    appels_estimes_retouche,
)
from ..storage.prompts import sauvegarder_prompt
from .erreurs import Annulation, ErreurIA

MAX_TOKENS_PARAMETRES = 2000
_MOTS = re.compile(r"\S+")
TEMPERATURE_TITRE = 0.9
TEMPERATURE_TRADUCTION = 0.3
TEMPERATURE_COMPRESSION = 0.3
TEMPERATURE_PARAMETRES = 0.3
NOTE_STYLE_ANGLAIS = (
    "La réponse précédente n'était pas entièrement en anglais. "
    "Réécris le prompt de style uniquement en anglais, sur une seule ligne de tags. "
    "Aucun mot français."
)
NOTE_BALISES_ANGLAISES = (
    "La réponse précédente a des balises entre crochets en français. "
    "Réécris-la : la langue des lignes chantées ne change pas, "
    "mais chaque ligne de balises entre crochets est uniquement en anglais."
)
AVERTISSEMENT_STYLE_FRANCAIS = (
    "Le prompt de style est resté en français. Il a été conservé."
)
AVERTISSEMENT_BALISES_FRANCAISES = (
    "Des balises entre crochets sont restées en français. Elles ont été conservées."
)
AVERTISSEMENT_VOIX_INSTRUMENTALE = (
    "Une mention de voix a été retirée du style instrumental."
)


def _memoriser(reponse, usages: list, etapes: list[str], nom: str, temperature_reduite: list[bool]) -> str:
    if reponse.usage:
        usages.append(reponse.usage)
    if reponse.tronquee:
        etapes.append(nom)
    if reponse.temperature_reduite:
        temperature_reduite.append(True)
    return reponse.texte or ""


@dataclass
class _Morceau:
    texte: str = ""
    usage: dict | None = None
    etape: str | None = None
    avertissement: str | None = None
    temperature: bool = False


def _garder(annule) -> None:
    if annule is not None and annule():
        raise Annulation()


def _arrete(annule) -> bool:
    return annule is not None and annule()


def _avertir_arret(avertissements: list[str]) -> None:
    message = "Génération arrêtée. Ce qui était déjà reçu est conservé."
    if message not in avertissements:
        avertissements.append(message)


def _dire(etape, texte: str) -> None:
    if etape is not None:
        etape(texte)


def _carnet(client, message: str) -> None:
    noter = getattr(client, "noter_carnet", None)
    if noter is None:
        return
    try:
        noter(message)
    except Exception:
        return


def _completer(client, messages, temperature, max_tokens, annule, type_appel=""):
    return client.completer(
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        annule=annule,
        type_appel=type_appel,
    )


def _a_reprendre(texte: str, exclude: str) -> bool:
    return contient_terme_exclu(texte, exclude) or contient_gabarit(texte)


def _messages_avec_rappel(messages, texte: str, exclude: str) -> list[dict]:
    lignes = []
    if contient_terme_exclu(texte, exclude):
        lignes.append(
            "La réponse précédente contenait un terme exclu, un synonyme ou une traduction. "
            "Réécris sans aucun de ces termes, dans aucune langue."
        )
    if contient_gabarit(texte):
        lignes.append(
            "La réponse précédente contenait un passage entre chevrons. "
            "Réécris sans aucun chevron."
        )
    copie = [dict(message) for message in messages]
    dernier = dict(copie[-1])
    dernier["content"] = (dernier.get("content") or "").rstrip() + "\n\n" + "\n".join(lignes)
    copie[-1] = dernier
    return copie


def _messages_avec_note(messages, note: str) -> list[dict]:
    copie = [dict(message) for message in messages]
    dernier = dict(copie[-1])
    dernier["content"] = (dernier.get("content") or "").rstrip() + "\n\n" + note
    copie[-1] = dernier
    return copie


def _avertir_une_fois(avertissements: list[str], message: str) -> None:
    if message not in avertissements:
        avertissements.append(message)


def _controler_style_anglais(
    prompt_style,
    client,
    messages,
    temperature,
    max_tokens,
    annule,
    usages,
    etapes,
    temperature_reduite,
    avertissements,
) -> str:
    """Une seule relance si le style est en français. Sinon, un avertissement."""
    if not contient_francais(prompt_style):
        return prompt_style
    _carnet(client, "Relance (style anglais) : le style n'est pas entièrement en anglais.")
    try:
        reponse = _completer(
            client,
            _messages_avec_note(messages, NOTE_STYLE_ANGLAIS),
            temperature,
            max_tokens,
            annule,
            "relance_style_anglais",
        )
    except ErreurIA:
        _avertir_une_fois(avertissements, AVERTISSEMENT_STYLE_FRANCAIS)
        return prompt_style
    relu = nettoyer_style(_memoriser(reponse, usages, etapes, "style", temperature_reduite))
    if not (relu or "").strip():
        _avertir_une_fois(avertissements, AVERTISSEMENT_STYLE_FRANCAIS)
        return prompt_style
    if contient_francais(relu):
        _avertir_une_fois(avertissements, AVERTISSEMENT_STYLE_FRANCAIS)
    return relu


def _controler_balises_anglaises(
    texte,
    client,
    messages,
    temperature,
    max_tokens,
    annule,
    usages,
    etapes,
    temperature_reduite,
    avertissements,
    nom: str = "paroles",
) -> str:
    """Une seule relance si une ligne de balises est en français."""
    if not balises_contiennent_du_francais(texte):
        return texte
    _carnet(
        client,
        "Relance (balises anglaises) : une balise entre crochets contient du français.",
    )
    try:
        reponse = _completer(
            client,
            _messages_avec_note(messages, NOTE_BALISES_ANGLAISES),
            temperature,
            max_tokens,
            annule,
            "relance_balises_anglaises",
        )
    except ErreurIA:
        _avertir_une_fois(avertissements, AVERTISSEMENT_BALISES_FRANCAISES)
        return texte
    relu = nettoyer_paroles(_memoriser(reponse, usages, etapes, nom, temperature_reduite))
    if not (relu or "").strip():
        _avertir_une_fois(avertissements, AVERTISSEMENT_BALISES_FRANCAISES)
        return texte
    if balises_contiennent_du_francais(relu):
        _avertir_une_fois(avertissements, AVERTISSEMENT_BALISES_FRANCAISES)
    return relu


def _filet_voix_instrumentale(projet, prompt_style: str, avertissements: list[str]) -> str:
    if not getattr(projet, "instrumental", False):
        return prompt_style
    propre, retire = retirer_mentions_de_voix(prompt_style)
    if retire:
        _avertir_une_fois(avertissements, AVERTISSEMENT_VOIX_INSTRUMENTALE)
    return propre


def _sans_gabarit(texte: str, nettoyer) -> str:
    if not contient_gabarit(texte):
        return texte
    return nettoyer(retirer_gabarits(texte))


def _relancer_si_besoin(
    texte: str,
    exclude: str,
    client,
    messages,
    temperature: float,
    max_tokens: int,
    annule,
    usages,
    etapes,
    temperature_reduite,
    nom: str,
    nettoyer,
) -> str:
    """Une seule nouvelle tentative si la sortie enfreint une exclusion ou un gabarit."""
    if not _a_reprendre(texte, exclude):
        return texte
    motifs = []
    if contient_terme_exclu(texte, exclude):
        motifs.append("terme exclu")
    if contient_gabarit(texte):
        motifs.append("passage entre chevrons")
    if motifs:
        _carnet(client, "Relance (exclusion) : " + ", ".join(motifs) + ".")
    try:
        reponse = _completer(
            client,
            _messages_avec_rappel(messages, texte, exclude),
            temperature,
            max_tokens,
            annule,
            "relance_exclusion",
        )
    except ErreurIA:
        return _sans_gabarit(texte, nettoyer)
    relu = nettoyer(_memoriser(reponse, usages, etapes, nom, temperature_reduite))
    return _sans_gabarit(relu, nettoyer)


def _produire_style(projet, client, etape, annule, consigne: str = ""):
    usages: list[dict] = []
    etapes: list[str] = []
    avertissements: list[str] = []
    temperature_reduite: list[bool] = []
    limite = max_caracteres_style()
    messages = messages_style(projet, consigne)
    _garder(annule)
    _dire(etape, "Style…")
    reponse_style = _completer(
        client, messages, projet.temperature, MAX_TOKENS_STYLE, annule, "style"
    )
    prompt_style = nettoyer_style(
        _memoriser(reponse_style, usages, etapes, "style", temperature_reduite)
    )
    style_incomplet = reponse_style.tronquee

    if len(prompt_style) > limite:
        _dire(etape, "Raccourcissement du style…")
        try:
            _garder(annule)
            reponse_courte = _completer(
                client,
                messages_compression_style(prompt_style),
                TEMPERATURE_COMPRESSION,
                MAX_TOKENS_STYLE,
                annule,
                "compression",
            )
            compresse = nettoyer_style(
                _memoriser(reponse_courte, usages, etapes, "compression", temperature_reduite)
            )
            if compresse:
                prompt_style = compresse
                style_incomplet = reponse_courte.tronquee
        except Annulation:
            prompt_style = _couper_style(prompt_style, limite, avertissements)
            _signaler_style_coupe(style_incomplet, avertissements)
            prompt_style = _filet_voix_instrumentale(projet, prompt_style, avertissements)
            prompt_style = _poser_formule_langues(projet, prompt_style, limite, avertissements)
            return prompt_style, usages, etapes, avertissements, temperature_reduite
        except ErreurIA:
            avertissements.append(
                "La version courte du style n'a pas pu être demandée. "
                "Le style a été raccourci localement."
            )
        if len(prompt_style) > limite:
            prompt_style = _couper_style(prompt_style, limite, avertissements)
    if style_incomplet:
        avertissements.append(
            "Le prompt de style semble coupé (plafond de tokens atteint)."
        )
    prompt_style = _relancer_si_besoin(
        prompt_style,
        exclusions_du_projet(projet),
        client,
        messages,
        projet.temperature,
        MAX_TOKENS_STYLE,
        annule,
        usages,
        etapes,
        temperature_reduite,
        "style",
        nettoyer_style,
    )
    if len(prompt_style) > limite:
        prompt_style = _couper_style(prompt_style, limite, avertissements)
    prompt_style = _controler_style_anglais(
        prompt_style,
        client,
        messages,
        projet.temperature,
        MAX_TOKENS_STYLE,
        annule,
        usages,
        etapes,
        temperature_reduite,
        avertissements,
    )
    prompt_style = _filet_voix_instrumentale(projet, prompt_style, avertissements)
    if len(prompt_style) > limite:
        prompt_style = _couper_style(prompt_style, limite, avertissements)
    prompt_style = _poser_formule_langues(projet, prompt_style, limite, avertissements)
    return prompt_style, usages, etapes, avertissements, temperature_reduite


def _produire_paroles(projet, client, prompt_style: str, etape, annule):
    usages: list[dict] = []
    etapes: list[str] = []
    avertissements: list[str] = []
    temperature_reduite: list[bool] = []
    etait_vide = not projet.structure
    _garder(annule)
    _dire(etape, "Paroles…")
    style_pour_paroles = prompt_style if projet.enrichir_paroles_style else ""
    plafond = max_tokens_longueur(projet.longueur)
    reponse = _completer(
        client,
        messages_paroles(projet, style_pour_paroles),
        projet.temperature,
        plafond,
        annule,
        "paroles",
    )
    paroles = nettoyer_paroles(
        _memoriser(reponse, usages, etapes, "paroles", temperature_reduite)
    )
    paroles = _relancer_si_besoin(
        paroles,
        exclusions_du_projet(projet),
        client,
        messages_paroles(projet, style_pour_paroles),
        projet.temperature,
        plafond,
        annule,
        usages,
        etapes,
        temperature_reduite,
        "paroles",
        nettoyer_paroles,
    )
    paroles = _controler_balises_anglaises(
        paroles,
        client,
        messages_paroles(projet, style_pour_paroles),
        projet.temperature,
        plafond,
        annule,
        usages,
        etapes,
        temperature_reduite,
        avertissements,
    )
    if etait_vide:
        noms = noms_de_sections(paroles)
        if noms:
            projet.structure = [Section(nom=nom) for nom in noms]
    if reponse.tronquee:
        avertissements.append(
            "Les paroles semblent coupées (plafond de tokens atteint)."
        )
    paroles = mettre_en_forme_paroles(paroles, projet)
    return paroles, usages, etapes, avertissements, temperature_reduite, plafond


def _produire_structure_instrumentale(projet, client, prompt_style: str, etape, annule):
    """Balises de sections, sans chant. Repli : la liste des sections déjà connues."""
    usages: list[dict] = []
    etapes: list[str] = []
    avertissements: list[str] = []
    temperature_reduite: list[bool] = []
    etait_vide = not projet.structure
    _garder(annule)
    _dire(etape, "Paroles…")
    style_pour_paroles = prompt_style if projet.enrichir_paroles_style else ""
    plafond = max_tokens_longueur(projet.longueur)
    reponse = _completer(
        client,
        messages_structure_instrumentale(projet, style_pour_paroles),
        projet.temperature,
        plafond,
        annule,
        "structure_instrumentale",
    )
    brut = nettoyer_paroles(
        _memoriser(reponse, usages, etapes, "paroles", temperature_reduite)
    )
    paroles, retirees = garder_lignes_balises(brut)
    avertissements.extend(retirees)
    visible = paroles if paroles.strip() else brut
    if _a_reprendre(visible, exclusions_du_projet(projet)):
        brut = _relancer_si_besoin(
            visible,
            exclusions_du_projet(projet),
            client,
            messages_structure_instrumentale(projet, style_pour_paroles),
            projet.temperature,
            plafond,
            annule,
            usages,
            etapes,
            temperature_reduite,
            "paroles",
            nettoyer_paroles,
        )
        paroles, retirees = garder_lignes_balises(brut)
        avertissements.extend(retirees)
    avant = paroles
    paroles = _controler_balises_anglaises(
        paroles,
        client,
        messages_structure_instrumentale(projet, style_pour_paroles),
        projet.temperature,
        plafond,
        annule,
        usages,
        etapes,
        temperature_reduite,
        avertissements,
    )
    if paroles is not avant:
        paroles, retirees = garder_lignes_balises(paroles)
        avertissements.extend(retirees)
    if not paroles.strip():
        paroles = paroles_instrumentales(projet.structure)
        avertissements.append(
            "La structure instrumentale n'a pas pu être lue. "
            "La liste des sections a été utilisée à la place."
        )
    if etait_vide:
        noms = noms_de_sections(paroles)
        if noms:
            projet.structure = [Section(nom=nom) for nom in noms]
    if reponse.tronquee:
        avertissements.append(
            "Les paroles semblent coupées (plafond de tokens atteint)."
        )
    return paroles, usages, etapes, avertissements, temperature_reduite, plafond


def _besoin_traduction(projet) -> bool:
    return a_besoin_de_traduction(projet)


def _retablir_vocalises(projet, paroles: str, morceau: _Morceau) -> _Morceau:
    indices = indices_vocalises(projet)
    if indices and morceau.texte:
        morceau.texte = garder_sections_vocales(paroles, morceau.texte, indices)
    return morceau


def _texte_blocs(blocs) -> str:
    return "\n".join(bloc.texte for bloc in blocs)


def _recoller_francais(originaux, traduction: str, indices: set[int]) -> str:
    """Les blocs français d'origine reviennent tels quels. Le reste est la traduction."""
    traduits = list(decouper_sections(traduction))
    sorties: list[str] = []
    for index, bloc in enumerate(originaux):
        if index in indices:
            sorties.append(bloc.texte)
            continue
        if not traduits:
            sorties.append(bloc.texte)
            continue
        nouveau = traduits.pop(0)
        vides = 0
        for ligne in reversed(bloc.lignes):
            if ligne.strip():
                break
            vides += 1
        lignes = [*nouveau.prefixe, *nouveau.lignes]
        while lignes and not lignes[-1].strip():
            lignes.pop()
        lignes.extend("" for _ in range(vides))
        sorties.append("\n".join(lignes))
    return "\n".join(sorties)


def _produire_traduction(
    client, paroles: str, plafond: int, annule, exclude: str = "", projet=None
) -> _Morceau:
    originaux = decouper_sections(paroles)
    indices = indices_deja_en_francais(projet, paroles) if projet is not None else set()
    plan_mixte = None
    avertissement_voix = ""
    if originaux and indices and len(indices) == len(originaux):
        return _Morceau(texte=paroles)
    if projet is not None and a_traduction_mixte(projet):
        source_mixte, plan_mixte, avertissement_voix = preparer_traduction_mixte(projet, paroles)
        source = source_mixte
        if not (source or "").strip():
            return _Morceau(texte=paroles, avertissement=avertissement_voix or None)
    elif originaux and indices:
        source = _texte_blocs(
            [bloc for index, bloc in enumerate(originaux) if index not in indices]
        )
    else:
        source = paroles
        indices = set()
    try:
        reponse = _completer(
            client,
            messages_traduction(source),
            TEMPERATURE_TRADUCTION,
            plafond,
            annule,
            "traduction",
        )
    except ErreurIA as erreur:
        return _Morceau(
            avertissement=(
                f"La traduction automatique a échoué ({erreur}). "
                "Paroles et style conservés."
            )
        )
    avertissement = None
    if reponse.tronquee:
        avertissement = "La traduction semble coupée (plafond de tokens atteint)."
    texte = aligner_balises(source, reponse.texte or "")
    usages_locaux = [reponse.usage] if reponse.usage else []
    etapes_locales: list[str] = ["traduction"] if reponse.tronquee else []
    temperatures = [True] if reponse.temperature_reduite else []
    if _a_reprendre(texte, exclude):
        texte = _relancer_si_besoin(
            texte,
            exclude,
            client,
            messages_traduction(source),
            TEMPERATURE_TRADUCTION,
            plafond,
            annule,
            usages_locaux,
            etapes_locales,
            temperatures,
            "traduction",
            lambda brut: aligner_balises(source, brut),
        )
        if etapes_locales and avertissement is None:
            avertissement = "La traduction semble coupée (plafond de tokens atteint)."
    if plan_mixte is not None:
        texte = recoller_traduction_mixte(plan_mixte, texte)
    elif indices:
        texte = _recoller_francais(originaux, texte, indices)
    if avertissement_voix:
        avertissement = (
            f"{avertissement} {avertissement_voix}".strip()
            if avertissement
            else avertissement_voix
        )
    return _Morceau(
        texte=texte,
        usage=(
            reponse.usage
            if len(usages_locaux) == 1 and usages_locaux[0] is reponse.usage
            else sommer_usages(usages_locaux)
        ),
        etape="traduction" if etapes_locales else None,
        avertissement=avertissement,
        temperature=bool(temperatures),
    )


def _produire_titre(
    projet,
    client,
    annule,
    consigne: str = "",
    *,
    type_appel: str = "titre",
    paroles: str = "",
) -> _Morceau:
    messages = messages_titre(projet, consigne, paroles)
    try:
        reponse = _completer(
            client,
            messages,
            TEMPERATURE_TITRE,
            MAX_TOKENS_TITRE,
            annule,
            type_appel,
        )
    except ErreurIA:
        return _Morceau(
            avertissement="Le titre n'a pas pu être généré. Paroles et style conservés."
        )
    avertissement = None
    if reponse.tronquee:
        avertissement = "Le titre semble coupé (plafond de tokens atteint)."
    texte = nettoyer_titre(reponse.texte or "")
    usages_locaux = [reponse.usage] if reponse.usage else []
    etapes_locales: list[str] = ["titre"] if reponse.tronquee else []
    temperatures = [True] if reponse.temperature_reduite else []
    if _a_reprendre(texte, exclusions_du_projet(projet)):
        texte = _relancer_si_besoin(
            texte,
            exclusions_du_projet(projet),
            client,
            messages,
            TEMPERATURE_TITRE,
            MAX_TOKENS_TITRE,
            annule,
            usages_locaux,
            etapes_locales,
            temperatures,
            "titre",
            nettoyer_titre,
        )
        if etapes_locales and avertissement is None:
            avertissement = "Le titre semble coupé (plafond de tokens atteint)."
    return _Morceau(
        texte=texte,
        usage=(
            reponse.usage
            if len(usages_locaux) == 1 and usages_locaux[0] is reponse.usage
            else sommer_usages(usages_locaux)
        ),
        etape="titre" if etapes_locales else None,
        avertissement=avertissement,
        temperature=bool(temperatures),
    )


def _appliquer_morceau(morceau: _Morceau | None, usages, etapes, avertissements, temperature_reduite) -> str:
    if morceau is None:
        return ""
    if morceau.usage:
        usages.append(morceau.usage)
    if morceau.etape:
        etapes.append(morceau.etape)
    if morceau.avertissement:
        avertissements.append(morceau.avertissement)
    if morceau.temperature:
        temperature_reduite.append(True)
    return morceau.texte


def _couper_en_gardant_formule(texte: str, formule: str, limite: int, avertissements: list[str]) -> str:
    """Le tag de langues reste, et il compte dans la limite de caractères."""
    message = "Le prompt de style dépassait 1000 caractères et a été raccourci."
    if len(texte) <= limite:
        return texte
    if message not in avertissements:
        avertissements.append(message)
    if len(formule) >= limite:
        return limiter_caracteres(formule, limite)
    corps = texte
    position = corps.casefold().rfind(formule.casefold())
    if position >= 0:
        corps = (corps[:position] + corps[position + len(formule) :]).strip(" ,")
    budget = limite - len(formule) - 2
    if budget <= 0:
        return formule[:limite]
    corps = limiter_caracteres(corps, budget)
    if not corps:
        return formule
    return corps.rstrip(" ,") + ", " + formule


def _poser_formule_langues(projet, prompt_style: str, limite: int, avertissements: list[str]) -> str:
    formule = formule_langues_style(projet)
    if not formule:
        return prompt_style
    texte = prompt_style or ""
    if formule.casefold() not in texte.casefold():
        texte = texte.rstrip() + (", " if texte.strip() else "") + formule
    if len(texte) <= limite:
        return texte
    return _couper_en_gardant_formule(texte, formule, limite, avertissements)


def _couper_style(prompt_style: str, limite: int, avertissements: list[str]) -> str:
    if len(prompt_style) <= limite:
        return prompt_style
    avertissements.append(
        "Le prompt de style dépassait 1000 caractères et a été raccourci."
    )
    return limiter_caracteres(prompt_style, limite)


def _signaler_style_coupe(style_incomplet: bool, avertissements: list[str]) -> None:
    if not style_incomplet:
        return
    message = "Le prompt de style semble coupé (plafond de tokens atteint)."
    if message not in avertissements:
        avertissements.append(message)


def _en_parallele(travaux: list[tuple[str, object]]) -> dict:
    resultats = {}
    annulation = None
    with ThreadPoolExecutor(max_workers=len(travaux)) as pool:
        futurs = {pool.submit(travail): nom for nom, travail in travaux}
        for futur in as_completed(futurs):
            nom = futurs[futur]
            try:
                resultats[nom] = futur.result()
            except Annulation as erreur:
                annulation = erreur
    if annulation is not None and not resultats:
        raise annulation
    return resultats


def _avertir_temperature(client, temperature_reduite, avertissements) -> None:
    if temperature_reduite:
        plafond = client.config.get("temperature_max")
        avertissements.append(
            f"La température a été ramenée à {plafond} pour {client.nom} "
            "(maximum accepté par ce fournisseur)."
        )


def _avertir_vides(
    avertissements,
    *,
    paroles=None,
    prompt_style=None,
    titre=None,
    generer_titre=False,
) -> None:
    vides = []
    if paroles is not None and not (paroles or "").strip():
        vides.append("les paroles")
    if prompt_style is not None and not (prompt_style or "").strip():
        vides.append("le prompt de style")
    if generer_titre and titre is not None and not (titre or "").strip():
        vides.append("le titre")
    if vides:
        avertissements.append(
            "Résultat vide pour : "
            + ", ".join(vides)
            + ". Vérifiez le fournisseur/la clé API puis réessayez."
        )


def _refuser_si_vide(avertissements: list[str]) -> None:
    if any(message.startswith("Résultat vide pour") for message in avertissements):
        raise ErreurIA("\n".join(avertissements))


def _resultat(projet, client, paroles, prompt_style, traduction, titre, usages, etapes, avertissements) -> ResultatGeneration:
    if (paroles or "").strip():
        for message in avertir_phrases_absentes(
            getattr(projet, "theme", ""),
            paroles,
            getattr(projet, "consigne_assistant", ""),
        ):
            _avertir_une_fois(avertissements, message)
    usage = sommer_usages(usages)
    return ResultatGeneration(
        paroles=paroles,
        prompt_style=prompt_style,
        traduction=traduction,
        titre_chanson=titre,
        theme=projet.theme,
        style_musical=projet.style_musical(),
        usage=usage,
        cout_usd=arrondir_cout(calculer_cout(client.config, usage)),
        avertissements=avertissements,
        etapes_tronquees=etapes,
        fournisseur=client.nom,
        modele=client.config.get("modele") or "",
    )


def _suite(projet, client, paroles, plafond, etape, annule, parallele, usages, etapes, avertissements, temperature_reduite):
    """Traduction et titre. Le troisième valeur dit si l'arrêt est arrivé au milieu."""
    traduction = ""
    titre = ""
    try:
        besoin_traduction = _besoin_traduction(projet)
        if parallele and besoin_traduction and projet.generer_titre:
            _dire(etape, "Traduction et titre…")
            obtenus = _en_parallele(
                [
                    (
                        "traduction",
                        lambda: _retablir_vocalises(
                            projet,
                            paroles,
                            _produire_traduction(
                                client, paroles, plafond, annule, exclusions_du_projet(projet), projet
                            ),
                        ),
                    ),
                    ("titre", lambda: _produire_titre(projet, client, annule, paroles=paroles)),
                ]
            )
            traduction = _appliquer_morceau(
                obtenus.get("traduction"), usages, etapes, avertissements, temperature_reduite
            )
            titre = _appliquer_morceau(
                obtenus.get("titre"), usages, etapes, avertissements, temperature_reduite
            )
            incomplet = "traduction" not in obtenus or "titre" not in obtenus
            return traduction, titre, bool(incomplet and _arrete(annule))
        if besoin_traduction:
            _dire(etape, "Traduction…")
            traduction = _appliquer_morceau(
                _retablir_vocalises(
                    projet,
                    paroles,
                    _produire_traduction(
                        client, paroles, plafond, annule, exclusions_du_projet(projet), projet
                    ),
                ),
                usages,
                etapes,
                avertissements,
                temperature_reduite,
            )
        if projet.generer_titre:
            if _arrete(annule):
                return traduction, titre, True
            _dire(etape, "Titre…")
            titre = _appliquer_morceau(
                _produire_titre(projet, client, annule, paroles=paroles),
                usages,
                etapes,
                avertissements,
                temperature_reduite,
            )
        return traduction, titre, False
    except Annulation:
        return traduction, titre, True


def generer_progressif(projet: Projet, client, *, etape=None, annule=None, parallele: bool = False) -> ResultatGeneration:
    """Comme generer. Le titre et la traduction partent ensemble si parallele est vrai."""
    exiger_saisie(projet)
    prompt_style, usages, etapes, avertissements, temperature_reduite = _produire_style(
        projet, client, etape, annule
    )
    traduction = ""
    titre = ""
    paroles = ""
    arrete = False
    plafond = max_tokens_longueur(projet.longueur)
    if _arrete(annule) and not (prompt_style or "").strip():
        raise Annulation()
    if projet.instrumental:
        try:
            paroles, u, e, a, t, plafond = _produire_structure_instrumentale(
                projet, client, prompt_style, etape, annule
            )
            usages.extend(u)
            etapes.extend(e)
            avertissements.extend(a)
            temperature_reduite.extend(t)
        except Annulation:
            arrete = True
    elif _arrete(annule):
        arrete = True
    else:
        try:
            paroles, u, e, a, t, plafond = _produire_paroles(
                projet, client, prompt_style, etape, annule
            )
            usages.extend(u)
            etapes.extend(e)
            avertissements.extend(a)
            temperature_reduite.extend(t)
        except Annulation:
            arrete = True
    if not arrete and _arrete(annule):
        arrete = True
    if not arrete:
        traduction, titre, arrete = _suite(
            projet,
            client,
            paroles,
            plafond,
            etape,
            annule,
            parallele,
            usages,
            etapes,
            avertissements,
            temperature_reduite,
        )
    if arrete:
        _avertir_arret(avertissements)
    else:
        _avertir_vides(
            avertissements,
            paroles=paroles,
            prompt_style=prompt_style,
            titre=titre,
            generer_titre=projet.generer_titre,
        )
    _avertir_temperature(client, temperature_reduite, avertissements)
    return _resultat(
        projet, client, paroles, prompt_style, traduction, titre, usages, etapes, avertissements
    )


def generer(projet: Projet, client) -> ResultatGeneration:
    return generer_progressif(projet, client)


def regenerer_style(projet: Projet, client, *, etape=None, annule=None, consigne: str = "") -> ResultatGeneration:
    """Nouveau prompt de style. Les paroles déjà écrites ne sont pas refaites."""
    exiger_saisie(projet)
    prompt_style, usages, etapes, avertissements, temperature_reduite = _produire_style(
        projet, client, etape, annule, consigne
    )
    _avertir_temperature(client, temperature_reduite, avertissements)
    _avertir_vides(avertissements, prompt_style=prompt_style)
    _refuser_si_vide(avertissements)
    if _arrete(annule):
        _avertir_arret(avertissements)
    resultat = _resultat(
        projet, client, "", prompt_style, "", "", usages, etapes, avertissements
    )
    resultat.paroles = ""
    return resultat


def regenerer_paroles(projet: Projet, client, prompt_style: str, *, etape=None, annule=None) -> ResultatGeneration:
    """Nouvelles paroles, puis traduction si besoin. Le style et le titre restent."""
    exiger_saisie(projet)
    if projet.instrumental:
        paroles, usages, etapes, avertissements, temperature_reduite, _plafond = (
            _produire_structure_instrumentale(projet, client, prompt_style, etape, annule)
        )
        _avertir_temperature(client, temperature_reduite, avertissements)
        _avertir_vides(avertissements, paroles=paroles)
        _refuser_si_vide(avertissements)
        if _arrete(annule):
            _avertir_arret(avertissements)
        return _resultat(
            projet, client, paroles, prompt_style, "", "", usages, etapes, avertissements
        )
    paroles, usages, etapes, avertissements, temperature_reduite, plafond = _produire_paroles(
        projet, client, prompt_style, etape, annule
    )
    _avertir_temperature(client, temperature_reduite, avertissements)
    _avertir_vides(avertissements, paroles=paroles)
    _refuser_si_vide(avertissements)
    traduction = ""
    arrete = False
    if _besoin_traduction(projet):
        if _arrete(annule):
            arrete = True
        else:
            try:
                _dire(etape, "Traduction…")
                traduction = _appliquer_morceau(
                    _retablir_vocalises(
                        projet,
                        paroles,
                        _produire_traduction(
                            client, paroles, plafond, annule, exclusions_du_projet(projet), projet
                        ),
                    ),
                    usages,
                    etapes,
                    avertissements,
                    temperature_reduite,
                )
            except Annulation:
                arrete = True
    if arrete:
        _avertir_arret(avertissements)
    return _resultat(
        projet, client, paroles, prompt_style, traduction, "", usages, etapes, avertissements
    )


_MESSAGE_SECTIONS = (
    "Aucune section demandée n'a été renvoyée. Les paroles n'ont pas changé."
)
_MESSAGE_MOTS = (
    "La retouche d'interprétation a changé des mots. Elle est refusée, "
    "les paroles n'ont pas changé."
)


def _uniques(messages) -> list[str]:
    vus: list[str] = []
    for message in messages or []:
        if message and message not in vus:
            vus.append(message)
    return vus


def _traduire_retouche(projet, client, paroles, plafond, etape, annule, usages, etapes, avertissements, temperature_reduite) -> str:
    if not _besoin_traduction(projet) or not (paroles or "").strip():
        return ""
    if _arrete(annule):
        _avertir_arret(avertissements)
        return ""
    try:
        _dire(etape, "Traduction…")
        return _appliquer_morceau(
            _retablir_vocalises(
                projet,
                paroles,
                _produire_traduction(
                    client, paroles, plafond, annule, exclusions_du_projet(projet), projet
                ),
            ),
            usages,
            etapes,
            avertissements,
            temperature_reduite,
        )
    except Annulation:
        _avertir_arret(avertissements)
        return ""


def retoucher_paroles(
    projet,
    client,
    paroles_actuelles: str,
    sections,
    consigne: str,
    prompt_style: str = "",
    *,
    structure=None,
    etape=None,
    annule=None,
) -> ResultatGeneration:
    """Réécrit les sections visées. Le code recolle le reste, caractère pour caractère."""
    _garder(annule)
    originaux, cibles, ordre, reecrire = _plan_sections(
        paroles_actuelles or "", sections, structure
    )
    if not originaux and not ordre:
        raise ErreurIA(_MESSAGE_SECTIONS)
    usages: list = []
    etapes: list[str] = []
    avertissements: list[str] = []
    temperature_reduite: list[bool] = []
    plafond = max_tokens_longueur(projet.longueur)
    if ordre is not None and not cibles:
        texte, notes, ok = integrer_structure(originaux, ordre, "", [])
        avertissements.extend(_uniques(notes))
        if not ok:
            raise ErreurIA(_MESSAGE_SECTIONS)
        from ..core.voix_proposition import sections_fusionnees

        projet.structure = sections_fusionnees(projet.structure, structure, projet=projet)
        traduction = _traduire_retouche(
            projet, client, texte, plafond, etape, annule,
            usages, etapes, avertissements, temperature_reduite,
        )
        return _resultat(
            projet, client, texte, prompt_style or "", traduction, "",
            usages, etapes, avertissements,
        )
    _dire(etape, "Retouche…")
    messages = messages_retouche_paroles(
        projet,
        paroles_actuelles or "",
        cibles,
        consigne or "",
        prompt_style or "",
    )
    reponse = _completer(
        client, messages, projet.temperature, plafond, annule, "retouche_paroles"
    )
    brut = nettoyer_paroles(_memoriser(reponse, usages, etapes, "paroles", temperature_reduite))
    brut = _relancer_si_besoin(
        brut,
        exclusions_du_projet(projet),
        client,
        messages,
        projet.temperature,
        plafond,
        annule,
        usages,
        etapes,
        temperature_reduite,
        "paroles",
        nettoyer_paroles,
    )
    if getattr(projet, "instrumental", False):
        brut, notes = filtrer_chant_des_blocs(brut)
        avertissements.extend(_uniques(notes))
    avant = brut
    brut = _controler_balises_anglaises(
        brut,
        client,
        messages,
        projet.temperature,
        plafond,
        annule,
        usages,
        etapes,
        temperature_reduite,
        avertissements,
    )
    if brut is not avant and getattr(projet, "instrumental", False):
        brut, notes = filtrer_chant_des_blocs(brut)
        avertissements.extend(_uniques(notes))
    if ordre is not None:
        texte, notes, ok = integrer_structure(originaux, ordre, brut, reecrire)
    else:
        texte, notes, ok = recoller_sections(originaux, brut, cibles)
    avertissements.extend(_uniques(notes))
    if not ok:
        raise ErreurIA(_MESSAGE_SECTIONS)
    if ordre is not None:
        from ..core.voix_proposition import sections_fusionnees

        projet.structure = sections_fusionnees(projet.structure, structure, projet=projet)
    _avertir_vides(avertissements, paroles=texte)
    _refuser_si_vide(avertissements)
    traduction = _traduire_retouche(
        projet, client, texte, plafond, etape, annule,
        usages, etapes, avertissements, temperature_reduite,
    )
    if _arrete(annule):
        _avertir_arret(avertissements)
    return _resultat(
        projet, client, texte, prompt_style or "", traduction, "",
        usages, etapes, avertissements,
    )


def _jetons_balises(ligne: str) -> list[str]:
    """Morceaux de la ligne de balises, sans le premier crochet (le nom de section)."""
    groupes = re.findall(r"\[([^\]\n]+)\]", ligne or "")
    if len(groupes) <= 1:
        return []
    jetons: list[str] = []
    for groupe in groupes[1:]:
        for part in groupe.split(","):
            propre = " ".join(part.split())
            if propre:
                jetons.append(propre)
    return jetons


def _pli_balise(texte: str) -> str:
    return " ".join(str(texte or "").split()).casefold()


def _noms_exacts(jeton: str, table: dict) -> list[str]:
    """Libellés dont la balise anglaise est le jeton entier, casse et espaces mis à part."""
    cible = _pli_balise(jeton)
    if not cible:
        return []
    return [nom for nom, tag in table.items() if _pli_balise(tag) == cible]


def _ajoute_une_precision(nom: str, jeton: str) -> bool:
    """Vrai si le libellé ajoute, entre parenthèses, une précision absente de la balise."""
    cible = _pli_balise(jeton)
    for contenu in re.findall(r"\(([^)]*)\)", nom or ""):
        precision = _pli_balise(contenu)
        if precision and precision not in cible:
            return True
    return False


def _homonymes_balise() -> set[str]:
    brut = structure_catalogue().get("balises_homonymes") or []
    return {_pli_balise(item) for item in brut if _pli_balise(item)}


def _ligne_instrumentale(ligne: str) -> bool:
    groupes = re.findall(r"\[([^\]\n]+)\]", ligne or "")
    if not groupes:
        return False
    return _pli_balise(groupes[0]) in {"instrumental break", "instrumental"}


# Sections où Bass, Alto et Tenor sont d'abord un instrument, quand les paroles sont « auto ».
_SECTIONS_PAUSE = frozenset({
    "intro",
    "outro",
    "instrumental break",
    "solo",
    "drop",
    "build-up",
    "breakdown",
})


def _nom_section_de_ligne(ligne: str) -> str:
    groupes = re.findall(r"\[([^\]\n]+)\]", ligne or "")
    if not groupes:
        return ""
    nom = " ".join(groupes[0].split())
    if ":" in nom:
        nom = nom.split(":", 1)[0].strip()
    return _pli_balise(re.sub(r"\s+\d+$", "", nom).strip())


def _homonyme_reste_interpretation(ligne: str, paroles: str) -> bool:
    """Bass, Alto ou Tenor sur une intro laissée en auto : c'est l'instrument."""
    if _pli_balise(paroles) != "auto":
        return False
    return _nom_section_de_ligne(ligne) in _SECTIONS_PAUSE


# Une formule libre décrit une voix seulement si elle contient l'un de ces mots.
_MOTS_VOIX = frozenset({"vocal", "vocals", "voice", "singer", "duet", "choir", "choral"})


def _mots_balise(texte: str) -> list[str]:
    decompose = unicodedata.normalize("NFKD", _pli_balise(texte))
    sans = "".join(caractere for caractere in decompose if not unicodedata.combining(caractere))
    return re.findall(r"[a-z0-9]+", sans)


# Un registre ou un rôle de chanteur reste une voix, même s'il est aussi un instrument.
_ROLES_CHANTEUR = frozenset({"lead", "bass", "alto", "tenor"})


def _mots_sonores() -> set[str]:
    """Mots d'un instrument, d'un rôle sonore ou d'un effet, forme anglaise comprise."""
    from ..core.catalogues import nom_anglais_instrument

    mots: set[str] = set()
    for nom in aplatir(instruments()):
        for forme in (nom, nom_anglais_instrument(nom)):
            for mot in _mots_balise(forme):
                if mot in _MOTS_VOIX or mot in _ROLES_CHANTEUR:
                    continue
                if len(mot) < 3 and mot != "fx" and not mot.isdigit():
                    continue
                mots.add(mot)
                if len(mot) >= 4 and mot.endswith("s") and not mot.endswith("ss"):
                    singulier = mot[:-1]
                    if singulier not in _MOTS_VOIX and singulier not in _ROLES_CHANTEUR:
                        mots.add(singulier)
    return mots


def _nomme_une_voix(jeton: str) -> bool:
    """Vrai si le jeton décrit une voix qui chante, pas un instrument, un son ou un effet.

    Il faut un mot de voix entier. Un instrument, un rôle sonore ou un effet
    du catalogue, y compris sa forme anglaise, laisse le jeton parmi les mots
    libres. Un registre de chanteur (lead, bass, alto, tenor) ne compte pas.
    """
    mots = _mots_balise(jeton)
    if not any(mot in _MOTS_VOIX for mot in mots):
        return False
    sonores = _mots_sonores()
    return not any(mot in sonores for mot in mots)


def champs_depuis_balises(ligne: str, *, instrumentale: bool = False, paroles: str = "") -> dict:
    """Voix, débit, intensité, ambiance et interprétation lus sur la ligne de balises.

    Un jeton ne devient une voix, une façon de chanter ou une intensité que s'il
    est exactement une balise du catalogue. Une balise partagée par une façon de
    chanter devient cette façon, pas une voix.     Une voix qui ajoute une précision
    absente de la balise n'est pas retenue : elle va dans la voix libre. Une
    autre formule n'y va que si elle décrit une voix qui chante : un mot de
    voix, et aucun instrument ni rôle sonore du catalogue. Les autres mots
    libres gardent leur place : un seul va dans l'interprétation, le premier
    de plusieurs va dans l'ambiance.
    Bass, Alto et Tenor seuls sont une voix sur une section chantée, et restent
    dans l'interprétation sur une section instrumentale. Sur une intro, un outro,
    un solo, un drop ou une montée laissés en « auto », ils restent aussi
    dans l'interprétation. `vocaux` garde chaque façon, dans l'ordre lu.
    """
    catalogue = structure_catalogue()
    homonymes = _homonymes_balise()
    sans_chant = bool(instrumentale) or _ligne_instrumentale(ligne)
    voix: list[str] = []
    vocal = ""
    vocaux: list[str] = []
    intensite = ""
    libres: list[str] = []
    nommees: list[str] = []
    tags_voix = catalogue["tags_voix"]
    for jeton in _jetons_balises(ligne):
        facons = _noms_exacts(jeton, catalogue["tags_vocal"])
        toutes = _noms_exacts(jeton, tags_voix)
        voix_candidates = [nom for nom in toutes if not _ajoute_une_precision(nom, jeton)]
        intensites = _noms_exacts(jeton, catalogue["tags_intensite"])
        if len(facons) == 1:
            if facons[0] not in vocaux:
                vocaux.append(facons[0])
            if not vocal:
                vocal = facons[0]
            continue
        if len(facons) > 1 or len(voix_candidates) > 1 or (voix_candidates and intensites):
            if _nomme_une_voix(jeton):
                nommees.append(jeton)
            else:
                libres.append(jeton)
            continue
        if len(voix_candidates) == 1:
            if _pli_balise(jeton) in homonymes and (
                sans_chant or _homonyme_reste_interpretation(ligne, paroles)
            ):
                libres.append(jeton)
                continue
            nom = voix_candidates[0]
            if nom not in voix:
                voix.append(nom)
            continue
        if toutes and not voix_candidates:
            nommees.append(jeton)
            continue
        if len(intensites) == 1:
            if not intensite:
                intensite = intensites[0]
            continue
        if _nomme_une_voix(jeton):
            nommees.append(jeton)
            continue
        libres.append(jeton)
    ambiance = ""
    interpretation = ""
    if len(libres) == 1:
        interpretation = libres[0]
    elif libres:
        ambiance = libres[0]
        interpretation = ", ".join(libres[1:])
    return {
        "voix": voix,
        "vocal": vocal,
        "vocaux": vocaux,
        "intensite": intensite,
        "ambiance": ambiance,
        "interpretation": interpretation,
        "voix_libre": ", ".join(nommees),
    }


def voix_depuis_balises(ligne: str) -> list[str]:
    """Retrouve les voix du catalogue citées sur la ligne de balises."""
    return list(champs_depuis_balises(ligne)["voix"])


def _mots_corps(bloc) -> list[str]:
    return _MOTS.findall("\n".join(bloc.lignes[1:]))


def _elements_voix_libre(texte: str) -> list[str]:
    return [" ".join(part.split()) for part in str(texte or "").split(",") if part.strip()]


def _identites_catalogue(texte: str) -> set[str]:
    """Le libellé français et la balise anglaise du catalogue, pour le même élément."""
    bas = _pli_balise(texte)
    if not bas:
        return set()
    identites = {bas}
    catalogue = structure_catalogue()
    for table in (
        catalogue.get("tags_vocal") or {},
        catalogue.get("tags_voix") or {},
        catalogue.get("tags_timbre") or {},
        catalogue.get("tags_intensite") or {},
    ):
        for nom, tag in table.items():
            noms = {_pli_balise(nom), _pli_balise(tag)}
            noms.discard("")
            if bas in noms:
                identites |= noms
    return identites


def _deja_dans_voix_libre(libre: str, ajout: str) -> bool:
    voulu = _identites_catalogue(ajout)
    if not voulu:
        return True
    for element in _elements_voix_libre(libre):
        if _identites_catalogue(element) & voulu:
            return True
    return False


def _ajouter_voix_libre(section, formule: str) -> None:
    """Ajoute chaque élément entier encore absent. Le texte déjà écrit reste."""
    for ajout in _elements_voix_libre(formule):
        libre = " ".join(str(section.voix_libre or "").split())
        if not libre:
            section.voix_libre = ajout
        elif not _deja_dans_voix_libre(libre, ajout):
            section.voix_libre = f"{libre}, {ajout}"


def _etiquette_voix(nom: str) -> str:
    tag = (structure_catalogue().get("tags_voix") or {}).get(nom) or ""
    return " ".join(str(tag or nom).split())


def _qui_cite_correspond(nom: str, projet, citees: list[str]) -> bool:
    voulu = {_pli_balise(nom)}
    tag = (structure_catalogue().get("tags_voix") or {}).get(nom) or ""
    if _pli_balise(tag):
        voulu.add(_pli_balise(tag))
    cites = {_pli_balise(cle) for cle in citees}
    for voix in getattr(projet, "voix", None) or []:
        if _pli_balise(voix.cle) not in cites:
            continue
        qui = _pli_balise(voix.qui)
        if qui and qui in voulu:
            return True
    return False


def _poser_interpretation(projet, _originaux, paires) -> list[str]:
    """Aligne la section. Retourne les voix relues exactement, sans toucher au morceau."""
    lues: list[str] = []
    compteurs: dict[str, int] = {}
    for bloc, nouveau in paires:
        if nouveau is None or not nouveau.lignes:
            continue
        cle = cle_section(bloc.nom)
        rang = compteurs.get(cle, 0)
        compteurs[cle] = rang + 1
        vu = 0
        for section in projet.structure or []:
            if cle_section(section.nom) != cle:
                continue
            if vu != rang:
                vu += 1
                continue
            champs = champs_depuis_balises(
                balises_entete(nouveau.lignes),
                instrumentale=section.paroles == "instrumental"
                or _pli_balise(section.nom) in {"instrumental break", "instrumental"},
                paroles=section.paroles or "auto",
            )
            citees = [cle for cle in (section.voix_citees or []) if str(cle).strip()]
            exception = not list(getattr(projet, "voix", None) or []) and not citees
            if exception:
                if champs["voix"]:
                    section.voix = list(champs["voix"])
                    for nom in champs["voix"]:
                        if nom not in lues:
                            lues.append(nom)
            else:
                for nom in champs["voix"]:
                    if not _qui_cite_correspond(nom, projet, citees):
                        _ajouter_voix_libre(section, _etiquette_voix(nom))
                orphelines = orphelines_initiales(
                    section,
                    list(projet.voix or []),
                    list(getattr(projet, "ensemble", None) or []),
                )
                section.voix = voix_de_section(
                    list(projet.voix or []),
                    list(section.voix_citees or []),
                    list(getattr(projet, "ensemble", None) or []),
                    orphelines,
                )
            if champs["vocal"]:
                section.vocal = champs["vocal"]
            if champs["intensite"]:
                section.intensite = champs["intensite"]
            if champs["ambiance"]:
                section.ambiance = champs["ambiance"]
            if champs["interpretation"]:
                section.interpretation = champs["interpretation"]
            if champs.get("voix_libre"):
                _ajouter_voix_libre(section, champs["voix_libre"])
            for facon in (champs.get("vocaux") or [])[1:]:
                _ajouter_voix_libre(section, tag_anglais(facon) or facon)
            break
    return lues


def retoucher_interpretation(
    projet,
    client,
    paroles_actuelles: str,
    sections,
    consigne: str,
    prompt_style: str = "",
    *,
    traduction: str = "",
    etape=None,
    annule=None,
) -> ResultatGeneration:
    """Change la ligne de balises. Le texte hors balises doit rester mot pour mot."""
    _garder(annule)
    connus = [section.nom for section in (projet.structure or [])]
    originaux = decouper_sections(paroles_actuelles or "", sections_connues=connus)
    if not originaux:
        raise ErreurIA(_MESSAGE_MOTS)
    _dire(etape, "Retouche…")
    usages: list = []
    etapes: list[str] = []
    avertissements: list[str] = []
    temperature_reduite: list[bool] = []
    messages = messages_retouche_interpretation(
        paroles_actuelles or "", sections, consigne or ""
    )
    reponse = _completer(
        client,
        messages,
        projet.temperature,
        MAX_TOKENS_INTERPRETATION,
        annule,
        "retouche_interpretation",
    )
    brut = nettoyer_paroles(_memoriser(reponse, usages, etapes, "paroles", temperature_reduite))
    brut = _controler_balises_anglaises(
        brut,
        client,
        messages,
        projet.temperature,
        MAX_TOKENS_INTERPRETATION,
        annule,
        usages,
        etapes,
        temperature_reduite,
        avertissements,
    )
    recus: dict[str, list] = {}
    for bloc in decouper_sections(brut, sections_connues=connus):
        recus.setdefault(cle_section(bloc.nom), []).append(bloc)
    cibles = {cle_section(str(nom)) for nom in (sections or []) if cle_section(str(nom))}
    toutes = not cibles
    paires = []
    for bloc in originaux:
        cle = cle_section(bloc.nom)
        if not toutes and cle not in cibles:
            paires.append((bloc, None))
            continue
        file = recus.get(cle) or []
        if not file:
            raise ErreurIA(_MESSAGE_MOTS)
        if cle == "chorus":
            nouveau = file[0]
        else:
            nouveau = file.pop(0)
        if not nouveau.lignes or _mots_corps(nouveau) != _mots_corps(bloc):
            raise ErreurIA(_MESSAGE_MOTS)
        paires.append((bloc, nouveau))
    if not any(nouveau is not None for _bloc, nouveau in paires):
        raise ErreurIA(_MESSAGE_MOTS)
    sorties = []
    for bloc, nouveau in paires:
        if nouveau is None:
            sorties.append(bloc.texte)
        else:
            corps = bloc.lignes[1:]
            lignes = [*bloc.prefixe, nouveau.lignes[0], *corps]
            sorties.append("\n".join(lignes))
    texte = "\n".join(sorties)
    traduction_alignee = aligner_balises(texte, traduction) if (traduction or "").strip() else ""
    anciennes = [
        (
            section,
            list(section.voix),
            section.vocal,
            section.ambiance,
            section.intensite,
            section.interpretation,
            section.voix_libre,
        )
        for section in (projet.structure or [])
    ]
    anciens_types = list(projet.voix_types)
    try:
        lues = _poser_interpretation(projet, originaux, paires)
        style = prompt_style or ""
        if _tout_le_morceau(originaux, sections) and not getattr(projet, "instrumental", False):
            citees = any(section.voix_citees for section in (projet.structure or []))
            if projet.voix and citees:
                poser_champs_derives(projet)
            else:
                for nom in lues:
                    if nom not in projet.voix_types:
                        projet.voix_types.append(nom)
            produit, u, e, a, t = _produire_style(
                projet, client, etape, annule, consigne or ""
            )
            usages.extend(u)
            etapes.extend(e)
            avertissements.extend(a)
            temperature_reduite.extend(t)
            if produit:
                style = produit
    except Exception:
        for (
            section,
            voix_section,
            vocal,
            ambiance,
            intensite,
            interpretation,
            voix_libre,
        ) in anciennes:
            section.voix = list(voix_section)
            section.vocal = vocal
            section.ambiance = ambiance
            section.intensite = intensite
            section.interpretation = interpretation
            section.voix_libre = voix_libre
        projet.voix_types = anciens_types
        raise
    return _resultat(
        projet, client, texte, style, traduction_alignee, "", usages, etapes, avertissements
    )


def retoucher_titre(
    projet,
    client,
    consigne: str = "",
    *,
    etape=None,
    annule=None,
    paroles: str = "",
) -> ResultatGeneration:
    """Nouveau titre. Les paroles et le style ne sont pas renvoyés."""
    _garder(annule)
    _dire(etape, "Titre…")
    usages: list = []
    etapes: list[str] = []
    avertissements: list[str] = []
    temperature_reduite: list[bool] = []
    titre = _appliquer_morceau(
        _produire_titre(
            projet,
            client,
            annule,
            consigne,
            type_appel="retouche_titre",
            paroles=paroles,
        ),
        usages,
        etapes,
        avertissements,
        temperature_reduite,
    )
    _avertir_vides(avertissements, titre=titre, generer_titre=True)
    _refuser_si_vide(avertissements)
    if _arrete(annule):
        _avertir_arret(avertissements)
    return _resultat(
        projet, client, "", "", "", titre, usages, etapes, avertissements
    )


def _temperature_parametres(temperature: float) -> float:
    """Le curseur de créativité ne déstabilise pas le JSON des réglages."""
    try:
        valeur = float(temperature)
    except (TypeError, ValueError):
        return TEMPERATURE_PARAMETRES
    if valeur < 0:
        return 0.0
    return min(valeur, TEMPERATURE_PARAMETRES)


def proposer_parametres(
    client,
    brief: str,
    theme: str,
    temperature: float = 0.7,
    audace: str = "équilibrée",
    *,
    annule=None,
    avec_usage: bool = False,
):
    """Demande un JSON de réglages. Retourne None si la réponse n'est pas lisible.

    Avec avec_usage, renvoie aussi les jetons : (données, usage).
    """
    if not (brief or "").strip() and not (theme or "").strip():
        raise ErreurIA("Renseignez un brief ou un thème avant le préremplissage.")
    from ..core.prompts import messages_parametres

    reponse = client.completer(
        messages_parametres(brief, theme, audace),
        temperature=_temperature_parametres(temperature),
        max_tokens=MAX_TOKENS_PARAMETRES,
        json_mode=True,
        annule=annule,
        type_appel="proposer_reglages",
    )
    data = extraire_json(reponse.texte)
    if isinstance(data, dict):
        from ..core.parametres_ia import ajuster_intention_voix

        data = ajuster_intention_voix(data, " ".join(part for part in (brief, theme) if part))
    if avec_usage:
        return data, reponse.usage
    return data


def generer_et_enregistrer(projet: Projet, client, dossier, horloge=None):
    """Génère puis écrit la sauvegarde automatique."""
    resultat = generer(projet, client)
    moment = horloge() if horloge else datetime.now()
    titre = titre_pour_sauvegarde(resultat.theme or projet.theme, resultat.titre_chanson, moment)
    nom = sauvegarder_prompt(dossier, projet, resultat, titre, moment=moment)
    resultat.fichier_auto = nom
    return resultat, nom
