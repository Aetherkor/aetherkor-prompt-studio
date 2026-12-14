"""Forme anglaise des catalogues, anciens libellés et sections numérotées."""

import json
from pathlib import Path

from suno_prompt.core.catalogues import forme_anglaise, nom_anglais_instrument
from suno_prompt.core.modeles import Section
from suno_prompt.core.parametres_ia import assainir_parametres, signaux_hors_catalogue
from suno_prompt.core.sortie import synonymes_a_citer


def test_chaque_entree_a_sa_forme_anglaise_et_la_cornemuse_cite_bagpipes():
    from suno_prompt.core.catalogues import aplatir, instruments, styles

    for nom in aplatir(styles()):
        assert forme_anglaise(nom, "styles")
    for nom in aplatir(instruments()):
        assert nom_anglais_instrument(nom)
    assert nom_anglais_instrument("Cornemuse") == "bagpipes"
    assert nom_anglais_instrument("Piano") == "piano"
    assert nom_anglais_instrument("Slide guitar") == "slide guitar"
    assert "bagpipes" in synonymes_a_citer("Cornemuse")
    source = (
        Path(__file__).resolve().parents[1] / "src" / "suno_prompt" / "core" / "sortie.py"
    ).read_text(encoding="utf-8")
    assert "_TRADUCTIONS_CATALOGUE" not in source


def test_un_style_renomme_se_recharge_sans_reecrire_le_fichier(tmp_path):
    from suno_prompt.storage.prompts import projet_depuis_enregistrement
    from suno_prompt.storage.reglages import projet_depuis_donnees

    chemin = tmp_path / "chanson.json"
    chemin.write_text(
        json.dumps(
            {"theme": "une note", "style_musical": "Cinématic, Pop", "structure": []},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    avant = chemin.read_text(encoding="utf-8")
    projet = projet_depuis_enregistrement(json.loads(avant))
    assert projet.styles == ["Cinematic", "Pop"]
    assert chemin.read_text(encoding="utf-8") == avant

    relu, brief = projet_depuis_donnees({"theme": "une note", "styles": ["Cinématic", "Zzzstyle"]})
    assert brief == ""
    assert relu.styles == ["Cinematic", "Zzzstyle"]


def test_une_section_numerotee_connue_n_est_pas_hors_catalogue():
    propre = assainir_parametres(
        {
            "structure": [
                {"nom": "Verse 4", "lignes": 4},
                {"nom": "Chorus 2"},
                {"nom": "Zzzpart"},
            ]
        }
    )
    assert [section["nom"] for section in propre["structure"]] == [
        "Verse 4",
        "Chorus 2",
        "Zzzpart",
    ]
    hors = signaux_hors_catalogue(propre)["structure"]
    assert "Verse 4" not in hors
    assert "Chorus 2" not in hors
    assert "Zzzpart" in hors


def test_le_libelle_francais_suit_le_numero():
    from suno_prompt.ui.libelles import libelle_section, valeur_section

    assert libelle_section("Verse 4") == "Couplet 4 (Verse 4)"
    assert valeur_section("Couplet 4") == "Verse 4"
    assert libelle_section("Chorus 2") == "Refrain 2 (Chorus 2)"
    assert valeur_section("Entracte") == "Interlude"
    assert libelle_section("Interlude") == "Entracte (Interlude)"


def test_le_singulier_anglais_cite_la_meme_section():
    from suno_prompt.core.structure import sections_qui_citent

    for texte in ("bagpipe solo", "bagpipes solo"):
        assert sections_qui_citent(
            [Section(nom="Solo", interpretation=texte)],
            "Cornemuse",
        ) == ["Solo"]
    assert sections_qui_citent(
        [Section(nom="Solo", interpretation="soft pad")],
        "Cornemuse",
    ) == []


def test_sax_entre_dans_les_balises_et_saxo_non():
    from suno_prompt.core.structure import construire_ligne_tags

    assert construire_ligne_tags(
        [Section(nom="Solo", interpretation="Soprano sax solo")]
    ) == "[Solo] / [Soprano sax solo]"
    assert construire_ligne_tags(
        [Section(nom="Solo", interpretation="tenor sax solo")]
    ) == "[Solo] / [tenor sax solo]"
    assert construire_ligne_tags(
        [Section(nom="Solo", interpretation="Soprano saxo")]
    ) == ""
