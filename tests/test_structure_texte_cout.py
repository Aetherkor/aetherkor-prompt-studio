"""Structure, limite de caractères, JSON et coût."""

from datetime import datetime

import pytest

from suno_prompt.core.catalogues import obtenir_fournisseur
from suno_prompt.core.cout import (
    ajouter_couts,
    arrondir_cout,
    calculer_cout,
    date_tarifs,
    estimer_cout,
    sommer_usages,
)
from suno_prompt.core.modeles import Section
from suno_prompt.core.structure import (
    construire_contexte_musical,
    construire_ligne_structure,
    construire_ligne_tags,
    construire_tags_section,
    decrire_tempo,
    decrire_tonalite,
    decrire_voix,
    normaliser_structure,
)
from suno_prompt.core.texte import (
    aligner_balises,
    construire_titre_auto,
    extraire_json,
    garder_lignes_balises,
    limiter_caracteres,
    nettoyer_paroles,
    nettoyer_style,
    nettoyer_titre,
    titre_pour_sauvegarde,
)


def test_ligne_de_structure_et_balises():
    section = Section(
        nom="Verse",
        lignes=4,
        rimes="ABAB",
        ambiance="Melancholic",
        intensite="douce",
        vocal="chuchoté",
        voix=["Femme"],
    )
    assert construire_ligne_structure([section]) == (
        "[Verse] (4 lignes; rimes ABAB; ambiance : Melancholic; "
        "intensité douce; débit chuchoté; chanté par : Female Vocal)"
    )
    assert construire_ligne_tags([section]) == (
        "[Verse: Soft, Melancholic] / [Female Vocal, Whisper]"
    )
    assert construire_ligne_structure([]) == ""
    assert construire_ligne_structure(None) == ""
    assert construire_ligne_tags([]) == ""


def test_deux_sections_separees_par_un_tiret():
    assert construire_ligne_structure(
        [Section(nom="Intro"), Section(nom="Verse", lignes=4)]
    ) == "[Intro] - [Verse] (4 lignes)"


def test_balise_en_double_retiree():
    section = Section(nom="Verse", voix=["Voix chuchotée / parlée"], vocal="parlé")
    assert construire_tags_section(section).count("Spoken") == 1


def test_une_balise_est_reconnue_seulement_en_entier():
    from suno_prompt.providers.generation import champs_depuis_balises

    basse = champs_depuis_balises("[Verse] [heavy bass drop, Female Vocal]")
    assert basse["voix"] == ["Femme"]
    assert basse["interpretation"] == "heavy bass drop"
    assert basse["ambiance"] == ""

    for ligne in ("[Verse] [Tenor sax solo]", "[Verse] [Alto saxophone]"):
        lu = champs_depuis_balises(ligne)
        assert lu["voix"] == []
        assert lu["vocal"] == ""
    assert champs_depuis_balises("[Verse] [Tenor sax solo]")["interpretation"] == "Tenor sax solo"
    assert champs_depuis_balises("[Verse] [Alto saxophone]")["interpretation"] == "Alto saxophone"

    duo = champs_depuis_balises("[Verse] [Duet]")
    assert duo["voix"] == ["Duo"]
    assert "Duo (homme + femme)" not in duo["voix"]
    assert duo["interpretation"] == ""

    parle = champs_depuis_balises("[Verse] [Spoken]")
    assert parle["vocal"] == "parlé"
    assert parle["voix"] == []


def test_la_voix_libre_francaise_reste_une_consigne():
    phrase = "voix grave et lente, presque murmurée"
    section = Section(nom="Verse", voix=["Femme"], voix_libre=phrase)
    assert phrase not in construire_tags_section(section)
    ligne = construire_ligne_structure([section])
    assert "chanté par :" in ligne
    assert phrase in ligne

    anglais = Section(nom="Verse", voix_libre="warm low voice")
    assert "warm low voice" in construire_tags_section(anglais)


def test_une_section_qui_se_contredit_est_nommee():
    from suno_prompt.core.structure import avertissement_section

    crie = Section(nom="Verse", voix=["Scream"], vocal="chuchoté")
    note = avertissement_section(crie)
    assert "Verse" in note
    assert "Scream" in note
    assert "chuchoté" in note
    assert crie.voix == ["Scream"]
    assert crie.vocal == "chuchoté"

    calme = Section(nom="Chorus", voix=["Femme"], vocal="chanté")
    assert avertissement_section(calme) == ""


def test_ancien_format_liste_de_noms_et_structure_par_defaut():
    sections = normaliser_structure(["Intro", "Verse"])
    assert [section.nom for section in sections] == ["Intro", "Verse"]
    assert sections[0].lignes == 0
    assert sections[0].intensite == "auto"
    defaut = normaliser_structure(None)
    assert [section.nom for section in defaut] == [
        "Intro", "Verse", "Pre-chorus", "Chorus", "Verse",
        "Chorus", "Bridge", "Chorus", "Outro",
    ]


