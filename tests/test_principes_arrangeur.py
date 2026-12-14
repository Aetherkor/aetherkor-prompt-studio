"""Principes d'arrangeur dans les consignes de structure. Aucun appel IA."""

from suno_prompt.core.modeles import Section
from suno_prompt.core.prompts import (
    PRINCIPES_ARRANGEUR,
    messages_assistant,
    messages_parametres,
    messages_paroles,
    messages_structure_instrumentale,
)

from tests.fakes import projet_valide

_MARQUES = (
    "voyage du morceau",
    "L'intensité varie",
    "Chaque section a un rôle",
    "moment qui surprend",
    "premier moment fort",
    "progression liée au thème",
)

_STRUCTURE = [Section(nom="Intro"), Section(nom="Verse"), Section(nom="Chorus")]


def _ordre(texte: str) -> None:
    intro = texte.index("[Intro]")
    verse = texte.index("[Verse]")
    chorus = texte.index("[Chorus]")
    assert intro < verse < chorus


def test_les_principes_sont_la_quand_l_ia_cree_la_structure():
    textes = [
        messages_parametres("ballade", "pluie")[0]["content"],
        messages_assistant([], projet_valide(), "bonjour")[0]["content"],
        messages_paroles(projet_valide())[0]["content"],
        messages_paroles(projet_valide(voix_sans_paroles=True))[0]["content"],
        messages_structure_instrumentale(projet_valide(instrumental=True))[0]["content"],
    ]
    for texte in textes:
        assert PRINCIPES_ARRANGEUR in texte
        for marque in _MARQUES:
            assert marque in texte
        assert "<" not in texte and ">" not in texte


def test_les_principes_sont_absents_quand_la_structure_est_reglee():
    paroles = messages_paroles(projet_valide(structure=_STRUCTURE))[0]["content"]
    vocalises = messages_paroles(
        projet_valide(voix_sans_paroles=True, structure=_STRUCTURE)
    )[0]["content"]
    instrumental = messages_structure_instrumentale(
        projet_valide(instrumental=True, structure=_STRUCTURE)
    )[0]["content"]
    for texte in (paroles, vocalises, instrumental):
        assert PRINCIPES_ARRANGEUR not in texte
        assert "Respecte exactement cet ordre" in texte
        _ordre(texte)
    assert "N'ajoute, ne retire et ne fusionne aucune section" in paroles
    assert "N'ajoute, ne retire et ne fusionne aucune section" in instrumental


def test_plus_de_fourchette_six_a_dix():
    brief = messages_parametres("ballade", "pluie")[0]["content"]
    assistant = messages_assistant([], projet_valide(), "bonjour")[0]["content"]
    for texte in (brief, assistant):
        assert "6 à 10" not in texte
        assert "près de 6" not in texte
        assert "près de 10" not in texte
        assert "le nombre de sections suit le genre" in texte
        assert "12 ou plus" in texte


def test_une_forme_libre_instrumentale_garde_un_caractere_par_section():
    texte = messages_structure_instrumentale(
        projet_valide(instrumental=True)
    )[0]["content"]
    assert "longue suite uniforme" not in texte
    assert "Chaque section a un caractère clair" in texte
    assert "beaucoup si chacune se distingue" in texte
