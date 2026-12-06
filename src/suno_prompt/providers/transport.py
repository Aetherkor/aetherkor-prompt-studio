"""Appel HTTP via le SDK OpenAI. xAI utilise l'API Responses, les autres le chat."""

from __future__ import annotations

from dataclasses import dataclass

from .erreurs import ErreurTransport


@dataclass
class Requete:
    api: str
    modele: str
    messages: list[dict]
    temperature: float
    max_tokens: int
    json_mode: bool = False
    extra_body: dict | None = None
    raisonnement: str | None = None
    store: bool | None = None


@dataclass
class ReponseBrute:
    texte: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    finish_reason: str | None = None
    usage_present: bool = False
    # Part des jetons de raisonnement absente de completion_tokens. Zéro si déjà comprise.
    reasoning_tokens: int = 0


def _json_refuse(exc: Exception, code) -> bool:
    """Vrai seulement si le texte d'erreur parle du mode JSON. Ce texte n'est pas conservé."""
    if code != 400 and type(exc).__name__ != "BadRequestError":
        return False
    texte = str(exc).lower()
    return any(
        mot in texte
        for mot in ("response_format", "json_object", "json_schema", "json_mode", "json mode")
    )


def classer_exception(exc: Exception) -> ErreurTransport:
    """Classe une erreur du SDK sans recopier son texte (il peut citer la clé)."""
    nom = type(exc).__name__
    code = getattr(exc, "status_code", None)
    json_refuse = _json_refuse(exc, code)
    if nom in ("APITimeoutError", "APIConnectionError"):
        return ErreurTransport(status=None, temporaire=True)
    if code == 429 or nom == "RateLimitError":
        return ErreurTransport(status=429, temporaire=True)
    if code in (401, 403) or nom in ("AuthenticationError", "PermissionDeniedError"):
        return ErreurTransport(status=int(code or 401), temporaire=False)
    if code == 404 or nom == "NotFoundError":
        return ErreurTransport(status=404, temporaire=False)
    if code == 400 or nom == "BadRequestError":
        return ErreurTransport(status=400, temporaire=False, json_non_supporte=json_refuse)
    if isinstance(code, int) and code >= 500:
        return ErreurTransport(status=code, temporaire=True)
    return ErreurTransport(
        status=code if isinstance(code, int) else None,
        temporaire=False,
    )


def _lire(source, nom):
    if source is None:
        return None
    if isinstance(source, dict):
        return source.get(nom)
    return getattr(source, nom, None)


def _entier(valeur) -> int:
    try:
        return int(valeur or 0)
    except (TypeError, ValueError):
        return 0


def _raisonnement_brut(usage) -> int:
    """Lit le compteur séparé. Le texte du fournisseur n'est pas conservé."""
    for conteneur in ("output_tokens_details", "completion_tokens_details"):
        valeur = _entier(_lire(_lire(usage, conteneur), "reasoning_tokens"))
        if valeur:
            return valeur
    return _entier(_lire(usage, "reasoning_tokens"))


def repartir_raisonnement(prompt: int, completion: int, total: int, raisonnement: int) -> tuple[int, int, int, int]:
    """Sépare le raisonnement déjà compris dans la réponse de celui facturé en plus.

    xAI compte souvent ces jetons hors de output_tokens, mais dans le total.
    S'ils sont déjà dans la réponse, on ne les ajoute pas une seconde fois.
    """
    prompt = _entier(prompt)
    completion = _entier(completion)
    total = _entier(total)
    raisonnement = _entier(raisonnement)
    if raisonnement <= 0:
        if not total:
            total = prompt + completion
        return prompt, completion, total, 0
    if not total:
        return prompt, completion, prompt + completion + raisonnement, raisonnement
    ecart = total - prompt - completion
    if raisonnement <= completion and ecart < raisonnement:
        return prompt, completion, total, 0
    if ecart >= raisonnement:
        return prompt, completion, total, raisonnement
    return prompt, completion, max(total, prompt + completion + raisonnement), raisonnement


def _usage_depuis(usage, champ_prompt: str, champ_completion: str) -> tuple[int, int, int, int, bool]:
    if usage is None:
        return 0, 0, 0, 0, False
    prompt = _lire(usage, champ_prompt)
    if prompt is None:
        prompt = _lire(usage, "prompt_tokens")
    completion = _lire(usage, champ_completion)
    if completion is None:
        completion = _lire(usage, "completion_tokens")
    prompt, completion, total, raisonnement = repartir_raisonnement(
        _entier(prompt),
        _entier(completion),
        _entier(_lire(usage, "total_tokens")),
        _raisonnement_brut(usage),
    )
    return prompt, completion, total, raisonnement, True


