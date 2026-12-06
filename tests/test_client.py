"""Client : pas d'appel sans clé, relances, xAI, DeepSeek."""

import pytest

from suno_prompt.core.catalogues import obtenir_fournisseur
from suno_prompt.providers.client import ouvrir_client
from suno_prompt.providers.erreurs import ErreurIA, ErreurTransport
from suno_prompt.providers.secrets import (
    CoffreMemoire,
    appliquer_env,
    lire_fichier_env,
    resoudre_cle,
)
from suno_prompt.providers.transport import (
    Requete,
    TransportOpenAI,
    classer_exception,
)
from tests.fakes import FauxTransport, client_pour


def test_cle_absente_sans_transport():
    with pytest.raises(ErreurIA) as info:
        ouvrir_client("xAI", coffre=CoffreMemoire(), environ={})
    message = str(info.value)
    assert "XAI_API_KEY" in message
    assert "xAI" in message
    assert "sk-" not in message


def test_coffre_prioritaire_puis_environnement(tmp_path):
    coffre = CoffreMemoire()
    coffre.ecrire("XAI_API_KEY", "depuis-coffre")
    assert resoudre_cle(
        "XAI_API_KEY",
        coffre=coffre,
        environ={"XAI_API_KEY": "depuis-env"},
    ) == "depuis-coffre"
    assert resoudre_cle(
        "XAI_API_KEY",
        coffre=CoffreMemoire(),
        environ={"XAI_API_KEY": "depuis-env"},
    ) == "depuis-env"

    chemin = tmp_path / ".env"
    chemin.write_text("XAI_API_KEY=depuis-fichier\nOPENAI_API_KEY=\n", encoding="utf-8")
    assert lire_fichier_env(chemin) == {"XAI_API_KEY": "depuis-fichier"}
    environ = {"DEEPSEEK_API_KEY": "deja"}
    appliquer_env({"DEEPSEEK_API_KEY": "nouveau", "XAI_API_KEY": "ajoute"}, environ)
    assert environ["DEEPSEEK_API_KEY"] == "deja"
    assert environ["XAI_API_KEY"] == "ajoute"


def test_xai_reponses_raisonnement_bas_et_temperature_plafonnee():
    transport = FauxTransport().preparer("ok")
    client = client_pour("xAI", transport)
    reponse = client.completer(
        [{"role": "user", "content": "bonjour"}],
        temperature=1.5,
        max_tokens=64,
    )
    requete = transport.requetes[0]
    assert requete.api == "responses"
    assert requete.modele == "grok-4.7"
    assert requete.store is False
    assert requete.raisonnement == "low"
    assert requete.temperature == 1.0
    assert requete.extra_body is None
    assert reponse.temperature_reduite is True
    assert reponse.texte == "ok"


def test_deepseek_desactive_le_thinking_openai_non():
    transport = FauxTransport().preparer("ok")
    client_pour("DeepSeek", transport).completer(
        [{"role": "user", "content": "x"}], temperature=0.7, max_tokens=10
    )
    assert transport.requetes[0].extra_body == {"thinking": {"type": "disabled"}}
    assert transport.requetes[0].api == "chat"

    autre = FauxTransport().preparer("ok")
    client_pour("OpenAI", autre).completer(
        [{"role": "user", "content": "x"}], temperature=1.4, max_tokens=10
    )
    assert autre.requetes[0].extra_body is None
    assert autre.requetes[0].temperature == 1.4


def test_relance_puis_succes_et_echec_final():
    pauses = []
    transport = FauxTransport().preparer("enfin")
    transport.erreurs = [
        ErreurTransport(status=429, temporaire=True),
        ErreurTransport(status=503, temporaire=True),
    ]
    client = client_pour("Groq", transport, pause=pauses.append)
    reponse = client.completer(
        [{"role": "user", "content": "x"}], temperature=0.2, max_tokens=10
    )
    assert reponse.texte == "enfin"
    assert pauses == [1, 2]
    assert len(transport.requetes) == 3

    transport_mort = FauxTransport()
    transport_mort.erreurs = [ErreurTransport(status=429, temporaire=True)] * 3
    client_mort = client_pour("Groq", transport_mort, pause=pauses.append)
    with pytest.raises(ErreurIA) as info:
        client_mort.completer(
            [{"role": "user", "content": "x"}], temperature=0.2, max_tokens=10
        )
    assert info.value.temporaire is True
    assert "Plusieurs essais" in str(info.value)
    assert "sk-" not in str(info.value)


