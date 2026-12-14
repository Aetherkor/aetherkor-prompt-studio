"""Préremplissage sur champs vides, validation, et textes envoyés à l'IA."""

from suno_prompt.core.modeles import Projet, Section
from suno_prompt.core.parametres_ia import appliquer_parametres_ia, assainir_parametres
from suno_prompt.core.prompts import (
    PHRASES_AUDACE,
    messages_assistant,
    messages_compression_style,
    messages_paroles,
    messages_parametres,
    messages_structure_instrumentale,
    messages_style,
    messages_titre,
    messages_traduction,
)
from suno_prompt.core.structure import contexte_du_projet
from suno_prompt.core.validation import erreurs_saisie
from tests.fakes import projet_valide


def test_assainir_relit_un_ancien_libelle_de_voix():
    propre = assainir_parametres({"voix_types": ["Rap / spoken word"], "structure": []})
    assert propre["voix_types"] == ["Rap"]
    assert "voix_types" not in propre.get("hors_catalogue", {})
    duo = assainir_parametres({"voix_types": ["Duo (homme + femme)"], "structure": []})
    assert duo["voix_types"] == ["Duo"]
    assert "voix_types" not in duo.get("hors_catalogue", {})


def test_parametres_ia_ne_remplacent_pas_un_choix():
    projet = Projet(theme="déjà écrit", styles=["Metal"], tempo_bpm=100, structure=[Section(nom="Intro")])
    appliquer_parametres_ia(
        projet,
        {
            "theme": "autre",
            "styles": ["Pop"],
            "instruments": ["Piano"],
            "voix_types": ["Femme"],
            "voix_timbres": ["Douce / soft"],
            "tempo_bpm": 140,
            "tonalite": "Ré",
            "mode_musical": "Mineur",
            "signature_rythmique": "3/4",
            "structure": [{"nom": "Chorus"}],
        },
    )
    assert projet.theme == "déjà écrit"
    assert projet.styles == ["Metal"]
    assert projet.instruments == ["Piano"]
    assert projet.voix_types == ["Femme"]
    assert projet.tempo_bpm == 100
    assert projet.tonalite == "Ré"
    assert projet.mode_musical == "Mineur"
    assert projet.signature_rythmique == "3/4"
    assert [section.nom for section in projet.structure] == ["Intro"]


def test_parametres_ia_champs_vides_et_tonalite_inconnue():
    projet = Projet()
    appliquer_parametres_ia(projet, {"tempo_bpm": 20, "tonalite": "Auto"})
    assert projet.tempo_bpm == 0
    assert projet.tonalite == "Auto"

    appliquer_parametres_ia(
        projet,
        {
            "theme": "  pluie sur le quai  ",
            "styles": ["Pop", ""],
            "tempo_bpm": "128",
            "tonalite": "Fa dièse",
            "structure": ["Verse", {"nom": ""}, {"nom": "Chorus", "lignes": 2}],
        },
    )
    assert projet.theme == "pluie sur le quai"
    assert projet.styles == ["Pop"]
    assert projet.tempo_bpm == 128
    assert projet.tonalite == "Autre"
    assert projet.tonalite_libre == "Fa dièse"
    assert [section.nom for section in projet.structure] == ["Verse", "Chorus"]
    assert projet.structure[1].lignes == 2


def test_donnees_non_dic_ignorees():
    projet = Projet(theme="reste")
    appliquer_parametres_ia(projet, "pas un objet")
    assert projet.theme == "reste"


def test_validation_liste_tout_ce_qui_manque():
    erreurs = erreurs_saisie(Projet(langue_personnalisee=True, langue="  "))
    assert erreurs == [
        "Renseignez le thème de la chanson.",
        "Sélectionnez au moins un style musical.",
        "Renseignez la langue personnalisée des paroles.",
    ]
    assert erreurs_saisie(projet_valide()) == []


