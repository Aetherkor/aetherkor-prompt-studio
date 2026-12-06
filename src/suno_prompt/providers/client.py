"""Client d'un fournisseur : relances, message en français, aucun appel si la clé manque."""

from __future__ import annotations

import time

from ..core.catalogues import obtenir_fournisseur
from ..core.modeles import ReponseIA
from .erreurs import Annulation, ErreurIA, ErreurTransport
from .secrets import CoffreMemoire, resoudre_cle
from .transport import Requete, TransportOpenAI

DELAIS_RELANCE = (1, 2, 4)


class ClientIA:
    def __init__(self, nom: str, config: dict, transport, pause=None, tentatives: int = 3):
        self.nom = nom
        self.config = config
        self.transport = transport
        self.pause = pause or time.sleep
        self.tentatives = tentatives
        self.journal = None
        self.carnet = None

    def noter_carnet(self, message: str) -> None:
        """Note locale, séparée du journal des coûts. Une erreur d'écriture est ignorée."""
        carnet = self.carnet
        if carnet is None or not (message or "").strip():
            return
        try:
            carnet(message)
        except Exception:
            return

    def __repr__(self) -> str:
        return f"ClientIA({self.nom})"

    def completer(
        self,
        messages,
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
        annule=None,
        type_appel: str = "",
    ) -> ReponseIA:
        try:
            reponse = self._avec_relances(messages, temperature, max_tokens, json_mode, annule)
        except Annulation:
            self._noter(type_appel, None, "annulé")
            raise
        except ErreurIA as erreur:
            if annule is not None and annule():
                self._noter(type_appel, None, "annulé")
                raise Annulation() from None
            # Un fournisseur qui refuse seulement le mode JSON est relancé une fois sans.
            if json_mode and erreur.json_non_supporte:
                try:
                    reponse = self._avec_relances(
                        messages, temperature, max_tokens, False, annule
                    )
                except Annulation:
                    self._noter(type_appel, None, "annulé")
                    raise
                except ErreurIA:
                    self._noter(type_appel, None, "erreur")
                    raise
            else:
                self._noter(type_appel, None, "erreur")
                raise
        self._noter(type_appel, reponse.usage, "ok")
        return reponse

    def _noter(self, type_appel: str, usage, issue: str) -> None:
        journal = self.journal
        if journal is None:
            return
        try:
            config = self.config if isinstance(self.config, dict) else {}
            journal.noter_appel(
                type_appel=type_appel,
                fournisseur=self.nom or "",
                modele=str(config.get("modele") or ""),
                usage=usage,
                config=config,
                issue=issue,
            )
        except Exception:
            return

    def _avec_relances(self, messages, temperature, max_tokens, json_mode, annule=None) -> ReponseIA:
        derniere = None
        for essai in range(self.tentatives):
            if annule is not None and annule():
                raise Annulation()
            try:
                return self._une_fois(messages, temperature, max_tokens, json_mode)
            except ErreurIA as erreur:
                derniere = erreur
                if annule is not None and annule():
                    raise Annulation() from None
                if not erreur.temporaire or essai == self.tentatives - 1:
                    if erreur.temporaire and self.tentatives > 1:
                        raise ErreurIA(
                            f"{erreur.message} Plusieurs essais ont échoué.",
                            temporaire=True,
                            code=erreur.code,
                        ) from None
                    raise
                delai = DELAIS_RELANCE[essai] if essai < len(DELAIS_RELANCE) else DELAIS_RELANCE[-1]
                self.pause(delai)
                if annule is not None and annule():
                    raise Annulation() from None
        raise derniere

    def _une_fois(self, messages, temperature, max_tokens, json_mode) -> ReponseIA:
        temperature_envoyee = float(temperature)
        plafond = self.config.get("temperature_max")
        reduite = False
        if plafond is not None and temperature_envoyee > float(plafond):
            temperature_envoyee = float(plafond)
            reduite = True
        extra = None
        if self.config.get("desactiver_thinking"):
            extra = {"thinking": {"type": "disabled"}}
        requete = Requete(
            api=self.config.get("api") or "chat",
            modele=self.config["modele"],
            messages=messages,
            temperature=temperature_envoyee,
            max_tokens=max_tokens,
            json_mode=json_mode,
            extra_body=extra,
            raisonnement=self.config.get("raisonnement") or None,
            store=self.config.get("store"),
        )
        try:
            brute = self.transport.envoyer(requete)
        except ErreurTransport as erreur:
            raise self._traduire(erreur) from None
        usage = None
        if brute.usage_present:
            usage = {
                "prompt_tokens": brute.prompt_tokens,
                "completion_tokens": brute.completion_tokens,
                "total_tokens": brute.total_tokens,
            }
            if brute.reasoning_tokens:
                usage["reasoning_tokens"] = brute.reasoning_tokens
        return ReponseIA(
            texte=brute.texte or "",
            usage=usage,
            finish_reason=brute.finish_reason,
            temperature_reduite=reduite,
        )

    def _traduire(self, erreur: ErreurTransport) -> ErreurIA:
        nom = self.nom
        code = erreur.status
        if code in (401, 403):
            message = (
                f"Clé API refusée pour {nom}. "
                f"Vérifiez la variable {self.config['env']}."
            )
        elif code == 404:
            message = f"Modèle « {self.config['modele']} » introuvable chez {nom}."
        elif code == 429:
            message = f"Le fournisseur {nom} limite le nombre de demandes."
        elif code is not None and code >= 500:
            message = f"Le fournisseur {nom} est momentanément indisponible."
        elif erreur.temporaire:
            message = f"Connexion impossible vers {nom}. Vérifiez le réseau."
        elif code == 400:
            message = f"Le fournisseur {nom} a refusé la demande."
        else:
            message = f"Le fournisseur {nom} a renvoyé une erreur."
        return ErreurIA(
            message,
            temporaire=erreur.temporaire,
            code=code,
            json_non_supporte=erreur.json_non_supporte,
        )


