"""Une balise par rôle : section, voix, et ce qu'on entend."""

from suno_prompt.core.modeles import Section
from suno_prompt.core.prompts import messages_paroles, messages_structure_instrumentale
from suno_prompt.core.structure import construire_ligne_tags, forme_balises_section
from suno_prompt.core.texte import (
    aligner_balises,
    balises_entete,
    cle_section,
    decouper_sections,
    garder_sections_vocales,
    recoller_sections,
)
from tests.fakes import projet_valide


def test_l_ambiance_garde_tous_les_mots_audibles():
    section = Section(nom="Verse", voix=["Femme"], ambiance="soft, wide, night")
    assert construire_ligne_tags([section]) == (
        "[Verse: Soft, wide, night] / [Female Vocal]"
    )


def test_la_voix_ouvre_chaque_replique_y_compris_la_premiere():
    from suno_prompt.core.modeles import VoixNommee

    santa = VoixNommee(cle="santa", nom="Santa", qui="Homme")
    groot = VoixNommee(cle="groot", nom="Groot", qui="Femme")
    couplet = Section(
        nom="Verse 1",
        ambiance="soft, wide, night",
        voix_citees=["santa", "groot"],
        repliques=[
            {"voix": "santa", "lignes": 2},
            {"voix": "groot", "lignes": 2},
        ],
    )
    projet = projet_valide(voix=[santa, groot], structure=[couplet])
    forme = forme_balises_section(couplet, projet)
    assert forme.startswith("[Verse 1: Soft, wide, night], ")
    assert "[Santa, Male Vocal] (2 lignes)" in forme
    assert "puis [Groot, Female Vocal] (2 lignes)" in forme
    assert "[Verse 1: Santa" not in forme


def test_une_seule_voix_en_tete_de_chaque_section_chantee():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", voix=["Femme"]),
            Section(nom="Chorus", voix=["Femme"], intensite="douce"),
        ]
    )
    ligne = construire_ligne_tags(projet.structure)
    assert "[Verse] / [Female Vocal]" in ligne
    assert "[Chorus: Soft] / [Female Vocal]" in ligne
    systeme = messages_paroles(projet)[0]["content"]
    assert "en tête de chaque section chantée" in systeme
    assert "[Verse: Female Vocal]" not in systeme
    assert "[Chorus: Female Vocal]" not in systeme


def test_une_section_instrumentale_n_a_pas_de_balise_de_voix():
    section = Section(
        nom="Intro",
        paroles="instrumental",
        ambiance="Soft",
        voix=["Femme"],
        interpretation="warm pads",
    )
    assert construire_ligne_tags([section]) == "[Intro: Soft] / [warm pads]"
    assert "Female Vocal" not in construire_ligne_tags([section])
    systeme = messages_structure_instrumentale(
        projet_valide(instrumental=True, structure=[section])
    )[0]["content"]
    assert "Pas de balise de voix" in systeme
    assert "instrument et la nuance" in systeme


def test_l_interpretation_atmospherique_rejoint_la_section():
    section = Section(
        nom="Verse",
        voix=["Femme"],
        vocal="chuchoté",
        intensite="douce",
        ambiance="Melancholic",
        interpretation="distant horn",
    )
    ligne = construire_ligne_tags([section])
    section_tag, voix = ligne.split(" / ")
    assert section_tag == "[Verse: Soft, Melancholic, distant horn]"
    assert voix == "[Female Vocal, Whisper]"
    assert "distant horn" not in voix


def test_l_interpretation_energetique_rejoint_la_section():
    section = Section(nom="Verse", voix=["Femme"], interpretation="Explosive")
    assert construire_ligne_tags([section]) == "[Verse: Explosive] / [Female Vocal]"


def test_l_interpretation_chantee_rejoint_la_voix():
    section = Section(
        nom="Verse",
        voix=["Femme"],
        vocal="chuchoté",
        interpretation="Breathy",
    )
    ligne = construire_ligne_tags([section])
    section_tag, voix = ligne.split(" / ")
    assert section_tag == "[Verse]"
    assert voix == "[Female Vocal, Whisper, Breathy]"


def test_l_ancien_format_reste_lu_comme_une_section():
    texte = "[Verse 1: Female Vocal, Alto]\npremière\n[Groot]\nsuite"
    blocs = decouper_sections(texte)
    assert len(blocs) == 1
    assert cle_section(blocs[0].nom) == "verse 1"
    assert "[Groot]" in blocs[0].texte
    assert balises_entete(blocs[0].lignes) == "[Verse 1: Female Vocal, Alto]"


def test_le_nouveau_format_garde_les_voix_dans_la_section():
    texte = (
        "[Verse 1: Soft, wide]\n"
        "[Female Vocal, Alto, Airy]\n"
        "première\n"
        "deuxième\n"
        "\n"
        "[Bridge, Male Vocal]\n"
        "réplique\n"
        "\n"
        "[Chorus]\n"
        "[Female Vocal, Alto]\n"
        "refrain"
    )
    blocs = decouper_sections(texte)
    assert [cle_section(bloc.nom) for bloc in blocs] == ["verse 1", "chorus"]
    assert "[Female Vocal, Alto, Airy]" in blocs[0].texte
    assert "[Bridge, Male Vocal]" in blocs[0].texte
    assert "réplique" in blocs[0].texte
    assert balises_entete(blocs[0].lignes) == (
        "[Verse 1: Soft, wide] [Female Vocal, Alto, Airy]"
    )
    pause = decouper_sections("[Intro]\n\n[Break]\ncalme")
    assert [cle_section(bloc.nom) for bloc in pause] == ["intro", "break"]


def test_recolle_aligne_et_remet_les_vocalises_dans_les_deux_formats():
    ancien = "[Verse] [Female Vocal]\nbonjour\n\n[Chorus] [Female Vocal]\nah ah ah"
    nouveau = (
        "[Verse: Soft]\n"
        "[Female Vocal]\n"
        "bonjour\n"
        "\n"
        "[Chorus]\n"
        "[Female Vocal]\n"
        "ah ah ah"
    )
    for source in (ancien, nouveau):
        blocs = decouper_sections(source)
        assert [cle_section(bloc.nom) for bloc in blocs] == ["verse", "chorus"]
        recolle, _notes, ok = recoller_sections(
            source,
            "[Chorus]\n[Female Vocal]\nnouveau refrain",
            ["Chorus"],
        )
        assert ok
        assert "bonjour" in recolle
        assert "nouveau refrain" in recolle
        assert "ah ah ah" not in recolle

    source = (
        "[Verse: Soft]\n[Female Vocal]\nhello\n\n[Chorus]\n[Female Vocal]\nsing"
    )
    traduction = (
        "[Couplet: Doux]\n[Voix]\nbonjour\n\n[Refrain]\n[Voix]\nchante"
    )
    assert aligner_balises(source, traduction) == (
        "[Verse: Soft]\n[Female Vocal]\nbonjour\n\n[Chorus]\n[Female Vocal]\nchante"
    )
    remis = garder_sections_vocales(
        "[Verse]\n[Female Vocal]\ndes mots\n\n[Chorus]\n[Female Vocal]\nah ah",
        "[Verse]\n[Female Vocal]\nsome words\n\n[Chorus]\n[Female Vocal]\nla la la",
        {1},
    )
    assert "some words" in remis
    assert "ah ah" in remis
    assert "la la la" not in remis
    ancien_remis = garder_sections_vocales(
        "[Chorus] [Female Vocal]\nah ah",
        "[Chorus] [Female Vocal]\nla la",
        {0},
    )
    assert "ah ah" in ancien_remis
    assert "la la" not in ancien_remis