def test_prompt_paroles_contient_la_structure_et_la_langue():
    projet = projet_valide(
        langue="Anglais",
        exclude="screamo",
        structure=[
            Section(
                nom="Verse",
                lignes=4,
                rimes="ABAB",
                ambiance="Melancholic",
                intensite="douce",
                vocal="chuchoté",
                voix=["Femme"],
            )
        ],
    )
    systeme = messages_paroles(projet, "TAGSTYLEUNIQUE")[0]["content"]
    assert "[Verse] (4 lignes; rimes ABAB; ambiance : Melancholic; intensité douce; débit chuchoté; chanté par : Female Vocal)" in systeme
    assert "[Verse: Soft, Melancholic] / [Female Vocal, Whisper]" in systeme
    assert "TAGSTYLEUNIQUE" in systeme
    assert "uniquement en Anglais" in systeme
    assert "screamo" in systeme
    assert "chevrons" in systeme
    assert "<" not in systeme
    assert "[Guitar Solo]" not in systeme
    assert "[Verse] [Female Vocal] [Whisper] [Soft] [Melancholic]" not in systeme

    sans_enrichir = messages_paroles(projet, "")[0]["content"]
    assert "TAGSTYLEUNIQUE" not in sans_enrichir


def test_prompt_style_instrumental_et_limite():
    projet = projet_valide(instrumental=True, references_artistes=False, tempo_bpm=150)
    messages = messages_style(projet)
    systeme = messages[0]["content"]
    utilisateur = messages[1]["content"]
    assert "12. production / mix / texture." in systeme
    assert "a song with" in systeme
    assert "1000" in systeme
    assert "instrumental, no vocals" in systeme
    assert "instrumental, no vocals" in utilisateur
    assert "150 BPM" in utilisateur
    assert "N'inclus aucune référence" in systeme


def test_prompt_parametres_cite_les_valeurs_autorisees():
    systeme = messages_parametres("ballade piano", "la pluie")[0]["content"]
    assert "Hardstyle" in systeme
    assert "Piano" in systeme
    assert '"tempo_bpm"' in systeme
    utilisateur = messages_parametres("ballade piano", "la pluie")[1]["content"]
    assert "ballade piano" in utilisateur
    assert "la pluie" in utilisateur


def test_prompts_privilegient_une_sortie_stable():
    paroles = messages_paroles(
        projet_valide(
            longueur="Courte",
            exclude="screamo",
            structure=[Section(nom="Verse"), Section(nom="Chorus")],
        ),
        "dark pop, slow",
    )[0]["content"]
    assert "N'ajoute, ne retire et ne fusionne aucune section" in paroles
    assert "2 couplets" not in paroles
    assert "commence par le premier tag" in paroles.lower()
    assert "[Femme]" not in paroles

    libre = messages_paroles(projet_valide(longueur="Courte"))[0]["content"]
    assert "N'ajoute, ne retire et ne fusionne aucune section" not in libre
    assert "Pre-chorus" not in libre
    assert "[Intro]" not in libre
    assert "Build-up" in libre
    assert "[Guitar Solo]" not in libre
    assert "chevrons" in libre
    assert "<" not in libre

    style = messages_style(projet_valide(instrumental=True))[0]["content"]
    assert "une seule ligne" in style
    assert "retire d'abord l'époque et le groove" in style
    assert "sans timbre de chanteur" in style

    compression = messages_compression_style("a, b")[0]["content"]
    assert "Tu n'inventes aucun tag" in compression
    assert "une seule ligne" in compression.lower()

    traduction = messages_traduction("[Verse]\nhello")[0]["content"]
    assert "à l'identique" in traduction
    assert "Ne traduis rien à l'intérieur des crochets" in traduction

    titre = messages_titre(projet_valide(langue="Anglais"))[0]["content"]
    assert "2 à 6 mots" in titre
    assert "uniquement en Anglais" in titre

    parametres = messages_parametres("ballade", "pluie")
    systeme_parametres = parametres[0]["content"]
    utilisateur = parametres[1]["content"]
    assert "copie les chaînes exactement" in systeme_parametres
    assert "crié / scream" in systeme_parametres
    assert "6 à 10" not in systeme_parametres
    assert "le nombre de sections suit le genre" in systeme_parametres
    assert "Ne le contredis pas" in utilisateur
    assert "commence par {" in utilisateur