def ouvrir_client(nom: str, *, coffre=None, environ=None, transport=None, pause=None, tentatives: int = 3, modele: str | None = None) -> ClientIA:
    """N'ouvre pas de connexion si la clé du fournisseur choisi est absente."""
    try:
        config = obtenir_fournisseur(nom)
    except KeyError as exc:
        raise ErreurIA(str(exc)) from None
    if modele:
        config["modele"] = modele
    cle = resoudre_cle(config["env"], coffre=coffre, environ=environ)
    if not cle:
        raise ErreurIA(
            f"Clé API introuvable pour {nom}. "
            f"Ajoutez-la dans les paramètres ou dans le fichier .env ({config['env']})."
        )
    if transport is None:
        transport = TransportOpenAI(config, cle)
    return ClientIA(nom, config, transport, pause=pause, tentatives=tentatives)


def appliquer_surcharge(client: ClientIA, surcharge: dict | None) -> ClientIA:
    """Modèle et prix choisis dans les paramètres. Le catalogue livré ne change pas."""
    if not surcharge:
        return client
    modele = str(surcharge.get("modele") or "").strip()
    if modele:
        client.config["modele"] = modele
    for cle in ("prix_prompt", "prix_completion"):
        valeur = surcharge.get(cle)
        if valeur is None or valeur == "":
            continue
        try:
            client.config[cle] = float(valeur)
        except (TypeError, ValueError):
            continue
    return client


def tester_connexion(
    nom: str,
    *,
    coffre=None,
    environ=None,
    transport=None,
    cle: str | None = None,
    modele: str | None = None,
    journal=None,
) -> str:
    """Appel très court. Une clé collée dans le champ est testée sans être enregistrée."""
    if cle and str(cle).strip():
        try:
            config = obtenir_fournisseur(nom)
        except KeyError as exc:
            raise ErreurIA(str(exc)) from None
        memoire = CoffreMemoire()
        memoire.ecrire(config["env"], str(cle).strip())
        coffre = memoire
    client = ouvrir_client(
        nom,
        coffre=coffre,
        environ=environ,
        transport=transport,
        tentatives=2,
        modele=(modele or "").strip() or None,
    )
    client.journal = journal
    client.completer(
        [{"role": "user", "content": "Réponds uniquement OK."}],
        temperature=0,
        max_tokens=16,
        type_appel="test_cle",
    )
    return f"La clé de {nom} fonctionne."
