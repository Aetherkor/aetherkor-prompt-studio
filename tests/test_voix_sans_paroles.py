"""Voix sans paroles : distincte de l'instrumental. Aucun appel réseau."""

import json

import pytest

from suno_prompt.core.modeles import Projet, Section
from suno_prompt.core.parametres_ia import (
    ajuster_intention_voix,
    appliquer_parametres_ia,
    assainir_parametres,
    demande_voix_sans_paroles,
    morceau_entier_sans_mots,
)
from suno_prompt.core.prompts import (
    messages_paroles,
    messages_parametres,
    messages_structure_instrumentale,
    messages_style,
)
from suno_prompt.core.texte import garder_lignes_balises
from suno_prompt.providers.assistant import repondre_assistant
from suno_prompt.providers.generation import generer, proposer_parametres
from tests.fakes import FauxTransport, client_pour, projet_valide

PRINCIPE = "La voix est un instrument mélodique"


def _systeme(requete):
    return requete.messages[0]["content"]


def _utilisateur(requete):
    return requete.messages[1]["content"]


def test_formulations_reconnues_sans_exiger_le_mot_vocals():
    assert demande_voix_sans_paroles("voix d'homme sans paroles")
    assert demande_voix_sans_paroles("a male voice without lyrics")
    assert demande_voix_sans_paroles("wordless singing")
    assert demande_voix_sans_paroles("fredonnements")
    assert demande_voix_sans_paroles("humming")
    assert not demande_voix_sans_paroles("ambient sans paroles")
    assert not demande_voix_sans_paroles("instrumental, no vocals")
    assert morceau_entier_sans_mots("voix d'homme sans paroles")
    assert not morceau_entier_sans_mots(
        "couplet avec des paroles, et un refrain en vocalises"
    )


def test_prompt_paroles_et_style_gardent_la_voix():
    projet = projet_valide(
        voix_sans_paroles=True,
        voix_types=["Homme"],
        structure=[Section(nom="Verse", lignes=2, paroles="vocalises", voix=["Homme"])],
    )
    paroles = messages_paroles(projet)[0]["content"]
    style = messages_style(projet)
    systeme = style[0]["content"]
    utilisateur = style[1]["content"]
    assert PRINCIPE in paroles
    assert "Male Vocal" in paroles
    assert "voix sans paroles" in paroles
    assert "wordless vocals" in systeme
    assert "wordless vocals" in utilisateur
    assert "type : Homme" in utilisateur
    assert "instrumental, no vocals" not in systeme
    assert "instrumental, no vocals" not in utilisateur
    assert "no vocals" not in paroles
    assert "sans timbre de chanteur" not in systeme


def test_section_sans_paroles_dans_une_chanson_chantee():
    projet = projet_valide(
        langue="Anglais",
        voix_types=["Femme"],
        structure=[
            Section(nom="Verse", lignes=2, paroles="paroles", voix=["Femme"]),
            Section(nom="Chorus", lignes=2, paroles="vocalises", voix=["Femme"]),
        ],
    )
    paroles = messages_paroles(projet, "dark pop")[0]["content"]
    assert "voix sans paroles" in paroles
    assert "avec paroles" in paroles
    assert PRINCIPE in paroles
    assert "Female Vocal" in paroles
    assert "uniquement en Anglais" in paroles
    assert "instrumental (sans paroles)" not in paroles.split("voix sans paroles")[0]


def test_nettoyage_garde_les_lignes_vocales_et_pas_la_traduction():
    brut = "[Verse] [Male Vocal]\nah ah oh"
    retire, _avert = garder_lignes_balises(brut)
    assert "ah ah oh" not in retire

    transport = (
        FauxTransport()
        .preparer("wordless, male vocal")
        .preparer("Voici les lignes :\n\n[Verse] [Male Vocal]\nah ah oh")
    )
    projet = projet_valide(
        voix_sans_paroles=True,
        voix_types=["Homme"],
        langue="Anglais",
        structure=[Section(nom="Verse", paroles="vocalises", voix=["Homme"])],
    )
    resultat = generer(projet, client_pour("DeepSeek", transport))
    assert resultat.paroles == "[Verse]\n[Male Vocal]\nah ah oh"
    assert resultat.traduction == ""
    assert len(transport.requetes) == 2
    assert "wordless vocals" in _systeme(transport.requetes[0])
    assert "aucune ligne chantée" not in _systeme(transport.requetes[1]).lower()