def test_parametres_ia_corrigent_une_reponse_bancale():
    projet = Projet(instrumental=True)
    appliquer_parametres_ia(
        projet,
        {
            "styles": "Hard Style, Pop, Pop",
            "voix_types": ["Femme"],
            "tempo_bpm": "96 BPM",
            "tonalite": "ré",
            "mode_musical": "mineur",
            "structure": [
                {
                    "nom": "Couplet",
                    "lignes": "4 lignes",
                    "rimes": "une longue phrase",
                    "intensite": "forte",
                    "vocal": "scream",
                    "paroles": "chant",
                    "voix": ["Female Vocal", "Femme"],
                    "ambiance": "pluie froide sur le quai de la gare",
                },
                {"nom": "Toto"},
                "Refrain",
            ],
        },
    )
    assert projet.styles == ["Hard Style", "Pop"]
    assert projet.voix_types == []
    assert projet.tempo_bpm == 96
    assert projet.tonalite == "Ré"
    assert projet.mode_musical == "Mineur"
    assert [section.nom for section in projet.structure] == ["Verse", "Toto", "Chorus"]
    verse = projet.structure[0]
    assert verse.lignes == 4
    assert verse.rimes == ""
    assert verse.intensite == "auto"
    assert verse.vocal == "crié / scream"
    assert verse.paroles == "auto"
    assert verse.voix == ["Femme"]
    assert verse.ambiance == "pluie froide sur le quai de la gare"


def test_contexte_du_projet():
    projet = projet_valide(
        voix_types=["Femme"],
        instruments=["Piano"],
        tempo_bpm=120,
        tonalite="Do",
        mode_musical="Mineur",
        signature_rythmique="4/4",
    )
    assert contexte_du_projet(projet) == (
        "voix : type : Femme; instruments : Piano; tempo : 120 BPM; "
        "tonalité : Do mineur; signature : 4/4"
    )


def _systeme_paroles(projet):
    return messages_paroles(projet)[0]["content"]


def test_paroles_boite_a_outils_sans_anciennes_interdictions():
    systeme = _systeme_paroles(projet_valide())
    assert "Boîte à outils Suno" in systeme
    assert "Les réglages de l'utilisateur passent avant tes idées" in systeme
    assert "(même refrain)" in systeme
    assert "N'ajoute aucune balise absente" not in systeme
    assert "N'ajoute jamais de chœur" not in systeme
    assert "Ne recopie pas les parenthèses" not in systeme


def test_audace_une_seule_phrase_par_niveau():
    assert Projet().audace == "équilibrée"
    for cible, messages in (
        ("paroles", messages_paroles),
        ("style", messages_style),
    ):
        for niveau, phrase in PHRASES_AUDACE[cible].items():
            systeme = messages(projet_valide(audace=niveau))[0]["content"]
            assert phrase in systeme
            for autre, autre_phrase in PHRASES_AUDACE[cible].items():
                if autre != niveau:
                    assert autre_phrase not in systeme
    defaut = _systeme_paroles(Projet())
    assert PHRASES_AUDACE["paroles"]["équilibrée"] in defaut
    inconnue = _systeme_paroles(projet_valide(audace="folle"))
    assert PHRASES_AUDACE["paroles"]["équilibrée"] in inconnue
    assert PHRASES_AUDACE["paroles"]["sobre"] not in inconnue
    assert PHRASES_AUDACE["paroles"]["inventive"] not in inconnue
    systeme_parametres = messages_parametres("ballade", "pluie")[0]["content"]
    assert PHRASES_AUDACE["parametres"]["équilibrée"] in systeme_parametres
    assert PHRASES_AUDACE["parametres"]["sobre"] not in systeme_parametres
    assert PHRASES_AUDACE["parametres"]["inventive"] not in systeme_parametres


def test_exclusion_presente_quel_que_soit_le_niveau_d_audace():
    for niveau in ("sobre", "équilibrée", "inventive"):
        systeme = _systeme_paroles(projet_valide(exclude="cris", audace=niveau))
        assert "Évite et exclus précisément" in systeme
        assert "cris" in systeme


def test_style_annonce_les_drops_seulement_s_il_y_en_a():
    sans = messages_style(projet_valide())[0]["content"]
    assert "montées et des drops" not in sans
    assert "1000" in sans
    assert "une seule ligne" in sans
    avec_drop = messages_style(
        projet_valide(structure=[Section(nom="Build-up"), Section(nom="Drop")])
    )[0]["content"]
    assert "montées et des drops" in avec_drop
    assert "1000" in avec_drop
    assert "une seule ligne" in avec_drop


