"""Génération simulée : ordre des appels, limites, échecs partiels."""

from datetime import datetime

import pytest

from suno_prompt.core.catalogues import max_tokens_longueur
from suno_prompt.core.modeles import Section
from suno_prompt.core.validation import ErreurSaisie
from suno_prompt.providers.erreurs import ErreurIA, ErreurTransport
from suno_prompt.providers.generation import (
    generer,
    generer_et_enregistrer,
    proposer_parametres,
    regenerer_paroles,
    regenerer_style,
)
from suno_prompt.storage.prompts import charger_prompt
from tests.fakes import FauxTransport, client_pour, projet_valide


def _systeme(requete):
    return requete.messages[0]["content"]


def test_rien_n_est_appele_si_la_saisie_est_incomplete():
    transport = FauxTransport()
    client = client_pour("OpenAI", transport)
    with pytest.raises(ErreurSaisie):
        generer(projet_valide(theme="  ", styles=[]), client)
    assert transport.requetes == []


def test_instrumental_deux_appels_style_puis_structure():
    transport = (
        FauxTransport()
        .preparer("hardstyle, euphoric, instrumental, no vocals")
        .preparer(
            "[Intro] [warm pads, soft]\n"
            "une ligne chantée\n"
            "[Verse] [soft pulse, low]\n"
        )
    )
    resultat = generer(
        projet_valide(instrumental=True),
        client_pour("OpenAI", transport),
    )
    assert len(transport.requetes) == 2
    assert "instrumental, no vocals" in _systeme(transport.requetes[0])
    assert resultat.paroles.startswith("[Intro]")
    assert "[warm pads, soft]" in resultat.paroles
    assert "chantée" not in resultat.paroles
    assert all(ligne.startswith("[") for ligne in resultat.paroles.splitlines())
    assert resultat.traduction == ""


def test_instrumental_structure_balisee_deux_appels():
    transport = (
        FauxTransport()
        .preparer("ambient, soft pads, instrumental, no vocals")
        .preparer("[Intro] [warm pads, soft]\n[Break] [distant texture, low]\n")
    )
    projet = projet_valide(instrumental=True)
    resultat = generer(projet, client_pour("OpenAI", transport))
    assert len(transport.requetes) == 2
    assert "instrumental, no vocals" in _systeme(transport.requetes[0])
    assert "aucune ligne chantée" in _systeme(transport.requetes[1]).lower()
    assert "N'ajoute, ne retire et ne fusionne aucune section" not in _systeme(
        transport.requetes[1]
    )
    assert resultat.paroles.startswith("[Intro]")
    assert "[warm pads, soft]" in resultat.paroles
    assert all(ligne.startswith("[") for ligne in resultat.paroles.splitlines())
    assert resultat.traduction == ""
    assert [section.nom for section in projet.structure] == ["Intro", "Break"]


def test_instrumental_structure_imposee_retire_une_ligne_chantee():
    transport = (
        FauxTransport()
        .preparer("style, instrumental, no vocals")
        .preparer(
            "[Intro] [warm pads, soft]\n"
            "une ligne chantée\n"
            "[Solo] [clean guitar, sparse]\n"
            "[Outro] [fade, quiet]\n"
        )
    )
    projet = projet_valide(
        instrumental=True,
        exclude="batterie",
        structure=[Section(nom="Intro"), Section(nom="Solo"), Section(nom="Outro")],
    )
    resultat = generer(projet, client_pour("OpenAI", transport))
    systeme = _systeme(transport.requetes[1])
    assert "N'ajoute, ne retire et ne fusionne aucune section" in systeme
    assert "batterie" in systeme
    assert resultat.paroles == (
        "[Intro] [warm pads, soft]\n"
        "[Solo] [clean guitar, sparse]\n"
        "[Outro] [fade, quiet]"
    )
    assert resultat.avertissements
    assert [section.nom for section in projet.structure] == ["Intro", "Solo", "Outro"]
    assert resultat.traduction == ""


def test_instrumental_repli_si_rien_d_utilisable():
    transport = FauxTransport().preparer("style tags").preparer("pas de balise du tout")
    projet = projet_valide(instrumental=True)
    resultat = generer(projet, client_pour("OpenAI", transport))
    assert resultat.paroles.startswith("[Intro]\n[Verse]")
    assert any("n'a pas pu être lue" in message for message in resultat.avertissements)