def test_traduction_garde_la_section_sans_paroles():
    transport = (
        FauxTransport()
        .preparer("pop, female vocal")
        .preparer("[Verse] [Female Vocal]\ndes mots\n[Chorus] [Female Vocal]\nah ah oh")
        .preparer("[Verse] [Female Vocal]\nsome words\n[Chorus] [Female Vocal]\nla la la")
    )
    projet = projet_valide(
        langue="Anglais",
        voix_types=["Femme"],
        structure=[
            Section(nom="Verse", paroles="paroles", voix=["Femme"]),
            Section(nom="Chorus", paroles="vocalises", voix=["Femme"]),
        ],
    )
    resultat = generer(projet, client_pour("DeepSeek", transport))
    assert len(transport.requetes) == 3
    assert "some words" in resultat.traduction
    assert "ah ah oh" in resultat.traduction
    assert "la la la" not in resultat.traduction


def test_prefill_et_assistant_proposent_la_voix_sans_paroles():
    mauvaise = {
        "theme": "brume",
        "instrumental": True,
        "voix_types": [],
        "structure": [
            {"nom": "Verse", "paroles": "paroles", "voix": []},
            {"nom": "Chorus", "paroles": "instrumental", "voix": []},
        ],
    }
    transport = FauxTransport().preparer(json.dumps(mauvaise))
    data = proposer_parametres(
        client_pour("DeepSeek", transport),
        "voix d'homme sans paroles",
        "",
        0.7,
    )
    assert data["voix_sans_paroles"] is True
    assert data["instrumental"] is False
    assert data["voix_types"] == ["Homme"]
    assert [section["paroles"] for section in data["structure"]] == ["vocalises", "vocalises"]
    assert data["structure"][0]["voix"] == ["Homme"]
    systeme = _systeme(transport.requetes[0])
    assert "aucune voix" in systeme
    assert "chante des sons" in systeme
    assert "vocalises" in systeme
    assert "Verse et Chorus valent « paroles »." not in systeme

    projet = Projet()
    appliquer_parametres_ia(projet, data)
    assert projet.voix_sans_paroles is True
    assert projet.instrumental is False
    assert projet.voix_types == ["Homme"]
    assert projet.structure[0].paroles == "vocalises"
    assert projet.structure[0].voix == ["Homme"]

    reponse_modele = {
        "message": "Je propose une voix qui chante sans mots.",
        "questions": [],
        "proposition": mauvaise,
    }
    assistant = FauxTransport().preparer(json.dumps(reponse_modele))
    resultat = repondre_assistant(
        client_pour("DeepSeek", assistant),
        [],
        projet_valide(),
        "voix d'homme sans paroles",
    )
    proposition = resultat.reponse.proposition
    assert proposition["voix_sans_paroles"] is True
    assert proposition["instrumental"] is False
    assert proposition["voix_types"] == ["Homme"]
    assert [section["paroles"] for section in proposition["structure"]] == [
        "vocalises",
        "vocalises",
    ]
    consignes = _systeme(assistant.requetes[0])
    assert "aucune voix" in consignes
    assert "chante des sons" in consignes
    assert "vocals" in consignes
    assert "<voix>" not in consignes


def test_alias_sans_paroles_ne_devient_pas_instrumental():
    propre = assainir_parametres(
        {"structure": [{"nom": "Verse", "paroles": "sans paroles", "voix": ["Homme"]}]}
    )
    assert propre["structure"][0]["paroles"] == "vocalises"
    assert propre["structure"][0]["voix"] == ["Homme"]
    sans_voix = assainir_parametres(
        {
            "structure": [
                {"nom": "Intro", "paroles": "sans paroles"},
                {"nom": "Drop", "paroles": "no lyrics", "voix": []},
            ]
        }
    )
    assert [section["paroles"] for section in sans_voix["structure"]] == [
        "instrumental",
        "instrumental",
    ]
    marque = assainir_parametres(
        {"structure": [{"nom": "Intro", "paroles": "humming"}]}
    )
    assert marque["structure"][0]["paroles"] == "vocalises"
    anglais = ajuster_intention_voix(
        {"instrumental": True, "voix_types": []},
        "singing without words, male voice",
    )
    assert anglais["voix_sans_paroles"] is True
    assert anglais["instrumental"] is False
    assert anglais["voix_types"] == ["Homme"]


