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


def _duo():
    from suno_prompt.core.modeles import VoixNommee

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
    return lui, elle


def test_l_alternance_ne_melange_pas_les_deux_voix():
    lui, elle = _duo()
    couplet = Section(
        nom="Verse",
        voix=["Homme", "Chanté", "Femme"],
        voix_citees=["lui", "elle"],
        repliques={"mode": "alterner", "lignes": 1},
    )
    projet = projet_valide(voix=[lui, elle], structure=[couplet])
    forme = forme_balises_section(couplet, projet)
    lui_puis, elle_puis = forme.split(" puis ", 1)
    assert "[Lui, Male Vocal, Sung, Warm tenor]" in lui_puis
    assert "Female" not in lui_puis
    assert "[Elle, Female Vocal, Sung, Soft soprano]" in elle_puis
    assert "Male" not in elle_puis
    assert "&" not in forme


def test_l_ensemble_est_une_seule_balise_sans_doublon():
    lui, elle = _duo()
    refrain = Section(
        nom="Chorus",
        voix=["Homme", "Chanté", "Femme"],
        voix_citees=["lui", "elle"],
        repliques="ensemble",
    )
    forme = forme_balises_section(refrain, projet_valide(voix=[lui, elle], structure=[refrain]))
    assert "[Duet, Male and Female Vocals]" in forme
    assert "&" not in forme
    assert "Warm tenor" not in forme
    assert "Soft soprano" not in forme
    assert forme.count("[") == 2
    assert "Harmonized" not in forme


def test_harmonized_quand_l_utilisateur_demande_des_harmonies():
    lui, elle = _duo()
    for champ in ("voix_libre", "interpretation"):
        refrain = Section(
            nom="Chorus",
            voix_citees=["lui", "elle"],
            repliques="ensemble",
            **{champ: "full harmonies"},
        )
        forme = forme_balises_section(
            refrain, projet_valide(voix=[lui, elle], structure=[refrain])
        )
        assert "[Duet, Male and Female Vocals, Harmonized]" in forme
        assert "&" not in forme


def test_l_ambiance_ne_reste_pas_seule_sur_sa_ligne():
    from suno_prompt.core.texte import mettre_en_forme_paroles

    pont = Section(nom="Bridge", voix=["Femme"], paroles="paroles", intensite="douce")
    projet = projet_valide(structure=[pont])
    texte = mettre_en_forme_paroles(
        "[Bridge: Soft]\n[Intimate]\n[Female Vocal, Sung]\nune ligne",
        projet,
    )
    assert texte.startswith("[Bridge: Soft, Intimate]\n[Female Vocal, Sung]\nune ligne")
    assert "\n[Intimate]\n" not in "\n" + texte + "\n"
    deja = mettre_en_forme_paroles(
        "[Bridge: Soft, Intimate]\n[Female Vocal]\nune ligne",
        projet,
    )
    assert deja.startswith("[Bridge: Soft, Intimate]\n[Female Vocal]\n")
    intro = Section(nom="Intro", paroles="instrumental")
    instrumental = mettre_en_forme_paroles(
        "[Intro]\n[warm pads, soft]",
        projet_valide(structure=[intro]),
    )
    assert instrumental == "[Intro]\n[warm pads, soft]"


def test_breathy_tone_reste_la_balise_de_voix():
    from suno_prompt.core.modeles import VoixNommee
    from suno_prompt.core.texte import mettre_en_forme_paroles

    elle = VoixNommee(cle="elle", nom="Elle", qui="Femme", libre="Breathy tone")
    pont = Section(nom="Bridge", voix_citees=["elle"], paroles="paroles")
    projet = projet_valide(voix=[elle], structure=[pont])
    carte = mettre_en_forme_paroles("[Bridge: Soft]\n[Breathy tone]\nune ligne", projet)
    assert carte.startswith("[Bridge: Soft]\n[Breathy tone]\nune ligne")
    assert "Breathy tone" not in carte.split("\n", 1)[0]

    libre = Section(
        nom="Bridge",
        voix_citees=["elle"],
        voix_libre="Breathy tone",
        paroles="paroles",
    )
    elle.libre = ""
    autre = projet_valide(voix=[elle], structure=[libre])
    section = mettre_en_forme_paroles("[Bridge: Soft]\n[Breathy tone]\nune ligne", autre)
    assert section.startswith("[Bridge: Soft]\n[Breathy tone]\nune ligne")


def test_les_reglages_sont_transmis_a_l_ia():
    lui, elle = _duo()
    projet = projet_valide(
        voix=[lui, elle],
        structure=[
            Section(
                nom="Chorus",
                voix_citees=["lui", "elle"],
                repliques="ensemble",
                voix_libre="soaring melody",
                interpretation="full harmonies and ad-libs",
            ),
            Section(
                nom="Bridge",
                voix_citees=["elle"],
                interpretation="slight hesitation",
            ),
        ],
    )
    systeme = messages_paroles(projet)[0]["content"]
    bloc = systeme.split("Indications à faire entendre", 1)[1]
    assert "soaring melody" in bloc
    assert "slight hesitation" in bloc
    assert "full harmonies and ad-libs" in bloc
    assert "ad-libs demandées" in bloc
    assert "entre parenthèses" in bloc
    assert "L'atmosphère et l'énergie rejoignent le tag de section" in systeme
    assert "La façon de chanter rejoint la balise de voix" in systeme


