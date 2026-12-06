"""Plusieurs langues dans une même chanson. Réponses d'IA factices, aucun réseau."""

import json

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from suno_prompt.core.assistant import appliquer_changements, comparer, lire_reponse_assistant
from suno_prompt.core.catalogues import max_caracteres_style
from suno_prompt.core.langues import a_besoin_de_traduction, formule_langues_style
from suno_prompt.core.modeles import Section
from suno_prompt.core.prompts import (
    messages_paroles,
    messages_retouche_paroles,
    messages_style,
    messages_titre,
)
from suno_prompt.providers.generation import generer, regenerer_style, retoucher_paroles
from suno_prompt.storage.prompts import (
    charger_prompt,
    ecrire_prompt,
    projet_depuis_enregistrement,
)
from suno_prompt.storage.reglages import projet_depuis_donnees, projet_vers_donnees
from suno_prompt.ui.structure_editeur import EditeurStructure

from tests.fakes import FauxTransport, client_pour, projet_valide


@pytest.fixture
def qapp():
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _client(transport):
    return client_pour("DeepSeek", transport)


def test_une_seule_langue_garde_la_phrase_historique():
    systeme = messages_paroles(
        projet_valide(langue="Anglais", structure=[Section(nom="Verse")]),
        "dark pop",
    )[0]["content"]
    assert "Écris les paroles uniquement en Anglais." in systeme
    utilisateur = messages_paroles(projet_valide(langue="Anglais"))[1]["content"]
    assert "Langue des paroles : Anglais" in utilisateur
    titre = messages_titre(projet_valide(langue="Anglais"))[0]["content"]
    assert "Écris le titre uniquement en Anglais." in titre


def test_ancienne_section_sans_langue_reste_vide(tmp_path):
    brut = {"nom": "Verse", "lignes": 4, "voix": ["Femme"]}
    section = Section.depuis(brut)
    assert section.langue == ""
    assert section.vers_dict()["langue"] == ""
    assert "langue" not in brut

    ancien = {
        "titre": "Vieux",
        "theme": "la mer",
        "style_musical": "Pop",
        "structure": [dict(brut)],
        "langue": "Français",
        "paroles": "[Verse]\nbonjour",
        "prompt_style": "pop",
    }
    nom = "20240102_030405_000099.json"
    ecrire_prompt(tmp_path, nom, ancien)
    chemin = tmp_path / nom
    octets = chemin.read_bytes()
    relu = charger_prompt(tmp_path, nom)
    assert "langue" not in relu["structure"][0]
    assert chemin.read_bytes() == octets
    charge = projet_depuis_enregistrement(relu)
    assert charge.structure[0].langue == ""

    session = {"theme": "la mer", "styles": ["Pop"], "structure": [dict(brut)]}
    copie = dict(session["structure"][0])
    projet, _brief = projet_depuis_donnees(session)
    assert session["structure"][0] == copie
    assert projet.structure[0].langue == ""


def test_langue_de_section_enregistree_et_editee(qapp, tmp_path):
    projet = projet_valide(structure=[Section(nom="Verse", langue="Anglais")])
    donnees = projet_vers_donnees(projet, "")
    assert donnees["structure"][0]["langue"] == "Anglais"
    relu, _brief = projet_depuis_donnees(donnees)
    assert relu.structure[0].langue == "Anglais"

    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    assert "Langue (vide = principale)" in [label.text() for label in editeur.findChildren(QLabel)]
    editeur.definir([Section(nom="Verse", lignes=4)])
    qapp.processEvents()
    assert editeur.langue.text() == ""
    editeur.langue.setText("espagnol")
    qapp.processEvents()
    assert editeur.sections()[0].langue == "Espagnol"
    editeur.langue.clear()
    qapp.processEvents()
    assert editeur.sections()[0].langue == ""


def test_repartition_par_section_et_demande_du_theme():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Anglais"),
            Section(nom="Chorus"),
        ]
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "Langue principale : Français" in systeme
    assert "[Verse] en Anglais" in systeme
    assert "langue : Anglais" in systeme
    assert "uniquement en" not in systeme
    assert "Langue principale : Français" in messages_paroles(projet)[1]["content"]

    melange = projet_valide(theme="couplets dans une langue, refrain dans une autre")
    texte = messages_paroles(melange)[0]["content"]
    assert "uniquement en" not in texte
    assert "Cette demande passe avant la langue par défaut" in texte
    assert "Langue principale : Français" in texte
    assert "dans une langue" in messages_paroles(melange)[1]["content"]