def test_alias_sans_paroles_utilise_les_voix_du_morceau():
    avec_voix = assainir_parametres(
        {
            "voix_types": ["Homme"],
            "structure": [
                {"nom": "Verse", "paroles": "sans paroles", "voix": []},
                {"nom": "Pre-chorus", "paroles": "no lyrics"},
                {"nom": "Intro", "paroles": "sans paroles"},
                {"nom": "Drop", "paroles": "no lyrics", "voix": []},
                {"nom": "Solo", "paroles": "sans paroles"},
                {"nom": "Build-up", "paroles": "no lyrics"},
                {"nom": "Breakdown", "paroles": "sans paroles"},
                {"nom": "Instrumental Break", "paroles": "no lyrics"},
            ],
        }
    )
    assert [section["paroles"] for section in avec_voix["structure"][:2]] == [
        "vocalises",
        "vocalises",
    ]
    assert avec_voix["structure"][0]["voix"] == ["Homme"]
    assert avec_voix["structure"][1]["voix"] == ["Homme"]
    assert [section["paroles"] for section in avec_voix["structure"][2:]] == [
        "instrumental",
        "instrumental",
        "instrumental",
        "instrumental",
        "instrumental",
        "instrumental",
    ]
    assert all(section["voix"] == [] for section in avec_voix["structure"][2:])

    morceau = assainir_parametres(
        {
            "voix_sans_paroles": True,
            "voix_types": ["Femme"],
            "structure": [
                {"nom": "Intro", "paroles": "sans paroles", "voix": []},
                {"nom": "Verse", "paroles": "no lyrics", "voix": []},
                {"nom": "Drop", "paroles": "sans paroles", "voix": []},
            ],
        }
    )
    assert [section["paroles"] for section in morceau["structure"]] == [
        "vocalises",
        "vocalises",
        "vocalises",
    ]
    assert all(section["voix"] == ["Femme"] for section in morceau["structure"])
    assert morceau == assainir_parametres(morceau)

    sans_types = assainir_parametres(
        {
            "voix_sans_paroles": True,
            "structure": [
                {"nom": "Verse", "paroles": "sans paroles", "voix": []},
                {"nom": "Drop", "paroles": "no lyrics", "voix": []},
            ],
        }
    )
    assert [section["paroles"] for section in sans_types["structure"]] == [
        "vocalises",
        "vocalises",
    ]
    assert all(section["voix"] == [] for section in sans_types["structure"])

    libre = assainir_parametres(
        {
            "voix_types": ["Homme"],
            "structure": [
                {"nom": "Intro", "paroles": "no lyrics", "voix_libre": "airy pad"},
            ],
        }
    )
    assert libre["structure"][0]["paroles"] == "vocalises"
    assert libre["structure"][0]["voix"] == []

    fredon = assainir_parametres(
        {
            "voix_types": ["Homme"],
            "structure": [{"nom": "Intro", "paroles": "humming", "voix": []}],
        }
    )
    assert fredon["structure"][0]["paroles"] == "vocalises"
    assert fredon["structure"][0]["voix"] == []


def test_instrumental_pur_inchangé():
    style = messages_style(projet_valide(instrumental=True, tempo_bpm=150))
    assert "instrumental, no vocals" in style[0]["content"]
    assert "instrumental, no vocals" in style[1]["content"]
    assert "sans timbre de chanteur" in style[0]["content"]
    assert "wordless vocals" not in style[1]["content"]
    assert style[1]["content"].count("150 BPM") == 1
    assert "Tempo demandé" not in style[1]["content"]
    structure = messages_structure_instrumentale(projet_valide(instrumental=True))[0]["content"]
    assert "aucune ligne chantée" in structure.lower()
    assert "wordless vocals" not in structure


def test_etiquette_du_contexte_musical():
    projet = projet_valide(
        voix_types=["Femme"],
        instruments=["Piano"],
        tonalite="Do",
        mode_musical="Mineur",
        signature_rythmique="4/4",
    )
    utilisateur = messages_style(projet)[1]["content"]
    assert "Contexte musical :" in utilisateur
    assert "Tonalité / signature" not in utilisateur
    assert utilisateur.count("type : Femme") == 1
    ligne = next(ligne for ligne in utilisateur.splitlines() if ligne.startswith("Contexte musical"))
    assert "Femme" not in ligne
    assert "instruments : Piano" in ligne
    assert "Instruments demandés" not in utilisateur


def test_parametres_expliquent_les_trois_cas():
    systeme = messages_parametres("voix d'homme sans paroles", "")[0]["content"]
    assert "aucune voix" in systeme
    assert "chante des sons" in systeme
    assert "vocalises" in systeme
    assert "seulement dans ce cas" in systeme


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def test_interface_section_et_reglage_global(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    combo = compositeur.structure.paroles
    assert any(combo.itemData(i) == "vocalises" for i in range(combo.count()))
    assert any(combo.itemText(i) == "voix sans paroles" for i in range(combo.count()))
    compositeur.voix_sans_paroles.setChecked(True)
    qapp.processEvents()
    assert not compositeur.groupe_voix.isHidden()
    assert compositeur.lire_projet().voix_sans_paroles is True
    assert compositeur.lire_projet().instrumental is False
    compositeur.instrumental.setChecked(True)
    qapp.processEvents()
    assert compositeur.groupe_voix.isHidden()
    assert compositeur.voix_sans_paroles.isChecked() is False
    assert compositeur.lire_projet().instrumental is True
    compositeur.close()
    qapp.processEvents()
