"""Coût estimé à partir des tokens et des prix du fournisseur."""

from __future__ import annotations


def _nombre(valeur, defaut: float = 0) -> float:
    try:
        if valeur is None or valeur == "":
            return defaut
        return float(valeur)
    except (TypeError, ValueError):
        return defaut


def _jeton(usage: dict, cle: str) -> int:
    try:
        return int(usage.get(cle, 0) or 0)
    except (TypeError, ValueError):
        return 0


def sommer_usages(usages: list[dict | None]) -> dict | None:
    presents = [usage for usage in usages if isinstance(usage, dict) and usage]
    if not presents:
        return None
    resultat = {
        "prompt_tokens": sum(_jeton(usage, "prompt_tokens") for usage in presents),
        "completion_tokens": sum(_jeton(usage, "completion_tokens") for usage in presents),
        "total_tokens": sum(_jeton(usage, "total_tokens") for usage in presents),
    }
    raisonnement = sum(_jeton(usage, "reasoning_tokens") for usage in presents)
    if raisonnement:
        resultat["reasoning_tokens"] = raisonnement
    return resultat


def date_tarifs(config: dict | None) -> str:
    """Date AAAA-MM-JJ lue dans la config, ou une chaîne vide si elle est absente."""
    if not isinstance(config, dict):
        return ""
    valeur = config.get("tarifs_mis_a_jour")
    if not isinstance(valeur, str):
        return ""
    return valeur.strip()


def _texte_messages(messages) -> str:
    if isinstance(messages, str):
        return messages
    if not isinstance(messages, list):
        return ""
    morceaux = []
    for message in messages:
        if isinstance(message, dict):
            morceaux.append(str(message.get("content") or ""))
        elif isinstance(message, str):
            morceaux.append(message)
    return "".join(morceaux)


def estimer_cout(config: dict, messages, max_tokens_sortie) -> float:
    """Ordre de grandeur avant l'appel. Entrée ≈ caractères / 4, sortie ≈ moitié du plafond.

    Les prix viennent de la config (prix_prompt, prix_completion), comme calculer_cout.
    """
    if not isinstance(config, dict):
        config = {}
    entree = len(_texte_messages(messages)) / 4
    try:
        plafond = float(max_tokens_sortie)
    except (TypeError, ValueError):
        plafond = 0.0
    if plafond < 0:
        plafond = 0.0
    sortie = plafond / 2
    prix_prompt = _nombre(config.get("prix_prompt"))
    prix_completion = _nombre(config.get("prix_completion"))
    return entree / 1_000_000 * prix_prompt + sortie / 1_000_000 * prix_completion


def calculer_cout(config: dict, usage: dict | None) -> float | None:
    """Demande au prix d'entrée. Réponse et raisonnement séparé au prix de sortie.

    reasoning_tokens ne doit contenir que les jetons absents de completion_tokens.
    """
    if not isinstance(usage, dict) or not usage:
        return None
    prix_prompt = _nombre(config.get("prix_prompt"))
    prix_completion = _nombre(config.get("prix_completion"))
    sortie = _jeton(usage, "completion_tokens") + _jeton(usage, "reasoning_tokens")
    return (
        _jeton(usage, "prompt_tokens") / 1_000_000 * prix_prompt
        + sortie / 1_000_000 * prix_completion
    )


def ajouter_couts(ancien: float | None, nouveau: float | None) -> float | None:
    """Additionne deux coûts déjà chiffrés. Un coût absent laisse l'autre intact."""
    valeurs = []
    for cout in (ancien, nouveau):
        if cout is None or cout == "":
            continue
        try:
            valeurs.append(float(cout))
        except (TypeError, ValueError):
            continue
    if not valeurs:
        return None
    return arrondir_cout(sum(valeurs))


def arrondir_cout(cout: float | None) -> float | None:
    """Huit décimales, comme les sauvegardes historiques."""
    if cout is None:
        return None
    return round(cout, 8)