def test_traduction_mentionne_les_onomatopees():
    systeme = messages_traduction("[Verse]\nhello\n(oh)")[0]["content"]
    assert "onomatopées" in systeme


def test_structure_instrumentale_selon_la_forme_et_l_audace():
    libre = messages_structure_instrumentale(
        projet_valide(instrumental=True, audace="inventive")
    )[0]["content"]
    assert "aucune ligne chantée" in libre.lower()
    assert "instrument et la nuance" in libre
    assert "<" not in libre
    assert "[Intro]" not in libre
    assert "[Guitar Solo]" not in libre
    assert "N'ajoute, ne retire et ne fusionne aucune section" not in libre
    assert PHRASES_AUDACE["paroles"]["inventive"] in libre
    assert PHRASES_AUDACE["paroles"]["sobre"] not in libre

    imposee = messages_structure_instrumentale(
        projet_valide(
            instrumental=True,
            exclude="batterie",
            structure=[Section(nom="Intro"), Section(nom="Solo"), Section(nom="Outro")],
        )
    )[0]["content"]
    assert "N'ajoute, ne retire et ne fusionne aucune section" in imposee
    assert "Évite et exclus précisément" in imposee
    assert "batterie" in imposee


def test_images_propres_au_morceau_sans_exemple():
    projet = projet_valide()
    paroles = messages_paroles(projet)[0]["content"]
    style = messages_style(projet)[0]["content"]
    titre = messages_titre(projet)[0]["content"]
    instrumental = messages_structure_instrumentale(projet)[0]["content"]
    assert "propres à ce morceau" in paroles
    assert "autre chanson" in paroles
    assert "propres à ce morceau" in style
    assert "autre chanson" not in style
    assert "n'importe quelle chanson" in titre
    assert "autre chanson" not in titre
    assert "propres à ce morceau" not in titre
    for texte in (paroles, style, titre, instrumental):
        minuscule = texte.lower()
        assert "néon" not in minuscule
        assert "neon" not in minuscule
        assert "Évite et exclus précisément" not in texte

    porte = projet_valide(exclude="batterie", mots_uses="néon\npluie acide")
    for messages in (
        messages_paroles,
        messages_style,
        messages_titre,
        messages_structure_instrumentale,
    ):
        systeme = messages(porte)[0]["content"]
        assert "Évite et exclus précisément" in systeme
        assert "néon" in systeme
        assert "batterie" in systeme
        assert "pluie acide" in systeme
        assert "paroles et titre" in systeme


def test_images_frequentes_comptent_les_morceaux():
    from suno_prompt.core.images import CONSEIL_MOTS_USES, formuler_images, images_frequentes
    from suno_prompt.core.sortie import contient_terme_exclu, exclusions_du_projet

    images = images_frequentes(
        [
            "le néon brille le néon",
            "encore le néon",
            "neon lights",
            "la pluie tombe",
        ]
    )
    assert images[0] == ("néon", 3)
    assert all(mot != "pluie" for mot, _nombre in images)
    nuit = images_frequentes(["la nuit tombe", "encore la nuit", "nuit noire"])
    assert ("nuit", 3) in nuit
    assert "Évite et exclus précisément" not in messages_paroles(projet_valide())[0]["content"]
    assert CONSEIL_MOTS_USES in formuler_images([])
    assert CONSEIL_MOTS_USES in formuler_images(images)

    projet = projet_valide(mots_uses="néon, pluie acide")
    texte = exclusions_du_projet(projet)
    assert contient_terme_exclu("the neon rain", texte)
    assert contient_terme_exclu("sous la pluie acide", texte)
    assert not contient_terme_exclu("la pluie tombe", texte)
    assert not contient_terme_exclu("acide", texte)


def _empreinte_projet(projet):
    return (
        projet.theme,
        list(projet.styles),
        list(projet.instruments),
        list(projet.voix_types),
        list(projet.voix_timbres),
        projet.tempo_bpm,
        projet.tonalite,
        projet.tonalite_libre,
        projet.mode_musical,
        projet.signature_rythmique,
        [
            (
                section.nom,
                section.lignes,
                section.rimes,
                section.ambiance,
                section.intensite,
                section.vocal,
                section.paroles,
                list(section.voix),
                section.voix_libre,
                section.interpretation,
            )
            for section in projet.structure
        ],
    )