def test_enrichissement_longueur_et_titre():
    transport = (
        FauxTransport()
        .preparer("TAGSTYLEUNIQUE, mood")
        .preparer("[Verse]\nhello")
        .preparer("traduction française")
        .preparer("Summer Night")
    )
    projet = projet_valide(
        langue="Anglais",
        longueur="Longue",
        generer_titre=True,
        temperature=1.2,
        enrichir_paroles_style=True,
    )
    resultat = generer(projet, client_pour("OpenAI", transport))
    assert "TAGSTYLEUNIQUE" in _systeme(transport.requetes[1])
    assert transport.requetes[1].max_tokens == max_tokens_longueur("Longue") == 12000
    assert transport.requetes[2].max_tokens == 12000
    assert transport.requetes[2].temperature == 0.3
    assert "traducteur" in _systeme(transport.requetes[2])
    assert transport.requetes[3].temperature == 0.9
    assert transport.requetes[3].max_tokens == 64
    assert resultat.paroles == "[Verse]\nhello"
    assert resultat.traduction == "traduction française"
    assert resultat.titre_chanson == "Summer Night"


def test_sans_enrichir_le_style_n_entre_pas_dans_les_paroles():
    transport = FauxTransport().preparer("TAGSTYLEUNIQUE").preparer("paroles")
    generer(
        projet_valide(enrichir_paroles_style=False),
        client_pour("OpenAI", transport),
    )
    assert "TAGSTYLEUNIQUE" not in _systeme(transport.requetes[1])


def test_echec_de_traduction_conserve_le_reste():
    transport = FauxTransport().preparer("style ok").preparer("lyrics ok")
    transport.erreurs = [
        None,
        None,
        ErreurTransport(status=500, temporaire=True),
        ErreurTransport(status=500, temporaire=True),
        ErreurTransport(status=500, temporaire=True),
    ]
    resultat = generer(
        projet_valide(langue="Anglais"),
        client_pour("OpenAI", transport),
    )
    assert resultat.paroles == "lyrics ok"
    assert resultat.prompt_style == "style ok"
    assert resultat.traduction == ""
    assert any("traduction" in message for message in resultat.avertissements)


def test_echec_du_titre_conserve_paroles_et_style():
    transport = FauxTransport().preparer("style ok").preparer("lyrics ok")
    transport.erreurs = [
        None,
        None,
        ErreurTransport(status=400, temporaire=False),
    ]
    resultat = generer(
        projet_valide(generer_titre=True),
        client_pour("OpenAI", transport),
    )
    assert resultat.paroles == "lyrics ok"
    assert resultat.titre_chanson == ""
    assert any("titre" in message for message in resultat.avertissements)


def test_style_trop_long_puis_version_courte():
    transport = FauxTransport().preparer("x" * 1200).preparer("court, dense, mix").preparer("paroles")
    resultat = generer(projet_valide(), client_pour("OpenAI", transport))
    assert "Tu compresses" in _systeme(transport.requetes[1])
    assert resultat.prompt_style == "court, dense, mix"
    assert not any("raccourci" in message for message in resultat.avertissements)


def test_style_toujours_trop_long_est_coupe():
    trop_long = ("tag, " * 400).strip()
    transport = FauxTransport().preparer(trop_long).preparer(trop_long).preparer("paroles")
    resultat = generer(projet_valide(), client_pour("OpenAI", transport))
    assert len(resultat.prompt_style) <= 1000
    assert any("raccourci" in message for message in resultat.avertissements)


def test_reponse_coupee_signalee():
    transport = FauxTransport().preparer("style", fin="stop").preparer("paroles coupees", fin="length")
    resultat = generer(projet_valide(longueur="Courte"), client_pour("OpenAI", transport))
    assert "paroles" in resultat.etapes_tronquees
    assert any("paroles semblent coupées" in message for message in resultat.avertissements)
    assert transport.requetes[1].max_tokens == 1500


def test_xai_plafond_de_temperature_dans_la_generation():
    transport = FauxTransport().preparer("style").preparer("paroles")
    resultat = generer(
        projet_valide(temperature=1.4, fournisseur="xAI"),
        client_pour("xAI", transport),
    )
    assert transport.requetes[0].temperature == 1.0
    assert transport.requetes[0].store is False
    assert transport.requetes[0].raisonnement == "low"
    assert any("xAI" in message for message in resultat.avertissements)


def test_prefill_json_et_refus_sans_brief():
    transport = FauxTransport().preparer('blabla {"theme": "pluie", "styles": ["Pop"],}')
    data = proposer_parametres(client_pour("DeepSeek", transport), "une ballade", "", 0.7)
    assert data["theme"] == "pluie"
    assert data["styles"] == ["Pop"]
    assert transport.requetes[0].json_mode is True
    assert transport.requetes[0].temperature == 0.3
    assert transport.requetes[0].extra_body == {"thinking": {"type": "disabled"}}