def test_assistant_accepte_une_combinaison_et_une_langue_par_section():
    texte = json.dumps(
        {
            "message": "voilà",
            "questions": [],
            "proposition": {
                "langue": "anglais et français",
                "structure": [
                    {"nom": "Verse", "langue": "Anglais"},
                    {"nom": "Chorus", "langue": "français"},
                    {"nom": "Bridge", "langue": "Klingon"},
                ],
            },
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(texte)
    assert lu.proposition["langue"] == "Anglais et Français"
    langues = [section["langue"] for section in lu.proposition["structure"]]
    assert langues == ["Anglais", "Français", ""]

    refus = lire_reponse_assistant(
        json.dumps(
            {
                "message": "voilà",
                "questions": [],
                "proposition": {"langue": "Français et Klingon", "theme": "brume"},
            },
            ensure_ascii=False,
        )
    )
    assert "langue" not in refus.proposition
    assert refus.proposition["theme"] == "brume"

    projet = projet_valide()
    changements = comparer(projet, lu.proposition)
    assert "langue" in {changement.champ for changement in changements}
    tout = appliquer_changements(projet, changements)
    assert tout.langue == "Anglais et Français"
    assert tout.langue_personnalisee is True
    assert [section.langue for section in tout.structure] == ["Anglais", "Français", ""]
    assert projet.langue == "Français"
    assert projet.structure == []


def test_traduction_recopie_les_sections_francaises():
    paroles = "[Verse] [soft]\nbonjour le quai\n\n[Chorus] [soft]\nhello night"
    transport = (
        FauxTransport()
        .preparer("dark pop, female vocal")
        .preparer(paroles)
        .preparer("[Chorus] [soft]\nsalut la nuit")
    )
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Français"),
            Section(nom="Chorus", langue="Anglais"),
        ]
    )
    resultat = generer(projet, _client(transport))
    assert len(transport.requetes) == 3
    demande = transport.requetes[2].messages[-1]["content"]
    assert "hello night" in demande
    assert "bonjour le quai" not in demande
    assert "bonjour le quai" in resultat.traduction
    assert "salut la nuit" in resultat.traduction
    assert "[Verse] [soft]" in resultat.traduction
    assert "French and English lyrics" in resultat.prompt_style
    assert len(resultat.prompt_style) <= max_caracteres_style()


def test_retouche_garde_la_langue_de_chaque_section():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Français"),
            Section(nom="Chorus", langue="Anglais"),
        ]
    )
    paroles = "[Verse]\nbonjour le quai\n[Chorus]\nhello night"
    systeme = messages_retouche_paroles(
        projet, paroles, ["Verse", "Chorus"], "plus court"
    )[0]["content"]
    assert "Garde la langue de chaque section" in systeme
    assert "[Verse] en Français" in systeme
    assert "[Chorus] en Anglais" in systeme
    assert "uniquement en" not in systeme

    refrain = messages_retouche_paroles(projet, paroles, ["Chorus"], "plus court")[0]["content"]
    assert "Écris les paroles uniquement en Anglais." in refrain

    vocalises = messages_retouche_paroles(
        projet_valide(
            structure=[
                Section(nom="Verse", langue="Français"),
                Section(nom="Chorus", langue="Anglais", paroles="vocalises", voix=["Femme"]),
            ]
        ),
        "[Chorus] [Female Vocal]\nah ah",
        ["Chorus"],
        "plus aérien",
    )[0]["content"]
    assert "uniquement en" not in vocalises

    transport = (
        FauxTransport()
        .preparer("[Chorus]\nhello the night")
        .preparer("[Chorus]\nsalut la nuit")
    )
    resultat = retoucher_paroles(
        projet, _client(transport), paroles, ["Chorus"], "plus court", "dark pop"
    )
    assert len(transport.requetes) == 2
    assert "bonjour le quai" not in transport.requetes[1].messages[-1]["content"]
    assert "bonjour le quai" in resultat.paroles
    assert "hello the night" in resultat.paroles
    assert "bonjour le quai" in resultat.traduction
    assert "salut la nuit" in resultat.traduction
    assert projet.structure[0].langue == "Français"
    assert projet.structure[1].langue == "Anglais"