def test_assainir_parametres_donne_le_meme_resultat():
    payload = {
        "theme": "  pluie sur le quai  ",
        "styles": "Hard Style, Pop, Pop",
        "instruments": ["Piano", "Piano"],
        "voix_types": ["Femme"],
        "voix_timbres": ["Douce / soft"],
        "tempo_bpm": "96 BPM",
        "tonalite": "ré",
        "mode_musical": "mineur",
        "signature_rythmique": "4/4",
        "structure": [
            {
                "nom": "Couplet",
                "lignes": "4 lignes",
                "rimes": "une longue phrase",
                "intensite": "forte",
                "vocal": "scream",
                "paroles": "chant",
                "voix": ["Female Vocal", "Femme"],
                "ambiance": "pluie froide sur le quai de la gare",
                "interpretation": "[massive male choir]\nchanting in unison and again more words beyond",
            },
            {"nom": "Toto"},
            "Refrain",
            *[{"nom": "Verse"} for _ in range(30)],
        ],
    }
    for fabrique in (
        lambda: Projet(instrumental=True),
        lambda: Projet(
            theme="déjà écrit",
            styles=["Metal"],
            tempo_bpm=100,
            structure=[Section(nom="Intro")],
        ),
    ):
        direct = fabrique()
        via = fabrique()
        appliquer_parametres_ia(direct, payload)
        appliquer_parametres_ia(via, assainir_parametres(payload))
        assert _empreinte_projet(direct) == _empreinte_projet(via)

    propre = assainir_parametres(payload)
    assert propre == assainir_parametres(propre)
    assert propre["tempo_bpm"] == 96
    assert "tempo_bpm" not in assainir_parametres({"tempo_bpm": 20})
    assert "tempo_bpm" not in assainir_parametres({"tempo_bpm": "Auto"})
    assert len(propre["structure"]) == 24
    assert [section["nom"] for section in propre["structure"][:2]] == ["Verse", "Toto"]
    interpretation = propre["structure"][0]["interpretation"]
    assert "[" not in interpretation
    assert "]" not in interpretation
    assert "\n" not in interpretation
    assert len(interpretation.split()) <= 10
    assert len(interpretation) <= 80
    assert interpretation.startswith("massive male choir")
    assert assainir_parametres("pas un objet") == {}
    assert assainir_parametres({"theme": "reste", "tempo_bpm": 20})["theme"] == "reste"


def test_une_section_inconnue_reste_a_sa_place():
    from suno_prompt.core.assistant import comparer

    brut = {
        "structure": [
            {"nom": "Interlude"},
            {
                "nom": "Verse 4",
                "lignes": 6,
                "ambiance": "pluie fine",
                "rimes": "ABAB",
            },
            {"nom": "Chorus 2", "voix": ["Narrator"], "lignes": 4},
        ]
    }
    propre = assainir_parametres(brut)
    assert [section["nom"] for section in propre["structure"]] == [
        "Interlude",
        "Verse 4",
        "Chorus 2",
    ]
    verse = propre["structure"][1]
    assert verse["lignes"] == 6
    assert verse["ambiance"] == "pluie fine"
    assert verse["rimes"] == "ABAB"
    refrain = propre["structure"][2]
    assert refrain["voix"] == []
    assert refrain["voix_libre"] == "Narrator"
    assert [section["nom"] for section in assainir_parametres(
        {"structure": [{"nom": "Refrain 2"}, {"nom": ""}, {"nom": "???"}]}
    )["structure"]] == ["Chorus 2"]

    texte = " ".join(changement.libelle for changement in comparer(projet_valide(), brut))
    assert "Narrator" not in texte
    assert "hors catalogue" not in texte