def test_descriptions_musicales():
    assert decrire_voix(["Femme"], ["Douce / soft"]) == "type : Femme ; timbre : Douce / soft"
    assert decrire_tempo(128, 120, 136, True) == "120-136 BPM"
    assert decrire_tempo(128, 120, 136, False) == "128 BPM"
    assert decrire_tempo(0, 120, 136, True) == ""
    assert decrire_tonalite("Do", "", "Mineur") == "Do mineur"
    assert decrire_tonalite("Do", "", "Auto") == "Do"
    assert decrire_tonalite("Autre", "C# phrygien", "Mineur") == "C# phrygien"
    assert construire_contexte_musical(
        "type : Femme", "Piano", "120 BPM", "Do mineur", "4/4"
    ) == "voix : type : Femme; instruments : Piano; tempo : 120 BPM; tonalité : Do mineur; signature : 4/4"
    assert "signature" not in construire_contexte_musical("", "", "", "", "Auto")


def test_nettoyer_paroles_garde_les_balises_riches_et_les_adlibs():
    texte = (
        "Voici :\n"
        "[Chorus] [Massive Male Choir, Chanting In Unison]\n"
        "marche\n"
        "(Hey ! Ho !)\n"
    )
    assert nettoyer_paroles(texte) == (
        "[Chorus] [Massive Male Choir, Chanting In Unison]\n"
        "marche\n"
        "(Hey ! Ho !)"
    )


def test_aligner_balises_garde_les_tags_et_les_adlibs():
    source = "[Chorus] [Choir, Intense]\nhey\n(Hey ! Ho !)"
    traduction = "Traduction :\n[Refrain] [Choeur]\nsalut\n(Hé ! Ho !)"
    assert aligner_balises(source, traduction) == (
        "[Chorus] [Choir, Intense]\nsalut\n(Hé ! Ho !)"
    )


def test_garder_lignes_balises():
    texte, alertes = garder_lignes_balises(
        "préambule\n"
        "[Intro] [warm pads, soft]\n"
        "\n"
        "[Break] [soft] [low]\n"
        "la mer est calme\n"
        "(oh-oh)\n"
    )
    assert texte == "[Intro] [warm pads, soft]\n[Break] [soft] [low]"
    assert texte.startswith("[")
    assert "mer" not in texte
    assert "oh-oh" not in texte
    assert alertes
    vide, sans_alerte = garder_lignes_balises("[Solo] [clean guitar]")
    assert vide == "[Solo] [clean guitar]"
    assert sans_alerte == []


def test_limiter_caracteres():
    assert limiter_caracteres("alpha, beta, gamma, delta", 18) == "alpha, beta"
    assert limiter_caracteres("abcdef/ghij", 8) == "abcdef"
    assert limiter_caracteres("abcdefghij", 4) == "abcd"
    assert limiter_caracteres("court", 10) == "court"
    assert limiter_caracteres(None, 10) == ""


def test_extraire_json_et_titre_auto():
    assert extraire_json('texte ```json\n{"a": 1}\n```') == {"a": 1}
    assert extraire_json("pas de json") is None
    assert extraire_json("{cassé") is None
    assert extraire_json('{"a": 1} note }') == {"a": 1}
    assert extraire_json('{"a": 1, "b": [2,],}') == {"a": 1, "b": [2]}
    assert extraire_json('{"theme": "a,}", "n": 1,}') == {"theme": "a,}", "n": 1}
    assert extraire_json('{"a": 1, "b": }') is None
    assert nettoyer_style('Voici le style :\n"dark pop, slow, reverb."') == "dark pop, slow, reverb"
    assert nettoyer_style("TAGSTYLEUNIQUE") == "TAGSTYLEUNIQUE"
    assert nettoyer_paroles("Voici les paroles :\n\n[Verse]\nhello") == "[Verse]\nhello"
    assert nettoyer_paroles("lyrics ok") == "lyrics ok"
    assert aligner_balises("[Verse]\nhello", "Traduction :\n[Couplet]\nbonjour") == "[Verse]\nbonjour"
    assert nettoyer_titre('Titre : « Nuit d\'été ».') == "Nuit d'été"
    assert nettoyer_titre("Summer Night") == "Summer Night"
    moment = datetime(2026, 10, 24, 15, 1, 2)
    assert construire_titre_auto("un deux trois quatre cinq six", moment) == (
        "Auto - un deux trois quatre cinq... - 2026-10-24 15:01:02"
    )
    assert titre_pour_sauvegarde("une nuit d'été", "  Nuit\nd'été  ", moment) == "Nuit d'été"
    assert titre_pour_sauvegarde("une nuit d'été", "   ", moment).startswith("Auto - une nuit d'été - ")