def test_erreur_401_sans_relance_et_repli_json():
    pauses = []
    transport = FauxTransport()
    transport.erreurs = [ErreurTransport(status=401, temporaire=False)]
    client = client_pour("xAI", transport, pause=pauses.append)
    with pytest.raises(ErreurIA) as info:
        client.completer([{"role": "user", "content": "x"}], temperature=0.2, max_tokens=10)
    assert pauses == []
    assert "Clé API refusée" in str(info.value)
    assert info.value.code == 401

    transport_json = FauxTransport().preparer("{\"theme\": \"pluie\"}")
    transport_json.erreurs = [
        ErreurTransport(status=400, temporaire=False, json_non_supporte=True)
    ]
    client_json = client_pour("OpenAI", transport_json, pause=pauses.append)
    reponse = client_json.completer(
        [{"role": "user", "content": "x"}],
        temperature=0.2,
        max_tokens=10,
        json_mode=True,
    )
    assert transport_json.requetes[0].json_mode is True
    assert transport_json.requetes[1].json_mode is False
    assert "pluie" in reponse.texte

    transport_400 = FauxTransport()
    transport_400.erreurs = [ErreurTransport(status=400, temporaire=False)]
    client_400 = client_pour("OpenAI", transport_400, pause=pauses.append)
    with pytest.raises(ErreurIA) as refus:
        client_400.completer(
            [{"role": "user", "content": "x"}],
            temperature=0.2,
            max_tokens=10,
            json_mode=True,
        )
    assert len(transport_400.requetes) == 1
    assert refus.value.json_non_supporte is False


def test_modele_introuvable():
    transport = FauxTransport()
    transport.erreurs = [ErreurTransport(status=404, temporaire=False)]
    client = client_pour("xAI", transport)
    with pytest.raises(ErreurIA) as info:
        client.completer([{"role": "user", "content": "x"}], temperature=0.2, max_tokens=10)
    assert "grok-4.7" in str(info.value)


def test_classement_des_erreurs_sdk():
    class RateLimitError(Exception):
        status_code = 429

    class APIConnectionError(Exception):
        pass

    class InternalServerError(Exception):
        status_code = 503

    assert classer_exception(RateLimitError()).temporaire is True
    assert classer_exception(APIConnectionError()).temporaire is True
    assert classer_exception(InternalServerError()).status == 503

    class RefusJson(Exception):
        status_code = 400

        def __str__(self):
            return "response_format is not supported sk-SECRET-NE-PAS-VOIR"

    class AutreRefus(Exception):
        status_code = 400

    refus_json = classer_exception(RefusJson())
    assert refus_json.json_non_supporte is True
    assert "SECRET" not in str(refus_json)
    assert classer_exception(AutreRefus()).json_non_supporte is False


class _Message:
    content = "bonjour"


class _Choix:
    message = _Message()
    finish_reason = "stop"


class _UsageChat:
    prompt_tokens = 3
    completion_tokens = 4
    total_tokens = 7


class _ReponseChat:
    choices = [_Choix()]
    usage = _UsageChat()


class _Morceau:
    type = "output_text"
    text = "salut"


class _Item:
    type = "message"
    content = [_Morceau()]


class _UsageReponses:
    input_tokens = 8
    output_tokens = 9
    total_tokens = 17


class _Details:
    reason = "max_output_tokens"


class _ReponseXAI:
    output_text = ""
    output = [_Item()]
    usage = _UsageReponses()
    status = "incomplete"
    incomplete_details = _Details()


class _FauxSDK:
    def __init__(self, reponse):
        self.appel = {}
        self._reponse = reponse
        self.chat = self
        self.completions = self
        self.responses = self

    def create(self, **kwargs):
        self.appel = kwargs
        return self._reponse