def _texte_responses(response) -> str:
    texte = getattr(response, "output_text", None)
    if texte:
        return texte
    morceaux = []
    for item in getattr(response, "output", None) or []:
        if getattr(item, "type", None) != "message":
            continue
        for contenu in getattr(item, "content", None) or []:
            if getattr(contenu, "type", None) == "output_text" and getattr(contenu, "text", None):
                morceaux.append(contenu.text)
    return "".join(morceaux)


def _fin_responses(response) -> str | None:
    details = getattr(response, "incomplete_details", None)
    raison = getattr(details, "reason", None) if details else None
    if raison in ("max_output_tokens", "length"):
        return "length"
    if getattr(response, "status", None) == "incomplete":
        return raison or "incomplete"
    return "stop"


class TransportOpenAI:
    """Parle au SDK. La clé reste dans cet objet et n'est pas recopiée ailleurs."""

    def __init__(self, config: dict, api_key: str, fabrique_sdk=None, timeout: float | None = None):
        self._config = config
        self._api_key = api_key
        self._fabrique_sdk = fabrique_sdk
        self._timeout = float(
            timeout if timeout is not None else config.get("timeout_secondes") or 180
        )
        self._sdk = None

    def __repr__(self) -> str:
        return "TransportOpenAI(masqué)"

    def fermer(self) -> None:
        """Coupe l'appel en cours pour que Annuler ne reste pas bloqué."""
        sdk = self._sdk
        self._sdk = None
        if sdk is None:
            return
        try:
            sdk.close()
        except Exception:
            pass

    def _client(self):
        if self._sdk is None:
            if self._fabrique_sdk is not None:
                self._sdk = self._fabrique_sdk()
            else:
                from openai import OpenAI

                kwargs = {"api_key": self._api_key, "timeout": self._timeout}
                base_url = self._config.get("base_url")
                if base_url:
                    kwargs["base_url"] = base_url
                self._sdk = OpenAI(**kwargs)
        return self._sdk

    def envoyer(self, requete: Requete) -> ReponseBrute:
        try:
            if requete.api == "responses":
                return self._responses(requete)
            return self._chat(requete)
        except ErreurTransport:
            raise
        except Exception as exc:
            module = type(exc).__module__ or ""
            if module.startswith("openai") or module.startswith("httpx"):
                raise classer_exception(exc) from None
            raise

    def _chat(self, requete: Requete) -> ReponseBrute:
        kwargs = {
            "model": requete.modele,
            "temperature": requete.temperature,
            "max_tokens": requete.max_tokens,
            "messages": requete.messages,
        }
        if requete.extra_body:
            kwargs["extra_body"] = requete.extra_body
        if requete.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = self._client().chat.completions.create(**kwargs)
        choix = getattr(response, "choices", None) or []
        if not choix:
            texte = ""
            fin = None
        else:
            texte = choix[0].message.content or ""
            fin = choix[0].finish_reason
        prompt, completion, total, raisonnement, present = _usage_depuis(
            getattr(response, "usage", None), "prompt_tokens", "completion_tokens"
        )
        return ReponseBrute(texte, prompt, completion, total, fin, present, raisonnement)

    def _responses(self, requete: Requete) -> ReponseBrute:
        # store=False : les paroles ne sont pas conservées 30 jours sur les serveurs xAI.
        kwargs = {
            "model": requete.modele,
            "temperature": requete.temperature,
            "max_output_tokens": requete.max_tokens,
            "input": requete.messages,
        }
        if requete.store is not None:
            kwargs["store"] = requete.store
        if requete.raisonnement:
            kwargs["reasoning"] = {"effort": requete.raisonnement}
        if requete.json_mode:
            kwargs["text"] = {"format": {"type": "json_object"}}
        response = self._client().responses.create(**kwargs)
        prompt, completion, total, raisonnement, present = _usage_depuis(
            getattr(response, "usage", None), "input_tokens", "output_tokens"
        )
        return ReponseBrute(
            _texte_responses(response),
            prompt,
            completion,
            total,
            _fin_responses(response),
            present,
            raisonnement,
        )