def test_cout():
    deepseek = obtenir_fournisseur("DeepSeek")
    assert calculer_cout(
        deepseek,
        {"prompt_tokens": 1_000_000, "completion_tokens": 2_000_000, "total_tokens": 3_000_000},
    ) == pytest.approx(0.66 + 3.96)
    xai = obtenir_fournisseur("xAI")
    assert calculer_cout(
        xai,
        {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000, "total_tokens": 2_000_000},
    ) == pytest.approx(8.0)
    assert calculer_cout(deepseek, None) is None
    assert arrondir_cout(1.234567891234) == 1.23456789
    assert sommer_usages([None, {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3}]) == {
        "prompt_tokens": 1,
        "completion_tokens": 2,
        "total_tokens": 3,
    }
    assert sommer_usages([None, None]) is None
    assert sommer_usages([{"prompt_tokens": "non", "completion_tokens": 2, "total_tokens": "3"}]) == {
        "prompt_tokens": 0,
        "completion_tokens": 2,
        "total_tokens": 3,
    }
    assert calculer_cout(
        {"prix_prompt": "abc", "prix_completion": 1},
        {"prompt_tokens": 1_000_000, "completion_tokens": 0, "total_tokens": 1_000_000},
    ) == 0
    assert calculer_cout(
        xai,
        {
            "prompt_tokens": 32,
            "completion_tokens": 9,
            "reasoning_tokens": 110,
            "total_tokens": 151,
        },
    ) == pytest.approx(32 / 1_000_000 * 2 + 119 / 1_000_000 * 6)
    assert sommer_usages(
        [
            {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
            {
                "prompt_tokens": 4,
                "completion_tokens": 5,
                "reasoning_tokens": 6,
                "total_tokens": 15,
            },
        ]
    )["reasoning_tokens"] == 6
    assert ajouter_couts(None, None) is None
    assert ajouter_couts(0.66, None) == pytest.approx(0.66)
    assert ajouter_couts(None, 0.01) == pytest.approx(0.01)
    assert ajouter_couts(0.66, 0.01) == pytest.approx(0.67)
    assert ajouter_couts("abc", 0.01) == pytest.approx(0.01)
    assert ajouter_couts("abc", None) is None


def test_interpretation_absente_ou_en_dernier():
    ancien = Section.depuis(
        {
            "nom": "Verse",
            "lignes": 4,
            "rimes": "ABAB",
            "ambiance": "Melancholic",
            "intensite": "douce",
            "vocal": "chuchoté",
            "voix": ["Femme"],
        }
    )
    assert ancien.interpretation == ""
    assert ancien.vers_dict()["interpretation"] == ""
    assert construire_tags_section(ancien) == ["Female Vocal", "Whisper", "Soft", "Melancholic"]

    avec = Section(
        nom="Verse",
        ambiance="Melancholic",
        intensite="douce",
        vocal="chuchoté",
        voix=["Femme"],
        interpretation="distant horn",
    )
    assert construire_tags_section(avec)[-1] == "distant horn"
    assert construire_ligne_tags([avec]) == (
        "[Verse: Soft, Melancholic, distant horn] / [Female Vocal, Whisper]"
    )
    assert Section.depuis("Intro").interpretation == ""


def test_estimer_cout_selon_le_fichier_de_tarifs():
    import re

    from suno_prompt.core.catalogues import fournisseurs

    config = obtenir_fournisseur("DeepSeek")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_tarifs(config))
    assert date_tarifs(config) == fournisseurs()["DeepSeek"]["tarifs_mis_a_jour"]
    assert date_tarifs({}) == ""
    assert date_tarifs({"tarifs_mis_a_jour": 20261119}) == ""

    messages = [{"role": "user", "content": "abcd" * 1000}]
    usage = {"prompt_tokens": 1000, "completion_tokens": 1000, "total_tokens": 2000}
    estime = estimer_cout(config, messages, 2000)
    reel = calculer_cout(config, usage)
    assert estime == pytest.approx(reel)

    sans = {"modele": "sans-tarif"}
    assert estimer_cout(sans, messages, 2000) == 0
    assert calculer_cout(sans, usage) == 0
    assert date_tarifs(sans) == ""

    modifie = dict(config)
    modifie["prix_prompt"] = config["prix_prompt"] + 1
    modifie["prix_completion"] = config["prix_completion"] + 1
    assert estimer_cout(modifie, messages, 2000) == pytest.approx(
        calculer_cout(modifie, usage)
    )
    assert estimer_cout(modifie, messages, 2000) != pytest.approx(estime)


def test_une_voix_anglaise_reste_une_balise_a_cote_d_un_nom():
    from suno_prompt.core.parametres_ia import assainir_parametres

    propre = assainir_parametres(
        {"structure": [{"nom": "Verse", "voix": ["warm low voice", "Santa"]}]}
    )
    section = Section.depuis(propre["structure"][0])
    assert "warm low voice" in construire_tags_section(section)
    ligne = construire_ligne_structure([section])
    assert "chanté par" in ligne
    assert "Santa" in ligne
