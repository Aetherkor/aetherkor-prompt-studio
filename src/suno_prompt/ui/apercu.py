"""Textes d'aperçu et mise en forme du coût. Aucun widget ici."""

from __future__ import annotations

from ..core.prompts import (
    messages_paroles,
    messages_structure_instrumentale,
    messages_style,
    messages_titre,
)


def formater_messages(messages: list[dict]) -> str:
    blocs = []
    for message in messages:
        role = "Système" if message.get("role") == "system" else "Utilisateur"
        blocs.append(f"--- {role} ---\n{message.get('content') or ''}")
    return "\n\n".join(blocs)


def texte_apercu(projet, partie: str, prompt_style: str = "", paroles: str = "") -> str:
    if partie == "style":
        return formater_messages(messages_style(projet))
    if partie == "titre":
        return formater_messages(messages_titre(projet, "", paroles))
    if projet.instrumental:
        style = prompt_style if projet.enrichir_paroles_style else ""
        return formater_messages(messages_structure_instrumentale(projet, style))
    style = prompt_style if projet.enrichir_paroles_style else ""
    note = ""
    if projet.enrichir_paroles_style and not (prompt_style or "").strip():
        note = (
            "L'enrichissement est coché. Le prompt de style sera inséré ici "
            "dès qu'il aura été généré.\n\n"
        )
    return note + formater_messages(messages_paroles(projet, style))


def paquet_suno(titre: str, style: str, paroles: str) -> str:
    blocs = []
    if (titre or "").strip():
        blocs.append("Titre :\n" + titre.strip())
    blocs.append("Style :\n" + (style or "").strip())
    blocs.append("Paroles :\n" + (paroles or "").strip())
    return "\n\n".join(blocs)


def formater_cout(cout) -> str:
    if cout is None:
        return "—"
    try:
        valeur = float(cout)
    except (TypeError, ValueError):
        return "—"
    if abs(valeur) < 0.00005:
        return f"${valeur:.8f}"
    return f"${valeur:.4f}"


def _jeton(usage: dict, cle: str) -> int:
    try:
        return int(usage.get(cle, 0) or 0)
    except (TypeError, ValueError):
        return 0


def formater_usage(usage, cout) -> str:
    if not isinstance(usage, dict) or not usage:
        return "Jetons : —    Coût : —"
    total = _jeton(usage, "total_tokens")
    prompt = _jeton(usage, "prompt_tokens")
    sortie = _jeton(usage, "completion_tokens")
    raisonnement = _jeton(usage, "reasoning_tokens")
    detail = f"demande {prompt}, réponse {sortie}"
    if raisonnement:
        detail += f", raisonnement {raisonnement}"
    return (
        f"Jetons : {total} ({detail})"
        f"    —    Coût réel {formater_cout(cout)}"
    )
