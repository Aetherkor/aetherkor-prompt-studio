"""Corrections après les essais réels. Réponses d'IA factices, aucun réseau."""

from suno_prompt.core.prompts import (
    PRINCIPE_BALISES_ANGLAISES,
    messages_paroles,
    messages_retouche_paroles,
    messages_structure_instrumentale,
    messages_style,
)
from suno_prompt.providers.generation import generer, regenerer_style

from tests.fakes import FauxTransport, client_pour, projet_valide


def _client(transport):
    return client_pour("DeepSeek", transport)


def test_chaque_formule_de_voix_dans_son_mode():
    instrumental = messages_style(projet_valide(instrumental=True))
    systeme = instrumental[0]["content"]
    utilisateur = instrumental[1]["content"]
    assert "instrumental, no vocals" in systeme
    assert "instrumental, no vocals" in utilisateur
    assert "wordless vocals" not in systeme
    assert "wordless vocals" not in utilisateur
    assert PRINCIPE_BALISES_ANGLAISES in utilisateur.splitlines()[-1]
    assert "en anglais" in utilisateur.splitlines()[-1]

    vocalises = messages_style(projet_valide(voix_sans_paroles=True))
    assert "wordless vocals" in vocalises[0]["content"]
    assert "wordless vocals" in vocalises[1]["content"]
    assert "instrumental, no vocals" not in vocalises[0]["content"]
    assert "instrumental, no vocals" not in vocalises[1]["content"]

    chante = messages_style(projet_valide())[0]["content"]
    assert "wordless vocals" not in chante
    assert "instrumental, no vocals" not in chante

    assert PRINCIPE_BALISES_ANGLAISES in messages_paroles(projet_valide())[0]["content"]
    assert PRINCIPE_BALISES_ANGLAISES in messages_paroles(
        projet_valide(voix_sans_paroles=True)
    )[0]["content"]
    assert PRINCIPE_BALISES_ANGLAISES in messages_structure_instrumentale(
        projet_valide(instrumental=True)
    )[0]["content"]
    assert PRINCIPE_BALISES_ANGLAISES in messages_retouche_paroles(
        projet_valide(), "[Verse]\nbonjour", ["Verse"], "plus court"
    )[0]["content"]


