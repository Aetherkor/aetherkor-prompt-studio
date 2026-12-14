"""Balises par personnage, ligne vide, plusieurs façons, consignes positives."""

from suno_prompt.core.modeles import Section, VoixNommee
from suno_prompt.core.prompts import messages_assistant, messages_parametres, messages_paroles, messages_style
from suno_prompt.core.structure import (
    caracteriser_personnages,
    construire_tags_section,
    forme_balises_section,
)
from suno_prompt.core.texte import cle_section, decouper_sections, mettre_en_forme_paroles
from suno_prompt.core.voix import balise_voix
from tests.fakes import projet_valide


def _santa():
    return VoixNommee(
        cle="santa",
        nom="Santa",
        qui="Homme",
        facon=["Voix chuchotée", "Rap"],
        timbres=["Grave / deep"],
        techniques=["Vibrato"],
        effets=["hall"],
    )


def _groot():
    return VoixNommee(
        cle="groot",
        nom="Groot",
        qui="Femme",
        facon=["Voix parlée"],
        timbres=["Éthérée / airy"],
    )


def test_l_indication_libre_de_la_carte_rejoint_la_balise():
    elle = VoixNommee(cle="elle", nom="Elle", qui="Femme", libre="Breathy tone")
    assert balise_voix(elle) == "Elle, Female Vocal, Breathy tone"
    section = Section(
        nom="Verse",
        voix_citees=["elle"],
        repliques=[{"voix": "elle", "lignes": 2}],
    )
    projet = projet_valide(voix=[elle], structure=[section])
    forme = forme_balises_section(section, projet)
    assert "[Elle, Female Vocal, Breathy tone]" in forme
    systeme = messages_paroles(projet)[0]["content"]
    bloc = systeme.split("Indications à faire entendre", 1)[1]
    assert "Breathy tone" in bloc
    assert "rejoint la balise de cette voix" in bloc


def test_la_balise_d_un_personnage_garde_toutes_ses_facons_en_anglais():
    santa = _santa()
    assert balise_voix(santa) == "Santa, Male Vocal, Whisper, Rap, Deep, Vibrato, hall"
    assert "Parlé" not in balise_voix(_groot())
    assert balise_voix(_groot()) == "Groot, Female Vocal, Spoken, Airy"
    sans_nom = VoixNommee(cle="1", qui="Femme", facon=["chuchoté", "rappé"])
    assert balise_voix(sans_nom) == "Female Vocal, Whisper, Rap"
    assert "Voice 1" not in balise_voix(sans_nom)
    assert balise_voix(VoixNommee(cle="1")) == "Voice 1"
    assert "réverbération" not in balise_voix(
        VoixNommee(nom="A", qui="Homme", effets=["réverbération"])
    )


def test_chaque_personnage_a_sa_balise_sans_fusion():
    santa, groot = _santa(), _groot()
    couplet = Section(
        nom="Verse",
        voix_citees=["santa", "groot"],
        repliques=[
            {"voix": "santa", "lignes": 2},
            {"voix": "groot", "lignes": 2},
        ],
    )
    projet = projet_valide(voix=[santa, groot], structure=[couplet])
    forme = forme_balises_section(couplet, projet)
    assert forme.startswith("[Verse], ")
    assert "[Verse:" not in forme
    assert "[Santa, Male Vocal, Whisper, Rap, Deep, Vibrato, hall]" in forme
    assert "[Groot, Female Vocal, Spoken, Airy]" in forme
    assert "[Voice 1]" not in forme
    assert "[Groot] [Female Vocal]" not in forme
    assert "Parlé" not in forme
    systeme = messages_paroles(projet)[0]["content"]
    assert forme in systeme
    assert "sans ligne vide" in systeme
    assert "Une ligne vide sépare deux sections" in systeme


def test_un_nom_de_section_reste_apres_les_deux_points():
    pont = VoixNommee(cle="pont", balise="Bridge", qui="Homme")
    section = Section(
        nom="Verse",
        voix_citees=["pont"],
        repliques=[{"voix": "pont", "lignes": 2}],
    )
    forme = forme_balises_section(section, projet_valide(voix=[pont], structure=[section]))
    assert "[Bridge, Male Vocal]" in forme
    assert "[Verse:" not in forme
    assert "[Bridge]" not in forme
    texte = "[Verse]\n[Bridge, Male Vocal]\nligne un\nligne deux"
    blocs = decouper_sections(texte)
    assert len(blocs) == 1
    assert cle_section(blocs[0].nom) == "verse"


def test_la_ligne_vide_separe_les_prises_et_pas_la_balise_du_chant():
    santa, groot = _santa(), _groot()
    projet = projet_valide(voix=[santa, groot])
    texte = mettre_en_forme_paroles(
        "[Verse: Santa]\n\nligne un\nligne deux\n[Groot]\nligne trois\n[Chorus: Santa]\nrefrain",
        projet,
    )
    assert texte == (
        "[Verse]\n"
        "[Santa, Male Vocal, Whisper, Rap, Deep, Vibrato, hall]\n"
        "ligne un\n"
        "ligne deux\n"
        "\n"
        "[Groot, Female Vocal, Spoken, Airy]\n"
        "ligne trois\n"
        "\n"
        "[Chorus]\n"
        "[Santa, Male Vocal, Whisper, Rap, Deep, Vibrato, hall]\n"
        "refrain"
    )
    groupe = mettre_en_forme_paroles(
        "[Verse] [Female Vocal] [Whisper]\nbonjour\n[Parlé]\nsalut\n[Chorus]\nfin"
    )
    assert groupe == (
        "[Verse]\n"
        "[Female Vocal, Whisper]\n"
        "bonjour\n"
        "\n"
        "[Spoken]\n"
        "salut\n"
        "\n"
        "[Chorus]\n"
        "fin"
    )
    assert mettre_en_forme_paroles("[Intro] [warm pads, soft]\n[Drop] [acid stab]") == (
        "[Intro]\n"
        "[warm pads, soft]\n"
        "\n"
        "[Drop]\n"
        "[acid stab]"
    )


def test_whisper_et_rap_sont_reemis_ensemble():
    section = Section(nom="Verse", vocal="chuchoté", voix_libre="Rap")
    tags = construire_tags_section(section)
    assert "Whisper" in tags
    assert "Rap" in tags


def test_le_style_nomme_chaque_voix():
    projet = projet_valide(
        voix=[_santa(), _groot()],
        structure=[
            Section(nom="Verse", voix_citees=["santa", "groot"], repliques="ensemble")
        ],
    )
    messages = messages_style(projet)
    assert "Santa, Male Vocal, Whisper, Rap, Deep, Vibrato, hall" in messages[1]["content"]
    assert "Groot, Female Vocal, Spoken, Airy" in messages[1]["content"]
    assert "pour que Suno les sépare" in messages[0]["content"]
    assert caracteriser_personnages(projet).startswith("voix à distinguer :")


def test_les_deux_interdictions_sont_devenues_des_principes():
    systeme = messages_parametres("une voix sans mots", "sujet")[0]["content"]
    assistant = messages_assistant([], projet_valide(), "une voix sans mots")[0]["content"]
    for texte in (systeme, assistant):
        assert "Ne propose pas l'instrumental à la place" not in texte
        assert "jamais un tag anglais" not in texte
        assert "garde les voix demandées" in texte
    assert "écrit comme dans la liste" in systeme
    assert "propose la voix sans paroles, pas l'instrumental" not in assistant