def test_transport_deepseek_et_xai_ne_laissent_pas_fuir_la_cle():
    sdk_chat = _FauxSDK(_ReponseChat())
    config = obtenir_fournisseur("DeepSeek")
    transport = TransportOpenAI(config, "sk-SECRET-NE-PAS-VOIR", fabrique_sdk=lambda: sdk_chat)
    brute = transport.envoyer(
        Requete(
            api="chat",
            modele=config["modele"],
            messages=[{"role": "user", "content": "x"}],
            temperature=0.7,
            max_tokens=100,
            extra_body={"thinking": {"type": "disabled"}},
            json_mode=True,
        )
    )
    assert sdk_chat.appel["extra_body"] == {"thinking": {"type": "disabled"}}
    assert sdk_chat.appel["response_format"] == {"type": "json_object"}
    assert sdk_chat.appel["model"] == "deepseek-v4-pro"
    assert brute.prompt_tokens == 3
    assert brute.completion_tokens == 4
    assert "SECRET" not in repr(transport)
    assert "SECRET" not in str(sdk_chat.appel)

    sdk_xai = _FauxSDK(_ReponseXAI())
    transport_xai = TransportOpenAI(
        obtenir_fournisseur("xAI"),
        "xai-SECRET",
        fabrique_sdk=lambda: sdk_xai,
    )
    brute_xai = transport_xai.envoyer(
        Requete(
            api="responses",
            modele="grok-4.7",
            messages=[{"role": "user", "content": "x"}],
            temperature=1.0,
            max_tokens=64,
            raisonnement="low",
            store=False,
        )
    )
    assert sdk_xai.appel["store"] is False
    assert sdk_xai.appel["reasoning"] == {"effort": "low"}
    assert sdk_xai.appel["max_output_tokens"] == 64
    assert sdk_xai.appel["input"][0]["content"] == "x"
    assert brute_xai.texte == "salut"
    assert brute_xai.finish_reason == "length"
    assert brute_xai.prompt_tokens == 8
    assert brute_xai.completion_tokens == 9
    assert brute_xai.reasoning_tokens == 0
    assert "SECRET" not in str(sdk_xai.appel)


def test_raisonnement_xai_compte_une_seule_fois():
    from suno_prompt.providers.transport import repartir_raisonnement

    assert repartir_raisonnement(32, 9, 151, 110) == (32, 9, 151, 110)
    assert repartir_raisonnement(100, 50, 150, 20) == (100, 50, 150, 0)
    assert repartir_raisonnement(10, 4, 0, 7) == (10, 4, 21, 7)

    class Details:
        reasoning_tokens = 110

    class Usage:
        input_tokens = 32
        output_tokens = 9
        total_tokens = 151
        output_tokens_details = Details()

    class Reponse:
        output_text = "salut"
        output = []
        usage = Usage()
        status = "completed"
        incomplete_details = None

    sdk = _FauxSDK(Reponse())
    transport = TransportOpenAI(obtenir_fournisseur("xAI"), "xai-SECRET", fabrique_sdk=lambda: sdk)
    brute = transport.envoyer(
        Requete(
            api="responses",
            modele="grok-4.7",
            messages=[{"role": "user", "content": "x"}],
            temperature=1.0,
            max_tokens=64,
            raisonnement="low",
            store=False,
        )
    )
    assert brute.prompt_tokens == 32
    assert brute.completion_tokens == 9
    assert brute.reasoning_tokens == 110
    assert brute.total_tokens == 151
    from suno_prompt.core.cout import calculer_cout

    assert calculer_cout(
        obtenir_fournisseur("xAI"),
        {
            "prompt_tokens": brute.prompt_tokens,
            "completion_tokens": brute.completion_tokens,
            "reasoning_tokens": brute.reasoning_tokens,
            "total_tokens": brute.total_tokens,
        },
    ) == pytest.approx(32 / 1_000_000 * 2 + 119 / 1_000_000 * 6)