def test_tempo_mode_et_mesure_hors_liste_sont_gardes():
    from suno_prompt.core.assistant import comparer

    brut = {
        "tempo_bpm": 230,
        "mode_musical": "Dorien",
        "signature_rythmique": "7/8",
        "structure": [{"nom": "Verse", "lignes": 16}],
    }
    propre = assainir_parametres(brut)
    assert propre["tempo_bpm"] == 230
    assert propre["mode_musical"] == "Dorien"
    assert propre["signature_rythmique"] == "7/8"
    assert propre["structure"][0]["lignes"] == 16
    assert "tempo_bpm" not in assainir_parametres({"tempo_bpm": 20})
    assert "tempo_bpm" not in assainir_parametres({"tempo_bpm": 301})
    assert assainir_parametres({"tempo_bpm": 40})["tempo_bpm"] == 40
    assert assainir_parametres({"tempo_bpm": 300})["tempo_bpm"] == 300

    texte = " ".join(changement.libelle for changement in comparer(projet_valide(), brut))
    assert "230" in texte
    assert "hors catalogue : Dorien" in texte
    assert "hors catalogue : 7/8" in texte
    assert "16 lignes" in texte


def test_le_prefill_conseille_le_catalogue_sans_l_imposer():
    import re

    systeme = messages_parametres("note", "sujet")[0]["content"]
    assert "liste vide" not in systeme
    assert "copie les chaînes exactement" in systeme
    debut = systeme.index("Exemple de forme")
    fin = systeme.index("La structure réelle")
    bloc = systeme[debut:fin]
    bloc = bloc[bloc.index("{") : bloc.rindex("}") + 1]
    cles = {
        "theme",
        "styles",
        "instruments",
        "voix_types",
        "voix_timbres",
        "tempo_bpm",
        "tonalite",
        "mode_musical",
        "signature_rythmique",
        "structure",
        "nom",
        "lignes",
        "rimes",
        "ambiance",
        "intensite",
        "vocal",
        "paroles",
        "voix",
        "voix_libre",
        "personnages",
        "balise",
        "qui",
        "facon",
        "timbres",
        "cite",
        "repliques",
    }
    for citation in re.findall(r'"([^"\\]*)"', bloc):
        assert citation in cles or citation in {"", "…"}


def test_un_placeholder_de_forme_est_ignore():
    vide = assainir_parametres(
        {"theme": "…", "styles": ["…"], "structure": [{"nom": "…"}]}
    )
    assert "theme" not in vide
    assert "styles" not in vide
    assert "structure" not in vide

    points = assainir_parametres(
        {"theme": "...", "styles": ["..."], "structure": [{"nom": "..."}]}
    )
    assert "theme" not in points
    assert "styles" not in points
    assert "structure" not in points

    garde = assainir_parametres(
        {
            "theme": "une note",
            "styles": ["Pop", "…", "..."],
            "instruments": ["…"],
            "voix_types": ["..."],
            "voix_timbres": ["…"],
            "tempo_bpm": 0,
            "structure": [
                {"nom": "Verse", "ambiance": "…", "voix": ["…", "Femme"], "vocal": "..."}
            ],
        }
    )
    assert garde["theme"] == "une note"
    assert garde["styles"] == ["Pop"]
    assert "instruments" not in garde
    assert "voix_types" not in garde
    assert "voix_timbres" not in garde
    assert "tempo_bpm" not in garde
    assert garde["structure"][0]["nom"] == "Verse"
    assert garde["structure"][0]["ambiance"] == ""
    assert garde["structure"][0]["voix"] == ["Femme"]
    assert garde["structure"][0]["vocal"] == "auto"


def test_un_placeholder_musical_est_ignore():
    from suno_prompt.core.assistant import valider_proposition

    vide = assainir_parametres(
        {
            "theme": "brume",
            "tonalite": "…",
            "mode_musical": "…",
            "signature_rythmique": "...",
        }
    )
    assert vide["theme"] == "brume"
    assert "tonalite" not in vide
    assert "mode_musical" not in vide
    assert "signature_rythmique" not in vide
    assert "hors_catalogue" not in vide

    points = valider_proposition(
        {
            "theme": "brume",
            "tonalite": "...",
            "mode_musical": "...",
            "signature_rythmique": "…",
            "exclude": "…",
        }
    )
    assert points["theme"] == "brume"
    assert "tonalite" not in points
    assert "mode_musical" not in points
    assert "signature_rythmique" not in points
    assert "exclude" not in points
    assert "hors_catalogue" not in points

    garde = valider_proposition(
        {
            "theme": "brume",
            "tonalite": "Do",
            "mode_musical": "Mineur",
            "signature_rythmique": "4/4",
            "exclude": "sans cri",
        }
    )
    assert garde["tonalite"] == "Do"
    assert garde["mode_musical"] == "Mineur"
    assert garde["signature_rythmique"] == "4/4"
    assert garde["exclude"] == "sans cri"


