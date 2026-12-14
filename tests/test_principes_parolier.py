"""Principes de parolier dans la consigne des paroles. Aucun appel IA."""

from suno_prompt.core.prompts import PRINCIPES_PAROLIER, messages_paroles

from tests.fakes import projet_valide

_MARQUES = (
    "fixe en interne une intention",
    "reste hors du résultat",
    "Chaque section apporte du neuf",
    "images concrètes",
    "détails sensoriels",
    "longueur régulière",
    "phrase courte et mémorable",
)


def test_la_consigne_des_paroles_porte_les_cinq_principes():
    systeme = messages_paroles(projet_valide())[0]["content"]
    assert PRINCIPES_PAROLIER in systeme
    for marque in _MARQUES:
        assert marque in systeme
    assert "propres à ce morceau" in systeme
    assert (
        "Le refrain repose sur une phrase courte et mémorable, assez forte "
        "pour pouvoir donner son titre au morceau."
    ) in systeme


def test_la_consigne_des_vocalises_na_pas_ces_principes():
    systeme = messages_paroles(projet_valide(voix_sans_paroles=True))[0]["content"]
    assert PRINCIPES_PAROLIER not in systeme
    for marque in _MARQUES:
        assert marque not in systeme
