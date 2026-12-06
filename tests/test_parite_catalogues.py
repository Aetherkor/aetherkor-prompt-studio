"""Forme des catalogues, et fournisseurs alignés sur l'ancien code plus xAI."""

from pathlib import Path

from suno_prompt.core.catalogues import (
    aplatir,
    correspondances,
    forme_anglaise,
    fournisseurs,
    instruments,
    langues,
    musique,
    structure_catalogue,
    styles,
    timbres,
    voix_types,
    nom_anglais_instrument,
)
from suno_prompt.core.texte import indication_anglaise_courte

RACINE = Path(__file__).resolve().parents[1]


def _legacy():
    source = (RACINE / "legacy" / "app.py").read_text(encoding="utf-8")
    debut = source.index("CUSTOM_OPTION = ")
    fin = source.index("# --- Fonctions de gestion des sauvegardes ---")
    espace = {}
    exec(source[debut:fin], espace)
    return espace


def _sans_doublon(libelles) -> None:
    vus = []
    for libelle in libelles:
        cle = " ".join(str(libelle).split()).casefold()
        assert cle
        assert cle not in vus
        vus.append(cle)


def test_catalogues_ont_une_forme_coherente():
    listes = [
        aplatir(styles()),
        aplatir(voix_types()),
        aplatir(timbres()),
        aplatir(instruments()),
        aplatir(langues()),
    ]
    structure = structure_catalogue()
    donnees = musique()
    listes.extend(
        [
            structure["options"],
            structure["vocal_styles"],
            structure["intensites"],
            structure["section_paroles"],
            donnees["tonalites"],
            donnees["modes"],
            donnees["signatures"],
        ]
    )
    for libelles in listes:
        assert libelles
        _sans_doublon(libelles)

    voix = aplatir(voix_types())
    noms_timbres = aplatir(timbres())
    assert set(structure["tags_voix"]) == set(voix)
    assert set(structure["tags_timbre"]) == set(noms_timbres)
    for nom in voix:
        assert str(structure["tags_voix"][nom]).strip()
    for nom in noms_timbres:
        assert str(structure["tags_timbre"][nom]).strip()
    for facon in structure["vocal_styles"]:
        if facon in ("auto", "chanté"):
            continue
        assert str(structure["tags_vocal"][facon]).strip()

    balises = []
    for cle in ("tags_vocal", "tags_intensite", "tags_voix", "tags_timbre"):
        balises.extend(structure[cle].values())
    assert balises
    for balise in balises:
        assert indication_anglaise_courte(str(balise))

    options = set(structure["options"])
    assert set(structure["defaut"]) <= options
    for suite in structure["templates"].values():
        assert set(suite) <= options

    noms_styles = aplatir(styles())
    noms_instruments = aplatir(instruments())
    for nom in noms_styles:
        forme = forme_anglaise(nom, "styles")
        assert forme
        assert indication_anglaise_courte(forme), (nom, forme)
    for nom in noms_instruments:
        forme = nom_anglais_instrument(nom)
        assert forme
        assert indication_anglaise_courte(forme), (nom, forme)

    tables = correspondances()
    for nouveau in tables["voix"].values():
        assert nouveau in voix
    for nouveau in tables["instruments"].values():
        assert nouveau in noms_instruments
    for nouveau in tables["styles"].values():
        assert nouveau in noms_styles


def test_fournisseurs_historiques_et_xai():
    ancien = _legacy()["FOURNISSEURS"]
    actuels = fournisseurs()
    for nom, cfg in ancien.items():
        assert actuels[nom]["env"] == cfg["env"]
        assert actuels[nom]["base_url"] == cfg["base_url"]
        assert actuels[nom]["modele"] == cfg["modele"]
        assert actuels[nom]["prix_prompt"] == cfg["prix_prompt"]
        assert actuels[nom]["prix_completion"] == cfg["prix_completion"]
        assert actuels[nom]["desactiver_thinking"] is bool(cfg.get("desactiver_thinking", False))
        assert actuels[nom]["api"] == "chat"

    xai = actuels["xAI"]
    assert xai["env"] == "XAI_API_KEY"
    assert xai["base_url"] == "https://api.x.ai/v1"
    assert xai["modele"] == "grok-4.7"
    assert xai["prix_prompt"] == 2.0
    assert xai["prix_completion"] == 6.0
    assert xai["api"] == "responses"
    assert xai["store"] is False
    assert xai["raisonnement"] == "low"
    assert xai["temperature_max"] == 1.0
    assert "200 000" in xai["note_prix"]
    assert "doublé" in actuels["DeepSeek"]["note_prix"]