def test_regeneration_vide_ne_remplace_pas():
    with pytest.raises(ErreurIA) as style:
        regenerer_style(projet_valide(), client_pour("OpenAI", FauxTransport().preparer("  ")))
    assert "le prompt de style" in str(style.value)
    with pytest.raises(ErreurIA) as paroles:
        regenerer_paroles(
            projet_valide(),
            client_pour("OpenAI", FauxTransport().preparer("")),
            "style deja la",
        )
    assert "les paroles" in str(paroles.value)


def test_prefill_plafonne_la_temperature():
    haut = FauxTransport().preparer('{"theme": "pluie"}')
    proposer_parametres(client_pour("OpenAI", haut), "brief", "thème", 1.5)
    assert haut.requetes[0].temperature == 0.3
    bas = FauxTransport().preparer('{"theme": "calme"}')
    proposer_parametres(client_pour("OpenAI", bas), "brief", "", 0.2)
    assert bas.requetes[0].temperature == 0.2


def test_sortie_est_nettoyee():
    transport = (
        FauxTransport()
        .preparer('Voici le style :\n"dark pop, slow, reverb."')
        .preparer("Voici les paroles :\n\n[Verse]\nhello")
        .preparer("Traduction :\n[Couplet]\nbonjour")
        .preparer('Titre : « Summer Night ».')
    )
    resultat = generer(
        projet_valide(langue="Anglais", generer_titre=True),
        client_pour("OpenAI", transport),
    )
    assert resultat.prompt_style == "dark pop, slow, reverb"
    assert resultat.paroles == "[Verse]\nhello"
    assert resultat.traduction == "[Verse]\nbonjour"
    assert resultat.titre_chanson == "Summer Night"

    with pytest.raises(ErreurIA):
        proposer_parametres(client_pour("DeepSeek", FauxTransport()), "  ", "  ")


def test_proposer_parametres_renvoie_l_usage_et_respecte_annule():
    from suno_prompt.providers.erreurs import Annulation

    transport = FauxTransport().preparer('{"theme": "pluie"}')
    data, usage = proposer_parametres(
        client_pour("DeepSeek", transport),
        "une ballade",
        "",
        avec_usage=True,
    )
    assert data["theme"] == "pluie"
    assert usage == {
        "prompt_tokens": 1000,
        "completion_tokens": 500,
        "total_tokens": 1500,
    }
    assert len(transport.requetes) == 1

    bloque = FauxTransport().preparer('{"theme": "pluie"}')
    with pytest.raises(Annulation):
        proposer_parametres(
            client_pour("DeepSeek", bloque),
            "une ballade",
            "",
            annule=lambda: True,
            avec_usage=True,
        )
    assert bloque.requetes == []


def test_sauvegarde_automatique(tmp_path):
    moment = datetime(2026, 10, 24, 15, 30, 1, 123456)
    transport = FauxTransport().preparer("style pop").preparer("des paroles")
    resultat, nom = generer_et_enregistrer(
        projet_valide(),
        client_pour("OpenAI", transport),
        tmp_path,
        horloge=lambda: moment,
    )
    assert nom == "20261024_153001_123456.json"
    assert resultat.fichier_auto == nom
    data = charger_prompt(tmp_path, nom)
    assert data["titre"].startswith("Auto - une nuit d'été - ")
    assert data["titre_chanson"] == ""
    assert data["paroles"] == "des paroles"
    assert data["prompt_style"] == "style pop"
    assert data["fournisseur"] == "OpenAI"
    assert data["modele"] == "gpt-4o-mini"
    assert data["favori"] is False
    assert data["cout_usd"] == resultat.cout_usd
    assert data["usage_tokens"]["prompt_tokens"] == 2000
    assert data["usage_tokens"]["completion_tokens"] == 1000


def test_sauvegarde_automatique_prend_le_titre_genere(tmp_path):
    moment = datetime(2026, 10, 24, 15, 30, 1, 123456)
    transport = FauxTransport().preparer("style pop").preparer("des paroles").preparer("Nuit d'été")
    _resultat, nom = generer_et_enregistrer(
        projet_valide(generer_titre=True),
        client_pour("OpenAI", transport),
        tmp_path,
        horloge=lambda: moment,
    )
    data = charger_prompt(tmp_path, nom)
    assert data["titre"] == "Nuit d'été"
    assert data["titre_chanson"] == "Nuit d'été"