def test_formule_anglaise_compte_dans_la_limite():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Français"),
            Section(nom="Chorus", langue="Anglais"),
        ]
    )
    messages = messages_style(projet)
    assert "French and English lyrics" in messages[0]["content"]
    assert "French and English lyrics" in messages[1]["content"]
    assert "compte dans la limite" in messages[1]["content"]
    assert "instrumental, no vocals" not in messages[1]["content"]

    court = regenerer_style(projet, _client(FauxTransport().preparer("dark pop, slow")))
    assert court.prompt_style == "dark pop, slow, French and English lyrics"
    assert len(court.prompt_style) <= max_caracteres_style()

    limite = max_caracteres_style()
    long = regenerer_style(
        projet, _client(FauxTransport().preparer("a" * (limite - 10)))
    )
    assert "French and English lyrics" in long.prompt_style
    assert len(long.prompt_style) <= limite
    assert any("1000" in note for note in long.avertissements)


@pytest.mark.parametrize(
    "theme",
    ["dans une autre vie", "un soldat anglais", "apprendre une autre langue"],
)
def test_expression_courante_garde_une_seule_langue(theme):
    projet = projet_valide(theme=theme)
    systeme = messages_paroles(projet)[0]["content"]
    assert "Écris les paroles uniquement en Français." in systeme
    assert "Cette demande passe avant" not in systeme
    assert "Langue des paroles : Français" in messages_paroles(projet)[1]["content"]
    assert formule_langues_style(projet) == ""
    assert not a_besoin_de_traduction(projet)


@pytest.mark.parametrize(
    "theme",
    ["couplets en français, refrain en anglais", "chanson bilingue"],
)
def test_demande_claire_donne_la_consigne_de_repartition(theme):
    systeme = messages_paroles(projet_valide(theme=theme))[0]["content"]
    assert "Cette demande passe avant la langue par défaut" in systeme
    assert "uniquement en" not in systeme


def test_theme_nomme_les_langues_du_style_et_de_la_traduction():
    projet = projet_valide(
        theme="couplets en français, refrain en anglais",
        structure=[Section(nom="Verse"), Section(nom="Chorus")],
    )
    assert formule_langues_style(projet) == "French and English lyrics"
    assert "French and English lyrics" in messages_style(projet)[1]["content"]
    assert a_besoin_de_traduction(projet)
    transport = (
        FauxTransport()
        .preparer("dark pop, night")
        .preparer("[Verse]\nbonjour\n\n[Chorus]\nhello")
        .preparer("[Verse]\nbonjour\n\n[Chorus]\nsalut")
    )
    resultat = generer(projet, _client(transport))
    assert len(transport.requetes) == 3
    demande = transport.requetes[2].messages[-1]["content"]
    assert "Paroles à traduire" in demande
    assert "bonjour" in demande
    assert "hello" in demande
    assert "French and English lyrics" in resultat.prompt_style


@pytest.mark.parametrize(
    "theme",
    [
        "une chanson sur un soldat anglais",
        "le refrain d'un marin anglais",
        "un couplet au sujet d'un lord anglais",
        "une chanson sur un français",
    ],
)
def test_nationalite_separee_de_la_chanson_reste_une_langue(theme):
    projet = projet_valide(
        theme=theme,
        structure=[Section(nom="Verse"), Section(nom="Chorus")],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "Écris les paroles uniquement en Français." in systeme
    assert "Cette demande passe avant" not in systeme
    assert formule_langues_style(projet) == ""
    assert not a_besoin_de_traduction(projet)


def test_in_language_compte_pour_le_style_et_la_traduction():
    projet = projet_valide(
        theme="chorus in English",
        structure=[Section(nom="Verse"), Section(nom="Chorus")],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "Cette demande passe avant la langue par défaut" in systeme
    assert "uniquement en" not in systeme
    assert formule_langues_style(projet) == "French and English lyrics"
    assert a_besoin_de_traduction(projet)