_MARQUE_BRUITAGES = "textures que Suno sait jouer"


def _principe_bruitages(texte: str) -> None:
    assert _MARQUE_BRUITAGES in texte
    assert "rythmes" in texte
    assert "tag de section" in texte
    assert "balise de ce qu'on entend" in texte
    assert "tous les genres" in texte
    assert "percussions métalliques" not in texte
    assert "note qui glisse" not in texte
    assert "sifflet" not in texte


def test_le_principe_des_bruitages_est_dans_les_consignes():
    from suno_prompt.core.prompts import messages_retouche_paroles, messages_style

    paroles = messages_paroles(projet_valide())[0]["content"]
    style = messages_style(projet_valide())[0]["content"]
    for texte in (paroles, style):
        _principe_bruitages(texte)
    retouche = messages_retouche_paroles(
        projet_valide(),
        "[Verse]\nbonjour",
        ["Verse"],
        "plus doux",
    )[0]["content"]
    assert _MARQUE_BRUITAGES not in retouche
    assert "percussions métalliques" not in retouche


def test_le_principe_des_bruitages_couvre_les_sections_instrumentales():
    instrumental = messages_structure_instrumentale(
        projet_valide(instrumental=True, structure=[Section(nom="Intro", paroles="instrumental")])
    )[0]["content"]
    _principe_bruitages(instrumental)
    paroles = messages_paroles(
        projet_valide(structure=[Section(nom="Intro", paroles="instrumental")])
    )[0]["content"]
    _principe_bruitages(paroles)


def _balise_lui() -> str:
    return "[Lui, Male Vocal, Sung, Warm tenor]"


def _texte_section(nom: str, lignes: int, repliques, citees) -> str:
    from suno_prompt.core.texte import mettre_en_forme_paroles

    lui, elle = _duo()
    projet = projet_valide(
        voix=[lui, elle],
        structure=[Section(nom=nom, voix_citees=citees, repliques=repliques)],
    )
    corps = "\n".join(f"ligne {numero}" for numero in range(1, lignes + 1))
    return mettre_en_forme_paroles(
        f"[{nom}]\n{_balise_lui()}\n{corps}",
        projet,
    )


def _nombre_balise_voix(texte: str) -> tuple[int, str]:
    lignes = texte.splitlines()
    balise = lignes[1]
    return sum(ligne == balise for ligne in lignes), balise


def test_le_style_dun_duo_decrit_le_deroule_reel():
    from suno_prompt.core.prompts import messages_style

    lui, elle = _duo()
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
    messages = messages_style(projet)
    tout = messages[0]["content"] + "\n" + messages[1]["content"]
    assert (
        "Déroulé des voix : solo verses, call-and-response pre-chorus, duet chorus."
        in messages[1]["content"]
    )
    assert "call-and-response verses" not in tout.casefold()
    assert "en un ou deux tags" not in messages[0]["content"]
    assert "Ne mentionne aucune structure" not in messages[0]["content"]
    assert "Ce n'est pas un genre." in messages[0]["content"]
    assert "Verse : une voix" in messages[1]["content"]
    assert "Pre-chorus : à chaque ligne" in messages[1]["content"]
    assert "Chorus : ensemble" in messages[1]["content"]


def test_la_balise_de_voix_se_repete_dans_un_long_couplet_solo():
    long = _texte_section("Verse", 8, "une voix", ["lui"])
    lignes = long.splitlines()
    nombre, balise = _nombre_balise_voix(long)
    assert nombre == 2
    assert lignes[1] == balise
    vide = lignes.index("")
    assert lignes[vide + 1] == balise
    assert lignes[vide + 2] == "ligne 5"
    assert "ligne 4" in lignes
    assert lignes[lignes.index("ligne 4") + 1] == ""

    court = _texte_section("Verse", 4, "une voix", ["lui"])
    assert _nombre_balise_voix(court)[0] == 1
    assert "" not in court.splitlines()


def test_un_couplet_de_cinq_ou_six_lignes_ne_repete_pas_la_balise():
    for nombre in (5, 6):
        texte = _texte_section("Verse", nombre, "une voix", ["lui"])
        assert _nombre_balise_voix(texte)[0] == 1
        assert "" not in texte.splitlines()


def test_une_alternance_ne_recoit_pas_de_balise_repetee():
    alternance = _texte_section(
        "Pre-chorus",
        8,
        {"mode": "alterner", "lignes": 1},
        ["lui", "elle"],
    )
    assert _nombre_balise_voix(alternance)[0] == 1
    ensemble = _texte_section("Chorus", 8, "ensemble", ["lui", "elle"])
    assert _nombre_balise_voix(ensemble)[0] == 1
