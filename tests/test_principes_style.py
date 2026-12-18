"""Principes de producteur dans la consigne du style. Aucun appel IA."""

from suno_prompt.core.modeles import Section, VoixNommee
from suno_prompt.core.prompts import (
    PRINCIPES_STYLE,
    messages_compression_style,
    messages_style,
)
from suno_prompt.core.structure import deroule_des_voix
from tests.fakes import projet_valide

_MARQUES = (
    "son signature",
    "élément sonore marquant",
    "propre à ce morceau",
    "le rend reconnaissable",
    "s'accorde avec le genre, le thème et les choix",
    "La cohérence",
    "vont ensemble et restent d'accord",
    "Les plus importants pour ce morceau viennent en premier",
)


def _verifier_principes(texte: str) -> None:
    assert PRINCIPES_STYLE in texte
    for marque in _MARQUES:
        assert marque in texte
    assert "<" not in texte and ">" not in texte


def test_les_principes_sont_dans_la_generation_du_style():
    _verifier_principes(messages_style(projet_valide())[0]["content"])


def test_les_principes_sont_dans_la_retouche_du_style():
    messages = messages_style(projet_valide(), "plus sombre")
    _verifier_principes(messages[0]["content"])
    assert "Consigne de retouche : plus sombre" in messages[1]["content"]


def test_les_principes_sont_dans_la_compression_du_style():
    systeme = messages_compression_style("a, b")[0]["content"]
    _verifier_principes(systeme)
    assert "Tu n'inventes aucun tag" in systeme
    assert "retire d'abord l'époque et le groove" in systeme
    assert "Garde d'abord les tags les plus importants déjà écrits" in systeme
    assert "Garde le son signature s'il est déjà là" in systeme
    assert "Garde le déroulé des voix s'il est déjà là" in systeme
    assert "instrumental, no vocals" in systeme
    assert "wordless vocals" in systeme
    assert "Conserve l'ordre des 12 dimensions" not in systeme
    assert "Garde en priorité la fin" not in systeme


def test_le_deroule_des_voix_dun_duo_reste_recopie_tel_quel():
    lui = VoixNommee(
        cle="lui",
        nom="Lui",
        qui="Homme",
        facon=["Chanté"],
        techniques=["Warm tenor"],
    )
    elle = VoixNommee(
        cle="elle",
        nom="Elle",
        qui="Femme",
        facon=["Chanté"],
        techniques=["Soft soprano"],
    )
    projet = projet_valide(
        voix=[lui, elle],
        structure=[
            Section(nom="Verse", voix_citees=["lui"], repliques="une voix"),
            Section(nom="Verse 2", voix_citees=["elle"], repliques="une voix"),
            Section(nom="Verse 3", voix_citees=["lui"], repliques="une voix"),
            Section(
                nom="Pre-chorus",
                voix_citees=["lui", "elle"],
                repliques={"mode": "alterner", "lignes": 1},
            ),
            Section(
                nom="Chorus",
                voix_citees=["lui", "elle"],
                repliques="ensemble",
            ),
        ],
    )
    deroule = deroule_des_voix(projet)
    assert deroule == "solo verses, call-and-response pre-chorus, duet chorus"
    messages = messages_style(projet)
    utilisateur = messages[1]["content"]
    systeme = messages[0]["content"]
    assert f"Déroulé des voix : {deroule}." in utilisateur
    assert "Recopie ce déroulé tel quel dans le prompt de style." in utilisateur
    assert "Reprends le déroulé des voix tel quel" in systeme
    _verifier_principes(systeme)