def test_exclusion_relance_une_fois_la_partie_concernee():
    transport = (
        FauxTransport()
        .preparer("hardstyle, yell, night")
        .preparer("hardstyle, night")
        .preparer("[Verse]\nwe shouted once")
        .preparer("[Verse]\nla nuit tombe")
    )
    resultat = generer(
        projet_valide(exclude="cris"),
        client_pour("OpenAI", transport),
    )
    assert len(transport.requetes) == 4
    systeme_style = _systeme(transport.requetes[0])
    assert "Évite et exclus précisément" in systeme_style
    assert "synonymes" in systeme_style
    assert "cris" in systeme_style
    for mot in ("scream", "shout", "shouted", "yell"):
        assert mot in systeme_style
    assert "terme exclu" in transport.requetes[1].messages[-1]["content"]
    assert "La réponse précédente" not in transport.requetes[2].messages[-1]["content"]
    assert "terme exclu" in transport.requetes[3].messages[-1]["content"]
    assert resultat.prompt_style == "hardstyle, night"
    assert resultat.paroles == "[Verse]\nla nuit tombe"
    assert "yell" not in resultat.prompt_style
    assert "shouted" not in resultat.paroles


def test_gabarit_entre_chevrons_relance_une_fois_puis_disparait():
    transport = (
        FauxTransport()
        .preparer("style, night")
        .preparer("[Verse]\n<ligne chantée>\nbonjour")
        .preparer("[Verse]\nencore <voix> la")
    )
    resultat = generer(projet_valide(), client_pour("OpenAI", transport))
    assert len(transport.requetes) == 3
    assert "chevrons" in _systeme(transport.requetes[0])
    assert "chevrons" in _systeme(transport.requetes[1])
    assert "chevrons" in transport.requetes[2].messages[-1]["content"]
    assert resultat.prompt_style == "style, night"
    assert "<" not in resultat.paroles and ">" not in resultat.paroles
    assert resultat.paroles == "[Verse]\nencore la"


def test_mot_use_relance_style_paroles_et_titre():
    transport = (
        FauxTransport()
        .preparer("hardstyle, neon, night")
        .preparer("hardstyle, night")
        .preparer("[Verse]\nle néon tombe")
        .preparer("[Verse]\nla pluie tombe")
        .preparer("Neon Heart")
        .preparer("Coeur de pluie")
    )
    resultat = generer(
        projet_valide(generer_titre=True, mots_uses="néon"),
        client_pour("OpenAI", transport),
    )
    assert len(transport.requetes) == 6
    for index in (0, 2, 4):
        assert "La réponse précédente" not in transport.requetes[index].messages[-1]["content"]
        assert "néon" in _systeme(transport.requetes[index])
        assert "Évite et exclus précisément" in _systeme(transport.requetes[index])
    for index in (1, 3, 5):
        assert "terme exclu" in transport.requetes[index].messages[-1]["content"]
    assert "propres à ce morceau" in _systeme(transport.requetes[2])
    assert "n'importe quelle chanson" in _systeme(transport.requetes[4])
    assert resultat.prompt_style == "hardstyle, night"
    assert resultat.paroles == "[Verse]\nla pluie tombe"
    assert resultat.titre_chanson == "Coeur de pluie"
    assert "neon" not in resultat.prompt_style
    assert "néon" not in resultat.paroles
    assert "neon" not in resultat.titre_chanson.lower()


def test_mot_use_relance_les_balises_instrumentales():
    transport = (
        FauxTransport()
        .preparer("hardstyle, night")
        .preparer("[Drop] [neon stab]")
        .preparer("[Drop] [acid stab]")
    )
    resultat = generer(
        projet_valide(instrumental=True, mots_uses="néon"),
        client_pour("OpenAI", transport),
    )
    assert len(transport.requetes) == 3
    assert "néon" in _systeme(transport.requetes[1])
    assert "La réponse précédente" not in transport.requetes[1].messages[-1]["content"]
    assert "terme exclu" in transport.requetes[2].messages[-1]["content"]
    assert resultat.prompt_style == "hardstyle, night"
    assert resultat.paroles == "[Drop] [acid stab]"
    assert "neon" not in resultat.paroles.lower()


def test_le_prefixe_traduit_reste_devant_la_section():
    from suno_prompt.core.texte import decouper_sections
    from suno_prompt.providers.generation import _recoller_francais

    paroles = "[Groot]\nI am Groot\n[Verse 1]\nhello\n\n[Chorus]\nsing"
    resultat = _recoller_francais(
        decouper_sections(paroles),
        "[Groot]\nJe suis Groot\n[Verse 1]\nbonjour",
        {1},
    )
    assert "[Groot]\nJe suis Groot" in resultat
    assert "[Chorus]\nsing" in resultat
