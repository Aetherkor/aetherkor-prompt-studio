"""Principes de vocalises dans la consigne sans mots. Aucun appel IA."""

from suno_prompt.core.modeles import Section
from suno_prompt.core.prompts import (
    PRINCIPES_VOCALISES,
    messages_paroles,
    messages_structure_instrumentale,
    messages_style,
)
from tests.fakes import projet_valide

_MARQUES = (
    "motif mélodique",
    "suite de sons reconnaissable",
    "se transforme un peu",
    "douces et ouvertes",
    "plus percutantes",
    "ambiance de la section",
)

_STRUCTURE = [Section(nom="Intro"), Section(nom="Verse"), Section(nom="Chorus")]


def test_les_principes_sont_dans_les_vocalises_avec_ou_sans_structure():
    textes = [
        messages_paroles(projet_valide(voix_sans_paroles=True))[0]["content"],
        messages_paroles(
            projet_valide(voix_sans_paroles=True, structure=_STRUCTURE)
        )[0]["content"],
        messages_paroles(
            projet_valide(
                structure=[
                    Section(nom="Verse", paroles="vocalises"),
                    Section(nom="Chorus", paroles="vocalises"),
                ]
            )
        )[0]["content"],
    ]
    for texte in textes:
        assert PRINCIPES_VOCALISES in texte
        for marque in _MARQUES:
            assert marque in texte


def test_les_paroles_avec_mots_n_ont_pas_ces_principes():
    paroles = messages_paroles(projet_valide())[0]["content"]
    style = messages_style(projet_valide())[0]["content"]
    instrumental = messages_structure_instrumentale(
        projet_valide(instrumental=True)
    )[0]["content"]
    for texte in (paroles, style, instrumental):
        assert PRINCIPES_VOCALISES not in texte
        for marque in _MARQUES:
            assert marque not in texte