def test_la_banniere_ignore_la_voix_libre_et_reste_courte():
    from suno_prompt.core.assistant import comparer
    from suno_prompt.core.modeles import Projet
    from suno_prompt.core.parametres_ia import mention_hors_catalogue_appliquee

    mention = mention_hors_catalogue_appliquee(
        Projet(),
        {
            "structure": [
                {"nom": "Verse", "voix_libre": "Narrator"},
                {
                    "nom": "Zzzpart",
                    "voix_libre": "une phrase française longue",
                },
            ]
        },
    )
    assert "Narrator" not in mention
    assert "phrase française" not in mention
    assert "Zzzpart" in mention
    assert "Verse" not in mention

    noms = [f"Zzzpart{numero}" for numero in range(10)]
    courte = mention_hors_catalogue_appliquee(
        Projet(),
        {"structure": [{"nom": nom} for nom in noms]},
    )
    assert "Zzzpart0" in courte
    assert "Zzzpart2" in courte
    assert "Zzzpart3" not in courte
    assert "et 7 autres" in courte

    libelle = next(
        changement.libelle
        for changement in comparer(Projet(), {"structure": [{"nom": nom} for nom in noms]})
        if changement.champ == "structure"
    )
    hors = libelle.split("hors catalogue", 1)[1]
    assert "Zzzpart3" not in hors
    assert "et 7 autres" in hors


