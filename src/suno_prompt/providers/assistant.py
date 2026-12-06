"""Un tour de discussion avec l'assistant. Le projet n'est jamais modifié."""

from __future__ import annotations

from ..core.assistant import ResultatAssistant, lire_reponse_assistant, raccourcir_contexte
from ..core.cout import arrondir_cout, calculer_cout, sommer_usages
from ..core.prompts import messages_assistant
from ..core.texte import extraire_json

MAX_TOKENS_ASSISTANT = 2500
TEMPERATURE_ASSISTANT = 0.5
_RAPPEL_JSON = (
    "Réponds uniquement par un objet JSON, sans Markdown. "
    "La réponse commence par { et finit par }."
)


def _temperature(valeur) -> float:
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        return TEMPERATURE_ASSISTANT
    if nombre < 0:
        return 0.0
    return min(nombre, TEMPERATURE_ASSISTANT)


def repondre_assistant(
    client,
    historique,
    projet,
    message,
    *,
    annule=None,
    questions_actives: bool = True,
    autres_questions: bool = False,
):
    """Un tour de discussion. Ne modifie jamais le projet.

    Si la réponse n'est pas un objet JSON, une seule relance demande cet objet.
    questions_actives suit le réglage. autres_questions accorde un tour en plus.
    Le thème du projet reste transmis à la lecture.
    """
    messages = messages_assistant(
        historique,
        projet,
        message,
        questions_actives=questions_actives,
        autres_questions=autres_questions,
    )
    messages, avertissement = raccourcir_contexte(
        messages, getattr(client, "config", None), getattr(client, "nom", "")
    )
    temperature = _temperature(getattr(projet, "temperature", TEMPERATURE_ASSISTANT))
    premiere = client.completer(
        messages,
        temperature=temperature,
        max_tokens=MAX_TOKENS_ASSISTANT,
        json_mode=True,
        annule=annule,
        type_appel="assistant",
    )
    usages = [premiere.usage]
    texte = premiere.texte
    tronquee = premiere.tronquee
    if not isinstance(extraire_json(texte), dict):
        suite = list(messages)
        suite.append({"role": "assistant", "content": texte or ""})
        suite.append({"role": "user", "content": _RAPPEL_JSON})
        seconde = client.completer(
            suite,
            temperature=temperature,
            max_tokens=MAX_TOKENS_ASSISTANT,
            json_mode=True,
            annule=annule,
            type_appel="assistant",
        )
        usages.append(seconde.usage)
        texte = seconde.texte
        tronquee = seconde.tronquee
    usage = usages[0] if len(usages) == 1 else sommer_usages(usages)
    avertissements = []
    if avertissement:
        avertissements.append(avertissement)
    if tronquee:
        avertissements.append("Réponse coupée, réessaie ou raccourcis ta demande.")
    config = getattr(client, "config", None) or {}
    return ResultatAssistant(
        reponse=lire_reponse_assistant(
            texte,
            message,
            getattr(projet, "theme", "") or "",
            historique,
            autres_questions=autres_questions,
        ),
        usage=usage,
        cout_usd=arrondir_cout(calculer_cout(config, usage)),
        fournisseur=getattr(client, "nom", "") or "",
        modele=str(config.get("modele") or ""),
        tronquee=bool(tronquee),
        avertissements=avertissements,
    )