def test_style_francais_declenche_une_relance():
    transport = (
        FauxTransport()
        .preparer("hardstyle euphorique, voix féminine, piano et cordes")
        .preparer("euphoric hardstyle, female vocal, piano, strings")
        .preparer("[Verse]\nbonjour")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 3
    assert resultat.prompt_style == "euphoric hardstyle, female vocal, piano, strings"
    assert "La réponse précédente" not in transport.requetes[0].messages[-1]["content"]
    rappel = transport.requetes[1].messages[-1]["content"]
    assert "La réponse précédente" in rappel
    assert "anglais" in rappel
    assert "Écris les paroles" in transport.requetes[2].messages[-1]["content"]
    assert not any("français" in note.lower() for note in resultat.avertissements)


def test_style_anglais_passe_tel_quel():
    transport = (
        FauxTransport()
        .preparer("euphoric hardstyle, female vocal, bright piano")
        .preparer("[Verse]\nbonjour la nuit")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 2
    assert resultat.prompt_style == "euphoric hardstyle, female vocal, bright piano"
    assert resultat.paroles == "[Verse]\nbonjour la nuit"
    assert "La réponse précédente" not in transport.requetes[0].messages[-1]["content"]
    assert "La réponse précédente" not in transport.requetes[1].messages[-1]["content"]
    assert PRINCIPE_BALISES_ANGLAISES in transport.requetes[0].messages[-1]["content"]
    assert PRINCIPE_BALISES_ANGLAISES in transport.requetes[1].messages[0]["content"]
    assert not any("français" in note.lower() for note in resultat.avertissements)


def test_style_francais_apres_relance_avertit():
    transport = (
        FauxTransport()
        .preparer("hardstyle euphorique, voix douce et piano")
        .preparer("toujours une voix douce et un piano mélancolique")
        .preparer("[Verse]\nbonjour")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 3
    assert "mélancolique" in resultat.prompt_style
    assert "Écris les paroles" in transport.requetes[2].messages[-1]["content"]
    assert any("français" in note.lower() for note in resultat.avertissements)
    assert any("conservé" in note.lower() for note in resultat.avertissements)


def test_balises_francaises_declenchent_une_relance():
    transport = (
        FauxTransport()
        .preparer("euphoric hardstyle, female vocal")
        .preparer("[Couplet] [voix douce]\nbonjour la nuit")
        .preparer("[Verse] [soft female vocal]\nbonjour la nuit")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 3
    assert resultat.paroles == "[Verse]\n[soft female vocal]\nbonjour la nuit"
    assert "La réponse précédente" not in transport.requetes[1].messages[-1]["content"]
    rappel = transport.requetes[2].messages[-1]["content"]
    assert "La réponse précédente" in rappel
    assert "anglais" in rappel
    assert not any("français" in note.lower() for note in resultat.avertissements)


def test_balises_francaises_apres_relance_avertit():
    transport = (
        FauxTransport()
        .preparer("euphoric hardstyle, female vocal")
        .preparer("[Couplet] [voix douce]\nbonjour la nuit")
        .preparer("[Refrain] [voix douce]\nbonjour la nuit")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 3
    assert resultat.paroles == "[Refrain]\n[voix douce]\nbonjour la nuit"
    assert any("français" in note.lower() for note in resultat.avertissements)
    assert any("conservé" in note.lower() for note in resultat.avertissements)


def test_filet_instrumental_retire_les_voix():
    transport = FauxTransport().preparer(
        "dark ambient, wordless vocals, male vocal, instrumental, no vocals, soft pads"
    )
    resultat = regenerer_style(projet_valide(instrumental=True), _client(transport))
    assert len(transport.requetes) == 1
    assert resultat.prompt_style == "dark ambient, instrumental, no vocals, soft pads"
    assert "wordless" not in resultat.prompt_style
    assert "male vocal" not in resultat.prompt_style
    assert any("voix" in note.lower() for note in resultat.avertissements)


def test_style_instrumental_sans_voix_passe_tel_quel():
    transport = FauxTransport().preparer("hardstyle, euphoric, instrumental, no vocals")
    resultat = regenerer_style(projet_valide(instrumental=True), _client(transport))
    assert len(transport.requetes) == 1
    assert resultat.prompt_style == "hardstyle, euphoric, instrumental, no vocals"
    assert not any("voix" in note.lower() for note in resultat.avertissements)


def test_paroles_bilingues_ne_declenchent_pas_de_relance():
    """Les lignes chantées ne sont pas vérifiées. Seuls le style et les balises le sont."""
    paroles = (
        "[Verse] [soft female vocal]\n"
        "bonjour la nuit\n"
        "[Chorus] [soft female vocal]\n"
        "hello the night"
    )
    transport = (
        FauxTransport()
        .preparer("dark pop, slow, female vocal")
        .preparer(paroles)
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 2
    assert resultat.prompt_style == "dark pop, slow, female vocal"
    assert resultat.paroles == (
        "[Verse]\n"
        "[soft female vocal]\n"
        "bonjour la nuit\n"
        "\n"
        "[Chorus]\n"
        "[soft female vocal]\n"
        "hello the night"
    )
    assert resultat.traduction == ""
    for requete in transport.requetes:
        assert "La réponse précédente" not in requete.messages[-1]["content"]
    assert not any("français" in note.lower() for note in resultat.avertissements)


def test_emprunt_anglais_avec_accent_ne_relance_pas():
    transport = (
        FauxTransport()
        .preparer("dark pop, café, soft piano")
        .preparer("[Verse]\nbonjour")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 2
    assert resultat.prompt_style == "dark pop, café, soft piano"
    assert "La réponse précédente" not in transport.requetes[0].messages[-1]["content"]
    assert not any("français" in note.lower() for note in resultat.avertissements)


def test_deux_mots_accentues_declenchent_une_relance():
    transport = (
        FauxTransport()
        .preparer("piano mélancolique, guitare électrique, ambiance feutrée")
        .preparer("melancholic piano, electric guitar, soft mood")
        .preparer("[Verse]\nbonjour")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 3
    assert resultat.prompt_style == "melancholic piano, electric guitar, soft mood"
    assert "La réponse précédente" not in transport.requetes[0].messages[-1]["content"]
    assert "La réponse précédente" in transport.requetes[1].messages[-1]["content"]
    assert not any("français" in note.lower() for note in resultat.avertissements)


def test_deux_emprunts_accentues_ne_relancent_pas():
    transport = (
        FauxTransport()
        .preparer("dark pop, café, naïve, soft piano")
        .preparer("[Verse]\nbonjour")
    )
    resultat = generer(projet_valide(), _client(transport))
    assert len(transport.requetes) == 2
    assert resultat.prompt_style == "dark pop, café, naïve, soft piano"
    assert "La réponse précédente" not in transport.requetes[0].messages[-1]["content"]
    assert not any("français" in note.lower() for note in resultat.avertissements)