def test_les_repliques_decrites_dans_le_prompt_de_paroles():
    from suno_prompt.core.modeles import VoixNommee
    from suno_prompt.core.prompts import messages_retouche_paroles

    santa = VoixNommee(cle="santa", nom="Santa", qui="Homme")
    groot = VoixNommee(cle="groot", nom="Groot", qui="Homme")
    projet = projet_valide(
        voix=[santa, groot],
        structure=[
            Section(
                nom="Verse 1",
                lignes=4,
                voix_citees=["santa", "groot"],
                repliques=[
                    {"voix": "santa", "lignes": 2},
                    {"voix": "groot", "lignes": 2},
                ],
            ),
            Section(
                nom="Chorus",
                lignes=4,
                voix_citees=["santa", "groot"],
                repliques={"mode": "alterner", "lignes": 2},
            ),
        ],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "[Verse 1: Santa, Male Vocal]" not in systeme
    assert "[Santa, Male Vocal]" in systeme
    assert "[Groot, Male Vocal]" in systeme
    assert "[Groot] [Male Vocal]" not in systeme
    assert "Santa (2)" in systeme
    assert "Groot (2)" in systeme
    assert "4 lignes" in systeme
    assert "alternance toutes les 2 lignes" in systeme
    assert "[Chorus: Santa, Male Vocal]" not in systeme
    assert "[Chorus]" in systeme
    retouche = messages_retouche_paroles(projet, "", ["Verse 1"], "raccourcis")[0]["content"]
    assert "Santa (2)" in retouche
    assert "Groot (2)" in retouche
    assert "Le nombre de lignes de la section est le total." in retouche


def test_un_couplet_sans_numero_n_est_pas_renomme():
    from suno_prompt.core.modeles import VoixNommee

    santa = VoixNommee(cle="santa", nom="Santa", qui="Homme")
    groot = VoixNommee(cle="groot", nom="Groot")
    projet = projet_valide(
        voix=[santa, groot],
        structure=[
            Section(nom="Verse", voix_citees=["santa"], repliques="une voix"),
            Section(nom="Verse", voix_citees=["groot"], repliques="une voix"),
        ],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert systeme.count("[Santa, Male Vocal]") == 1
    assert systeme.count("[Groot]") == 1
    assert "[Verse:" not in systeme
    assert "[Verse 1:" not in systeme


def test_une_balise_de_section_reste_sur_le_tag():
    from suno_prompt.core.modeles import VoixNommee

    santa = VoixNommee(cle="santa", nom="Santa")
    pont = VoixNommee(cle="pont", balise="Bridge")
    projet = projet_valide(
        voix=[santa, pont],
        structure=[
            Section(
                nom="Verse",
                lignes=4,
                voix_citees=["santa", "pont"],
                repliques=[
                    {"voix": "santa", "lignes": 2},
                    {"voix": "pont", "lignes": 2},
                ],
            )
        ],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "[Verse: Santa]" not in systeme
    assert "[Verse: Bridge]" not in systeme
    assert "[Santa]" in systeme
    assert "puis [Bridge]" in systeme


def test_les_tags_d_ensemble_voix_et_choeur():
    from suno_prompt.core.modeles import VoixNommee
    from suno_prompt.core.voix import mot_balise_voix

    assert mot_balise_voix(VoixNommee(cle="1")) == "Voice 1"
    assert mot_balise_voix(VoixNommee(cle="2")) == "Voice 2"
    carte = VoixNommee(cle="9")
    carte.numero_affiche = 4
    assert mot_balise_voix(carte) == "Voice 4"
    assert mot_balise_voix(VoixNommee(cle="c", effectif="plusieurs")) == "Choir"
    assert mot_balise_voix(VoixNommee(cle="s", nom="Santa", balise="Nick")) == "Nick"

    santa = VoixNommee(cle="santa", nom="Santa")
    groot = VoixNommee(cle="groot", nom="Groot")
    choeur = VoixNommee(cle="c", effectif="plusieurs")
    ensemble = messages_paroles(
        projet_valide(
            voix=[santa, groot],
            structure=[
                Section(
                    nom="Verse",
                    voix_citees=["santa", "groot"],
                    repliques="ensemble",
                )
            ],
        )
    )[0]["content"]
    assert "[Verse: Santa & Groot]" not in ensemble
    assert "[Santa & Groot]" not in ensemble
    assert "[Duet, Santa, Groot]" in ensemble
    assert "[Verse 1:" not in ensemble

    numeros = messages_paroles(
        projet_valide(
            structure=[
                Section(
                    nom="Chorus",
                    repliques=[
                        {"voix": "1", "lignes": 2},
                        {"voix": "2", "lignes": 2},
                    ],
                )
            ],
        )
    )[0]["content"]
    assert "[Chorus: Voice 1]" not in numeros
    assert "[Voice 1]" in numeros
    assert "[Voice 2]" in numeros

    groupe = messages_paroles(
        projet_valide(
            voix=[choeur],
            structure=[
                Section(nom="Chorus", voix_citees=["c"], repliques="ensemble")
            ],
        )
    )[0]["content"]
    assert "[Chorus: Choir]" not in groupe
    assert "[Choir]" in groupe


def test_le_style_nomme_la_relation_sans_exemple_de_genre():
    from suno_prompt.core.modeles import VoixNommee

    santa = VoixNommee(cle="santa", nom="Santa", qui="Homme")
    groot = VoixNommee(cle="groot", nom="Groot", qui="Homme")
    projet = projet_valide(
        voix=[santa, groot],
        structure=[
            Section(
                nom="Verse",
                voix_citees=["santa", "groot"],
                repliques="ensemble",
            )
        ],
    )
    messages = messages_style(projet)
    assert "Ce n'est pas un genre." in messages[0]["content"]
    assert "Relation des voix : Verse : ensemble." in messages[1]["content"]
    assert "contraste" not in messages[1]["content"].split("Relation des voix :", 1)[1]

    groot.qui = "Femme"
    contraste = messages_style(projet)[1]["content"]
    assert "Relation des voix : Verse : ensemble; contraste." in contraste

    seul = messages_style(projet_valide())
    assert "Ce n'est pas un genre." not in seul[0]["content"]
    assert "Relation des voix" not in seul[1]["content"]


def test_le_prefill_n_oriente_plus_vers_un_genre():
    systeme = messages_parametres("note", "sujet")[0]["content"]
    assistant = messages_assistant([], projet_valide(), "note")[0]["content"]
    for texte in (systeme, assistant):
        assert "Build-up et Drop" not in texte
        assert "morceau dance" not in texte
        assert "jamais Couplet" not in texte
        assert "jamais « Couplet »" not in texte
        assert "Valeurs autorisées" not in texte
