"""Titre et traduction ensemble, et arrêt entre deux étapes. Aucun réseau."""

import threading
import time

import pytest

from suno_prompt.providers.erreurs import Annulation
from suno_prompt.providers.generation import generer_progressif, regenerer_paroles
from suno_prompt.providers.transport import ReponseBrute

from .fakes import FauxTransport, client_pour, projet_valide


def test_annulation_apres_le_style():
    transport = FauxTransport().preparer("style, night").preparer("paroles qui ne doivent pas partir")
    appels = {"n": 0}
    envoyer = transport.envoyer

    def compte(requete):
        appels["n"] += 1
        return envoyer(requete)

    transport.envoyer = compte
    resultat = generer_progressif(
        projet_valide(),
        client_pour("OpenAI", transport),
        annule=lambda: appels["n"] >= 1,
    )
    assert appels["n"] == 1
    assert resultat.prompt_style == "style, night"
    assert resultat.paroles == ""
    assert any("déjà reçu" in message for message in resultat.avertissements)


def test_annulation_avant_tout_appel():
    transport = FauxTransport().preparer("style qui ne doit pas partir")
    with pytest.raises(Annulation):
        generer_progressif(
            projet_valide(),
            client_pour("OpenAI", transport),
            annule=lambda: True,
        )
    assert transport.requetes == []


def test_annulation_apres_les_paroles_garde_le_texte():
    transport = (
        FauxTransport()
        .preparer("style, night")
        .preparer("[Verse]\nhello")
        .preparer("traduction qui ne doit pas partir")
    )
    appels = {"n": 0}
    envoyer = transport.envoyer

    def compte(requete):
        appels["n"] += 1
        return envoyer(requete)

    transport.envoyer = compte
    resultat = generer_progressif(
        projet_valide(langue="Anglais", generer_titre=True),
        client_pour("OpenAI", transport),
        annule=lambda: appels["n"] >= 2,
    )
    assert appels["n"] == 2
    assert resultat.prompt_style == "style, night"
    assert resultat.paroles == "[Verse]\nhello"
    assert resultat.traduction == ""
    assert resultat.titre_chanson == ""
    assert any("déjà reçu" in message for message in resultat.avertissements)


def test_annulation_du_titre_conserve_la_traduction():
    classe = {"titre": False}

    class Transport:
        def envoyer(self, requete):
            contenu = requete.messages[-1]["content"]
            if "Propose un titre" in contenu:
                classe["titre"] = True
                raise Annulation()
            if "Paroles à traduire" in contenu:
                texte = "bonjour"
            elif "Écris les paroles" in contenu:
                texte = "[Verse]\nhello"
            else:
                texte = "style, night"
            return ReponseBrute(
                texte=texte,
                prompt_tokens=10,
                completion_tokens=4,
                total_tokens=14,
                finish_reason="stop",
                usage_present=True,
            )

    resultat = generer_progressif(
        projet_valide(langue="Anglais", generer_titre=True),
        client_pour("OpenAI", Transport()),
        annule=lambda: classe["titre"],
        parallele=True,
    )
    assert resultat.prompt_style == "style, night"
    assert resultat.paroles == "[Verse]\nhello"
    assert resultat.traduction == "bonjour"
    assert resultat.titre_chanson == ""
    assert any("déjà reçu" in message for message in resultat.avertissements)


def test_traduction_et_titre_partent_ensemble():
    class Transport:
        def __init__(self):
            self.lock = threading.Lock()
            self.actif = 0
            self.max_actif = 0

        def envoyer(self, requete):
            contenu = requete.messages[-1]["content"]
            parallele = "Paroles à traduire" in contenu or "Propose un titre" in contenu
            if parallele:
                with self.lock:
                    self.actif += 1
                    self.max_actif = max(self.max_actif, self.actif)
                time.sleep(0.2)
                with self.lock:
                    self.actif -= 1
            if "Paroles à traduire" in contenu:
                texte = "traduction française"
            elif "Propose un titre" in contenu:
                texte = "Nuit d'été"
            elif "Écris les paroles" in contenu:
                texte = "[Verse]\nsummer night"
            else:
                texte = "hardstyle, night"
            return ReponseBrute(
                texte=texte,
                prompt_tokens=10,
                completion_tokens=4,
                total_tokens=14,
                finish_reason="stop",
                usage_present=True,
            )

    transport = Transport()
    resultat = generer_progressif(
        projet_valide(langue="Anglais", generer_titre=True),
        client_pour("OpenAI", transport),
        parallele=True,
    )
    assert resultat.prompt_style == "hardstyle, night"
    assert "[Verse]" in resultat.paroles
    assert resultat.traduction == "traduction française"
    assert resultat.titre_chanson == "Nuit d'été"
    assert transport.max_actif >= 2
    assert resultat.usage["total_tokens"] == 56


def test_regenerer_paroles_instrumentales_appelle_la_structure():
    transport = FauxTransport().preparer(
        "[Intro] [soft pads, low]\n[Verse] [pulse, restrained]\n"
    )
    resultat = regenerer_paroles(
        projet_valide(instrumental=True),
        client_pour("OpenAI", transport),
        "style deja la",
    )
    assert len(transport.requetes) == 1
    assert "aucune ligne chantée" in transport.requetes[0].messages[0]["content"].lower()
    assert resultat.paroles.startswith("[Intro]")
    assert "[soft pads, low]" in resultat.paroles
    assert resultat.prompt_style == "style deja la"
    assert resultat.traduction == ""
