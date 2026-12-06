"""Voix séparées, anciens libellés et balises. Dossiers temporaires, aucun appel."""

import json

import pytest

from suno_prompt.core.modeles import Section
from suno_prompt.core.sortie import (
    avertissements_sens_ambigu,
    retirer_segments_exclus,
    synonymes_a_citer,
)
from suno_prompt.core.structure import avertissement_section, construire_tags_section
from suno_prompt.providers.generation import champs_depuis_balises


def test_exclure_un_geste_garde_le_geste_voisin():
    assert "spoken" not in " ".join(synonymes_a_citer("Rap")).casefold()
    assert retirer_segments_exclus("spoken word intro, rap vocal", "Rap") == "spoken word intro"
    assert "growl" not in " ".join(synonymes_a_citer("Scream")).casefold()
    assert retirer_segments_exclus("growl vocals, screamed hook", "Scream") == "growl vocals"


def test_les_balises_des_voix_separees():
    assert construire_tags_section(Section(nom="Verse", voix=["Rap"])) == ["Rap"]
    assert construire_tags_section(Section(nom="Verse", voix=["Growl"])) == ["Growl"]
    assert construire_tags_section(Section(nom="Verse", voix=["Voix chuchotée"])) == ["Whisper"]
    assert champs_depuis_balises("[Verse] [Rap]")["vocal"] == "rappé"
    assert champs_depuis_balises("[Verse] [Rap]")["voix"] == []


def test_les_anciens_libelles_sont_relus_sans_partir_dans_le_champ_libre(tmp_path):
    from suno_prompt.storage.prompts import projet_depuis_enregistrement
    from suno_prompt.storage.reglages import projet_depuis_donnees
    from suno_prompt.storage.structures import charger_structures

    chanson = {
        "theme": "une note",
        "style_musical": "Pop",
        "instruments": ["Alto", "Piano"],
        "voix_types": ["Rap / spoken word", "Duo (homme + femme)"],
        "structure": [
            {
                "nom": "Verse",
                "voix": ["Scream / growl", "Voix chuchotée / parlée"],
                "voix_libre": "",
            }
        ],
    }
    (tmp_path / "chanson.json").write_text(
        json.dumps(chanson, ensure_ascii=False), encoding="utf-8"
    )
    projet = projet_depuis_enregistrement(json.loads((tmp_path / "chanson.json").read_text(encoding="utf-8")))
    assert projet.instruments == ["Alto (violon alto)", "Piano"]
    assert projet.voix_types == ["Rap", "Duo"]
    assert projet.structure[0].voix == ["Scream", "Voix parlée"]
    assert projet.structure[0].voix_libre == ""
    assert "Zzz" not in projet.instruments
    inconnu = projet_depuis_enregistrement(
        {"theme": "une note", "style_musical": "Pop", "voix_types": ["Zzz voix"], "structure": []}
    )
    assert inconnu.voix_types == ["Zzz voix"]

    relu, brief = projet_depuis_donnees(
        {
            "theme": "une note",
            "instruments": ["Alto"],
            "voix_types": ["Duo (homme + femme)"],
            "structure": [{"nom": "Verse", "voix": ["Rap / spoken word"], "voix_libre": ""}],
        }
    )
    assert brief == ""
    assert relu.instruments == ["Alto (violon alto)"]
    assert relu.voix_types == ["Duo"]
    assert relu.structure[0].voix == ["Rap"]
    assert relu.structure[0].voix_libre == ""

    dossier = tmp_path / "saved_structures"
    dossier.mkdir()
    (dossier / "structures.json").write_text(
        json.dumps(
            {
                "Forme": {
                    "structure": [
                        {"nom": "Verse", "voix": ["Scream / growl"], "voix_libre": ""}
                    ]
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    data, erreurs = charger_structures(dossier)
    assert erreurs == []
    assert data["Forme"]["structure"][0]["voix"] == ["Scream"]
    assert "Scream / growl" in (dossier / "structures.json").read_text(encoding="utf-8")


def test_basse_et_alto_separent_les_deux_sens():
    assert avertissements_sens_ambigu("Basse")
    assert "voix" in avertissements_sens_ambigu("Basse")[0]
    assert avertissements_sens_ambigu("Basse") == avertissements_sens_ambigu("Basse, Basse")
    assert avertissements_sens_ambigu("Basse électrique") == []
    assert retirer_segments_exclus("deep sub bass, bass vocal", "Basse (voix)") == "deep sub bass"
    assert "viola" in [forme.casefold() for forme in synonymes_a_citer("Alto (violon alto)")]
    garde = retirer_segments_exclus("alto vocal, viola line", "Alto (violon alto)")
    assert "viola" not in garde.casefold()
    assert "alto vocal" in garde


def test_une_balise_seule_basse_alto_ou_tenor():
    chant = champs_depuis_balises("[Verse] [Bass]")
    assert chant["voix"] == ["Basse"]
    assert chant["interpretation"] == ""
    instrumental = champs_depuis_balises("[Verse] [Bass]", instrumentale=True)
    assert instrumental["voix"] == []
    assert instrumental["interpretation"] == "Bass"
    pause = champs_depuis_balises("[Instrumental Break] [Alto]")
    assert pause["voix"] == []
    assert pause["interpretation"] == "Alto"
    assert champs_depuis_balises("[Verse] [Tenor]")["voix"] == ["Ténor"]
    assert champs_depuis_balises("[Verse] [heavy bass drop, Female Vocal]")["interpretation"] == "heavy bass drop"


def test_une_voix_ne_va_pas_dans_l_ambiance():
    lu = champs_depuis_balises("[Verse] [Duet, warm, dark]")
    assert lu["voix"] == ["Duo"]
    assert lu["ambiance"] == "warm"
    assert "Duet" not in lu["ambiance"]
    assert "Duet" not in lu["interpretation"]
    formule = champs_depuis_balises("[Verse] [male and female duet]")
    assert formule["voix"] == []
    assert formule["ambiance"] == ""
    assert formule["voix_libre"] == "male and female duet"


def test_les_avertissements_suivent_les_gestes():
    assert avertissement_section(Section(nom="Verse", voix=["Rap"], vocal="chanté")) == ""
    note = avertissement_section(Section(nom="Verse", voix=["Scream"], vocal="chuchoté"))
    assert "Scream" in note and "chuchoté" in note
    assert note.count("Scream") == 1
    assert avertissement_section(
        Section(nom="Verse", voix_libre="spoken intro then sung", vocal="chanté")
    ) == ""
    assert avertissement_section(
        Section(nom="Verse", voix=["Duo", "Scream"], vocal="chuchoté")
    ) == ""


def test_la_note_de_double_sens_s_affiche(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    assert compositeur.note_sens.isHidden()
    compositeur.exclude.setText("Basse")
    qapp.processEvents()
    assert compositeur.note_sens.isHidden() is False
    assert "Basse électrique" in compositeur.note_sens.text()
    compositeur.exclude.setText("Piano")
    qapp.processEvents()
    assert compositeur.note_sens.isHidden()
    compositeur.close()
    qapp.processEvents()


def test_un_nom_de_voix_dans_un_instrument_reste_une_interpretation():
    for ligne in (
        "[Verse] [Soprano sax solo]",
        "[Verse] [Baritone sax]",
        "[Verse] [choir pad]",
        "[Verse] [vocoder lead]",
        "[Verse] [piano trio]",
    ):
        lu = champs_depuis_balises(ligne)
        assert lu["voix_libre"] == ""
        assert lu["voix"] == []
        assert lu["interpretation"] == ligne.split("[", 2)[2].rstrip("]")
        assert lu["ambiance"] == ""

    for ligne in ("[Verse] [male and female duet]", "[Verse] [warm male vocal]"):
        lu = champs_depuis_balises(ligne)
        assert lu["voix"] == []
        assert lu["ambiance"] == ""
        assert lu["interpretation"] == ""
        assert lu["voix_libre"] == ligne.split("[", 2)[2].rstrip("]")


def test_une_retouche_ajoute_la_formule_sans_effacer_la_voix_libre():
    from suno_prompt.providers.generation import retoucher_interpretation
    from tests.fakes import FauxTransport, client_pour, projet_valide

    paroles = "[Verse]\nligne une\n\n[Chorus]\nrefrain doux"
    couplet = Section(nom="Verse", voix_libre="warm low voice")
    projet = projet_valide(structure=[couplet, Section(nom="Chorus")])
    transport = FauxTransport().preparer("[Verse] [male and female duet]\nligne une")
    retoucher_interpretation(
        projet,
        client_pour("DeepSeek", transport),
        paroles,
        ["Verse"],
        "une voix",
        "night",
    )
    assert couplet.voix_libre == "warm low voice, male and female duet"
    assert len(transport.requetes) == 1


def test_intro_basse_ou_alto_reste_une_interpretation_en_auto():
    intro = champs_depuis_balises("[Intro] [Bass]", paroles="auto")
    assert intro["voix"] == []
    assert intro["interpretation"] == "Bass"
    intro_2 = champs_depuis_balises("[Intro 2] [Alto]", paroles="auto")
    assert intro_2["voix"] == []
    assert intro_2["interpretation"] == "Alto"
    assert champs_depuis_balises("[Verse] [Bass]", paroles="auto")["voix"] == ["Basse"]
    assert champs_depuis_balises("[Intro] [Bass]", paroles="paroles")["voix"] == ["Basse"]
    assert champs_depuis_balises("[Intro] [Bass]")["voix"] == ["Basse"]


def test_deux_facons_restent_et_la_voix_libre_ne_grossit_pas():
    from suno_prompt.providers.generation import retoucher_interpretation
    from tests.fakes import FauxTransport, client_pour, projet_valide

    lu = champs_depuis_balises("[Verse] [Whisper, Rap]")
    assert lu["vocal"] == "chuchoté"
    assert lu["vocaux"] == ["chuchoté", "rappé"]
    assert lu["voix"] == []

    paroles = "[Verse]\nligne une\n[Chorus]\nrefrain"
    section = Section(nom="Verse")
    projet = projet_valide(structure=[section, Section(nom="Chorus")])
    transport = FauxTransport()
    transport.preparer("[Verse] [Whisper, Rap]\nligne une")
    transport.preparer("[Verse] [Whisper, Rap]\nligne une")
    for _tour in range(2):
        retoucher_interpretation(
            projet,
            client_pour("DeepSeek", transport),
            paroles,
            ["Verse"],
            "chuchoté puis rappé",
            "night",
        )
    assert section.vocal == "chuchoté"
    assert section.voix_libre == "rappé"
    assert section.voix == []

    deja = Section(nom="Verse", voix_libre="warm low voice, Rap")
    projet_deja = projet_valide(structure=[deja, Section(nom="Chorus")])
    transport_deja = FauxTransport().preparer("[Verse] [Whisper, Rap]\nligne une")
    retoucher_interpretation(
        projet_deja,
        client_pour("DeepSeek", transport_deja),
        paroles,
        ["Verse"],
        "chuchoté puis rappé",
        "night",
    )
    assert deja.vocal == "chuchoté"
    assert deja.voix_libre == "warm low voice, Rap"

    attrape = Section(nom="Verse", voix_libre="attrape")
    projet_attrape = projet_valide(structure=[attrape, Section(nom="Chorus")])
    transport_attrape = FauxTransport().preparer("[Verse] [Whisper, Rap]\nligne une")
    retoucher_interpretation(
        projet_attrape,
        client_pour("DeepSeek", transport_attrape),
        paroles,
        ["Verse"],
        "chuchoté puis rappé",
        "night",
    )
    assert attrape.voix_libre == "attrape, rappé"


def test_une_retouche_ne_modifie_pas_la_carte_d_une_voix_citee():
    from suno_prompt.core.modeles import VoixNommee
    from suno_prompt.providers.generation import retoucher_interpretation
    from tests.fakes import FauxTransport, client_pour, projet_valide

    santa = VoixNommee(cle="Santa", nom="Santa", qui="Homme")
    section = Section(nom="Verse", voix=["Homme"], voix_citees=["Santa"])
    projet = projet_valide(
        voix=[santa],
        voix_types=["Ancien"],
        structure=[section],
    )
    paroles = "[Verse]\nligne une"
    transport = FauxTransport()
    transport.preparer("[Verse] [Female Vocal, Whisper]\nligne une")
    transport.preparer("soft night")
    transport.preparer("[Verse] [Female Vocal, Whisper]\nligne une")
    transport.preparer("soft night")
    for _tour in range(2):
        retoucher_interpretation(
            projet,
            client_pour("DeepSeek", transport),
            paroles,
            ["Verse"],
            "voix de femme, chuchotée",
            "night",
        )
    assert section.voix_citees == ["Santa"]
    assert santa.facon == []
    assert len(projet.voix) == 1
    assert section.vocal == "chuchoté"
    assert section.voix_libre == "Female Vocal"
    assert section.voix == ["Homme"]
    assert projet.voix_types == ["Homme"]


def test_une_carte_sans_citation_n_ecrit_pas_la_voix_du_tag():
    from suno_prompt.core.modeles import VoixNommee
    from suno_prompt.providers.generation import retoucher_interpretation
    from tests.fakes import FauxTransport, client_pour, projet_valide

    homme = VoixNommee(cle="1", qui="Homme")
    section = Section(nom="Verse", voix=["Femme"])
    projet = projet_valide(
        voix=[homme],
        voix_types=["Femme", "Homme"],
        structure=[section, Section(nom="Chorus", voix=["Femme"])],
    )
    retoucher_interpretation(
        projet,
        client_pour(
            "DeepSeek",
            FauxTransport().preparer("[Verse] [Male Vocal]\nligne une"),
        ),
        "[Verse]\nligne une\n[Chorus]\nrefrain",
        ["Verse"],
        "voix d'homme",
        "night",
    )
    assert section.voix == ["Femme"]
    assert section.voix_libre == "Male Vocal"
    assert homme.facon == []
    assert len(projet.voix) == 1
    assert projet.voix_types == ["Femme", "Homme"]


def test_une_retouche_sans_formule_de_voix_garde_la_voix_libre():
    from suno_prompt.providers.generation import retoucher_interpretation
    from tests.fakes import FauxTransport, client_pour, projet_valide

    paroles = "[Verse]\nligne une\n\n[Chorus]\nrefrain doux"
    couplet = Section(nom="Verse", voix_libre="warm low voice")
    projet = projet_valide(structure=[couplet, Section(nom="Chorus")])
    transport = FauxTransport().preparer("[Verse] [close-mic]\nligne une")
    retoucher_interpretation(
        projet,
        client_pour("DeepSeek", transport),
        paroles,
        ["Verse"],
        "un micro proche",
        "night",
    )
    assert couplet.voix_libre == "warm low voice"
    assert couplet.interpretation == "close-mic"


def test_un_role_de_chanteur_reste_une_voix_libre():
    for ligne in (
        "[Verse] [lead vocal]",
        "[Verse] [bass voice]",
        "[Verse] [alto voice]",
    ):
        lu = champs_depuis_balises(ligne)
        assert lu["voix_libre"] == ligne.split("[", 2)[2].rstrip("]")
        assert lu["interpretation"] == ""
        assert lu["ambiance"] == ""


def test_un_effet_a_cote_d_un_mot_de_voix_reste_une_interpretation():
    for ligne in (
        "[Verse] [vocal chop]",
        "[Verse] [choir organ]",
        "[Verse] [FX vocal]",
    ):
        lu = champs_depuis_balises(ligne)
        assert lu["voix_libre"] == ""
        assert lu["voix"] == []
        assert lu["interpretation"] == ligne.split("[", 2)[2].rstrip("]")
        assert lu["ambiance"] == ""


def test_un_ancien_morceau_devient_des_voix_sans_reecrire_le_fichier(tmp_path):
    from suno_prompt.storage.prompts import projet_depuis_enregistrement

    ancien = {
        "theme": "une note",
        "style_musical": "Pop",
        "voix_types": ["Homme", "Femme"],
        "voix_timbres": ["Douce / soft"],
        "structure": [{"nom": "Verse", "voix": ["Homme"], "voix_libre": ""}],
    }
    chemin = tmp_path / "chanson.json"
    chemin.write_text(json.dumps(ancien, ensure_ascii=False), encoding="utf-8")
    octets = chemin.read_bytes()
    projet = projet_depuis_enregistrement(json.loads(chemin.read_text(encoding="utf-8")))
    assert chemin.read_bytes() == octets
    assert [(voix.nom, voix.qui, voix.cle) for voix in projet.voix] == [
        ("", "Homme", "Homme"),
        ("", "Femme", "Femme"),
    ]
    assert projet.voix_types == ["Homme", "Femme"]
    assert projet.voix_timbres == ["Douce / soft"]
    assert projet.structure[0].voix == ["Homme"]
    assert projet.structure[0].voix_citees == ["Homme"]
    assert projet.structure[0].repliques == "une voix"


def test_duo_devient_deux_voix_sans_nom_et_linconnu_reste():
    from suno_prompt.storage.prompts import projet_depuis_enregistrement

    projet = projet_depuis_enregistrement(
        {
            "theme": "une note",
            "style_musical": "Pop",
            "voix_types": ["Duo", "Zzz voix"],
            "structure": [
                {"nom": "Verse", "voix": ["Duo"]},
                {"nom": "Chorus", "voix": []},
            ],
        }
    )
    assert [(voix.cle, voix.nom) for voix in projet.voix] == [("1", ""), ("2", "")]
    assert projet.ensemble == ["Duo"]
    assert projet.voix_hors == ["Zzz voix"]
    assert "Duo" in projet.voix_types
    assert "Zzz voix" in projet.voix_types
    assert projet.structure[0].repliques == "ensemble"
    assert projet.structure[0].voix_citees == ["1", "2"]
    assert projet.structure[0].voix == ["Duo"]
    assert projet.structure[1].voix == []
    assert projet.structure[1].voix_citees == []
    assert projet.structure[1].repliques == "une voix"

    choeur = projet_depuis_enregistrement(
        {
            "theme": "une note",
            "style_musical": "Pop",
            "voix_types": ["Choeur / Chorale"],
            "structure": [{"nom": "Verse", "voix": ["Choeur / Chorale"]}],
        }
    )
    assert choeur.voix[0].cle == "choeur"
    assert choeur.voix[0].nom == ""
    assert choeur.voix[0].effectif == "plusieurs"
    assert "Choeur / Chorale" in choeur.voix_types
    assert choeur.structure[0].voix_citees == ["choeur"]
    assert choeur.structure[0].repliques == "ensemble"


def test_growl_et_chuchote_sur_la_meme_voix():
    note = avertissement_section(Section(nom="Verse", voix=["Growl"], vocal="chuchoté"))
    assert "Growl" in note and "chuchoté" in note
    duo = Section(
        nom="Verse",
        voix=["Duo", "Growl"],
        vocal="chuchoté",
        repliques="ensemble",
        voix_citees=["1", "2"],
    )
    assert avertissement_section(duo) == ""


def test_lire_projet_garde_santa_et_les_repliques(qapp, tmp_path):
    from suno_prompt.storage.prompts import projet_depuis_enregistrement
    from suno_prompt.storage.reglages import projet_depuis_donnees, projet_vers_donnees
    from suno_prompt.ui.compositeur import Compositeur

    repliques = [{"voix": "Santa", "lignes": 2}, {"voix": "1", "lignes": 2}]
    ancien = {
        "theme": "une note",
        "style_musical": "Pop",
        "voix_types": ["Femme"],
        "voix_timbres": [],
        "voix": [
            {
                "cle": "Santa",
                "nom": "Santa",
                "balise": "Santa",
                "qui": "Homme",
                "facon": [],
                "timbres": [],
                "libre": "",
                "techniques": [],
                "effets": [],
                "effectif": "",
            }
        ],
        "ensemble": [],
        "voix_hors": [],
        "structure": [
            {
                "nom": "Verse",
                "voix": ["Homme"],
                "voix_citees": ["Santa"],
                "repliques": repliques,
                "voix_libre": "",
            }
        ],
    }
    chemin = tmp_path / "chanson.json"
    chemin.write_text(json.dumps(ancien, ensure_ascii=False), encoding="utf-8")
    octets = chemin.read_bytes()
    projet = projet_depuis_enregistrement(json.loads(chemin.read_text(encoding="utf-8")))
    assert chemin.read_bytes() == octets
    assert projet.voix_types == ["Homme"]
    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    compositeur.afficher_projet(projet)
    qapp.processEvents()
    cartes = compositeur.editeur_voix.cartes()
    assert cartes[0]["nom"] == "Santa"
    assert cartes[0]["qui"] == "Homme"
    relu = compositeur.lire_projet()
    assert relu.voix[0].nom == "Santa"
    assert relu.voix[0].cle == "Santa"
    assert relu.structure[0].voix_citees == ["Santa"]
    assert relu.structure[0].repliques == repliques
    donnees = projet_vers_donnees(relu)
    encore, _brief = projet_depuis_donnees(donnees)
    assert encore.voix[0].nom == "Santa"
    assert encore.voix[0].cle == "Santa"
    assert encore.structure[0].repliques == repliques
    compositeur.close()
    qapp.processEvents()


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def test_ajouter_santa_garde_le_nom_et_la_cle(qapp, tmp_path):
    from suno_prompt.storage.reglages import projet_depuis_donnees, projet_vers_donnees
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    cle = compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    qapp.processEvents()
    assert cle == "Santa"
    projet = compositeur.lire_projet()
    assert projet.voix[0].nom == "Santa"
    assert projet.voix[0].cle == cle
    relu, _brief = projet_depuis_donnees(projet_vers_donnees(projet))
    assert relu.voix[0].nom == "Santa"
    assert relu.voix[0].cle == cle
    compositeur.close()
    qapp.processEvents()


def test_plusieurs_voix_et_une_voix_de_groupe(qapp, tmp_path):
    from PySide6.QtWidgets import QCheckBox

    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    compositeur.editeur_voix.ajouter_voix(qui="Homme")
    qapp.processEvents()
    assert not compositeur.editeur_voix.plusieurs.isHidden()
    projet = compositeur.lire_projet()
    assert projet.ensemble == []
    assert "Duo" not in projet.voix_types
    assert all(case.text() != "Duo" for case in compositeur.findChildren(QCheckBox))
    compositeur.editeur_voix.ajouter_voix(groupe=True)
    qapp.processEvents()
    cartes = compositeur.editeur_voix.cartes()
    groupes = [carte for carte in cartes if carte["effectif"] == "plusieurs"]
    assert len(groupes) == 1
    assert groupes[0]["cle"] == "choeur"
    assert not compositeur.editeur_voix.bouton_groupe.isEnabled()
    compositeur.close()
    qapp.processEvents()


def test_un_ancien_duo_saffiche_sans_case(qapp, tmp_path):
    from suno_prompt.storage.prompts import projet_depuis_enregistrement
    from suno_prompt.ui.compositeur import Compositeur

    projet = projet_depuis_enregistrement(
        {
            "theme": "une note",
            "style_musical": "Pop",
            "voix_types": ["Duo", "Zzz voix"],
            "structure": [
                {"nom": "Verse", "voix": ["Duo"]},
                {"nom": "Chorus", "voix": []},
            ],
        }
    )
    compositeur = Compositeur(tmp_path)
    compositeur.afficher_projet(projet)
    qapp.processEvents()
    cartes = compositeur.editeur_voix.cartes()
    assert [carte["cle"] for carte in cartes] == ["1", "2"]
    assert [carte["libelle"] for carte in cartes] == ["Voix 1", "Voix 2"]
    assert not compositeur.editeur_voix.plusieurs.isHidden()
    assert compositeur.editeur_voix.hors() == ["Zzz voix"]
    assert all(carte["nom"] != "Zzz voix" for carte in cartes)
    relu = compositeur.lire_projet()
    assert relu.ensemble == ["Duo"]
    assert relu.voix_hors == ["Zzz voix"]
    assert relu.structure[0].voix_citees == ["1", "2"]
    assert relu.structure[0].repliques == "ensemble"
    assert relu.structure[1].voix_citees == []
    assert relu.structure[1].repliques == "une voix"
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    qapp.processEvents()
    encore = compositeur.lire_projet()
    assert encore.ensemble == []
    assert "Duo" not in encore.voix_types
    assert "Trio" not in encore.voix_types
    compositeur.close()
    qapp.processEvents()


def test_cocher_santa_ecrit_sa_cle_et_garde_scream(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme", balise="")
    compositeur.structure.definir([Section(nom="Verse", voix=["Scream"])])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    qapp.processEvents()
    section = compositeur.lire_projet().structure[0]
    assert section.voix_citees == ["Santa"]
    assert "Homme" in section.voix
    assert "Scream" in section.voix
    compositeur.close()
    qapp.processEvents()


def test_retirer_une_voix_retire_sa_cle_et_laisse_lautre(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    santa = compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    femme = compositeur.editeur_voix.ajouter_voix(qui="Femme")
    compositeur.structure.definir(
        [
            Section(
                nom="Verse",
                voix_citees=[santa, femme],
                repliques=[
                    {"voix": santa, "lignes": 2},
                    {"voix": femme, "lignes": 2},
                ],
            )
        ]
    )
    qapp.processEvents()
    compositeur.editeur_voix.retirer_voix(santa)
    qapp.processEvents()
    projet = compositeur.lire_projet()
    assert [voix.cle for voix in projet.voix] == [femme]
    assert projet.structure[0].voix_citees == [femme]
    assert projet.structure[0].repliques == [{"voix": femme, "lignes": 2}]
    compositeur.close()
    qapp.processEvents()


def test_vider_et_un_second_projet_ne_gardent_rien(qapp, tmp_path):
    from suno_prompt.core.modeles import Projet, VoixNommee
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.structure.definir([Section(nom="Verse", voix_citees=["Santa"])])
    qapp.processEvents()
    compositeur.vider()
    qapp.processEvents()
    assert compositeur.editeur_voix.cartes() == []
    assert compositeur.lire_projet().voix == []
    assert compositeur.lire_projet().structure == []
    compositeur.afficher_projet(
        Projet(theme="la mer", styles=["Pop"], voix=[VoixNommee(cle="Femme", qui="Femme")])
    )
    qapp.processEvents()
    assert [carte["nom"] for carte in compositeur.editeur_voix.cartes()] == [""]
    assert [carte["qui"] for carte in compositeur.editeur_voix.cartes()] == ["Femme"]
    assert compositeur.lire_projet().structure == []
    compositeur.close()
    qapp.processEvents()


def test_cles_femmes_et_personnage_homme_restent_distinctes(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    vide = compositeur.editeur_voix.ajouter_voix()
    assert vide == "voix"
    compositeur.lire_projet()
    compositeur.editeur_voix.definir_carte(vide, nom="Santa")
    assert compositeur.editeur_voix.cartes()[0]["cle"] == "Santa"
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    compositeur.editeur_voix.ajouter_voix(qui="Homme")
    compositeur.editeur_voix.ajouter_voix(nom="Homme")
    cartes = compositeur.editeur_voix.cartes()
    femmes = [carte["cle"] for carte in cartes if carte["qui"] == "Femme"]
    assert femmes == ["Femme", "Femme-2"]
    qui_homme = next(carte for carte in cartes if carte["qui"] == "Homme" and not carte["nom"])
    nom_homme = next(carte for carte in cartes if carte["nom"] == "Homme")
    assert nom_homme["cle"] == "Homme"
    assert qui_homme["cle"] == "Homme-2"
    solo = compositeur.editeur_voix.ajouter_voix(nom="choeur")
    groupe = compositeur.editeur_voix.ajouter_voix(groupe=True)
    assert solo != "choeur"
    assert groupe == "choeur"
    cles = [carte["cle"] for carte in compositeur.editeur_voix.cartes()]
    assert len(cles) == len(set(cles))
    compositeur.lire_projet()
    assert [carte["cle"] for carte in compositeur.editeur_voix.cartes()] == cles
    compositeur.close()
    qapp.processEvents()


def test_la_balise_est_copiee_une_fois_et_le_numero_reste(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    premiere = compositeur.editeur_voix.ajouter_voix()
    seconde = compositeur.editeur_voix.ajouter_voix()
    assert [carte["libelle"] for carte in compositeur.editeur_voix.cartes()] == [
        "Voix 1",
        "Voix 2",
    ]
    compositeur.editeur_voix.definir_carte(premiere, nom="Santa")
    carte = compositeur.editeur_voix.cartes()[0]
    assert carte["balise"] == "Santa"
    assert carte["cle"] == "Santa"
    compositeur.editeur_voix.definir_carte("Santa", nom="Nick")
    carte = compositeur.editeur_voix.cartes()[0]
    assert carte["balise"] == "Santa"
    assert carte["nom"] == "Nick"
    compositeur.editeur_voix.retirer_voix(carte["cle"])
    restante = compositeur.editeur_voix.cartes()[0]
    assert restante["libelle"] == "Voix 2"
    assert restante["numero"] == 2
    compositeur.close()
    qapp.processEvents()


def test_growl_et_chuchote_avertit_pour_une_seule_voix_citee(qapp, tmp_path):
    from suno_prompt.core.modeles import Projet, VoixNommee
    from suno_prompt.ui.compositeur import Compositeur

    une = Section(
        nom="Verse",
        voix=["Homme", "Growl"],
        vocal="chuchoté",
        voix_citees=["Santa"],
    )
    note = avertissement_section(une)
    assert "Growl" in note and "chuchoté" in note
    assert avertissement_section(
        Section(
            nom="Verse",
            voix=["Homme", "Growl"],
            vocal="chuchoté",
            voix_citees=["Santa", "Femme"],
        )
    ) == ""
    assert avertissement_section(
        Section(
            nom="Verse",
            voix=["Homme", "Growl"],
            vocal="chuchoté",
            voix_citees=["Santa"],
            repliques="ensemble",
        )
    ) == ""

    compositeur = Compositeur(tmp_path)
    compositeur.afficher_projet(
        Projet(
            theme="une note",
            styles=["Pop"],
            voix=[VoixNommee(cle="Santa", nom="Santa", qui="Homme", facon=["Growl"])],
            structure=[Section(nom="Verse", vocal="chuchoté", voix_citees=["Santa"])],
        )
    )
    qapp.processEvents()
    section = compositeur.structure.sections()[0]
    assert section.voix_citees == ["Santa"]
    assert "Homme" in section.voix and "Growl" in section.voix
    assert section.vocal == "chuchoté"
    texte = compositeur.structure.note_contradiction.text()
    assert "Growl" in texte and "chuchoté" in texte
    assert compositeur.structure.note_contradiction.isHidden() is False
    compositeur.close()
    qapp.processEvents()


def test_une_structure_perso_ancienne_relie_les_cases(qapp, tmp_path):
    from PySide6.QtWidgets import QLabel

    from suno_prompt.ui.compositeur import Compositeur

    (tmp_path / "structures.json").write_text(
        json.dumps(
            {
                "Ancienne": {
                    "structure": [
                        {"nom": "Verse", "voix": ["Homme"]},
                        {"nom": "Chorus", "voix": ["Duo"]},
                        {"nom": "Bridge", "voix": ["Scream"]},
                        {
                            "nom": "Outro",
                            "voix": ["Femme"],
                            "voix_citees": ["Santa"],
                            "repliques": "une voix",
                        },
                        {
                            "nom": "Pre-Chorus",
                            "voix": ["Homme"],
                            "repliques": [{"voix": "Santa", "lignes": 2}],
                        },
                    ]
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(qui="Homme")
    qapp.processEvents()
    compositeur.structure.combo_perso.setCurrentText("Ancienne")
    compositeur.structure._charger_perso()
    qapp.processEvents()

    editeur = compositeur.structure
    editeur.liste.setCurrentRow(1)
    qapp.processEvents()
    assert "Encore indiqué : Duo" not in [
        label.text() for label in editeur.findChildren(QLabel)
    ]
    relu = editeur.sections()
    assert relu[0].voix_citees == ["Homme"]
    assert relu[0].repliques == "une voix"
    assert relu[1].voix_citees == ["Homme"]
    assert relu[1].repliques == "ensemble"
    assert relu[3].voix_citees == ["Santa"]
    assert relu[3].repliques == "une voix"
    assert relu[4].voix_citees == []
    assert relu[4].repliques == [{"voix": "Santa", "lignes": 2}]

    editeur.liste.setCurrentRow(2)
    qapp.processEvents()
    bridge = editeur.sections()[2]
    assert bridge.voix_citees == []
    assert "Scream" in bridge.voix
    assert "Encore indiqué : Scream" in [
        label.text() for label in editeur.findChildren(QLabel)
    ]
    assert [carte["cle"] for carte in compositeur.editeur_voix.cartes()] == ["Homme"]
    assert compositeur.editeur_voix.ensemble() == []
    compositeur.close()
    qapp.processEvents()


def test_alterner_ecrit_le_dictionnaire_et_revient(qapp, tmp_path):
    from suno_prompt.storage.reglages import projet_depuis_donnees, projet_vers_donnees
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse")])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    compositeur.structure.cocher_voix("Femme")
    qapp.processEvents()
    compositeur.structure.choisir_repliques("alterner")
    compositeur.structure.spin_alterner.setValue(2)
    qapp.processEvents()
    projet = compositeur.lire_projet()
    assert projet.structure[0].repliques == {"mode": "alterner", "lignes": 2}
    encore, _brief = projet_depuis_donnees(projet_vers_donnees(projet))
    assert encore.structure[0].repliques == {"mode": "alterner", "lignes": 2}
    compositeur.close()
    qapp.processEvents()


def test_la_liste_manuelle_ecrit_les_cles_dans_l_ordre(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse")])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    compositeur.structure.cocher_voix("Femme")
    qapp.processEvents()
    compositeur.structure.choisir_repliques("liste")
    compositeur.structure.ajouter_ligne_replique("Santa", 2)
    compositeur.structure.ajouter_ligne_replique("Femme", 4)
    qapp.processEvents()
    compositeur.structure.monter_ligne_replique(1)
    qapp.processEvents()
    projet = compositeur.lire_projet()
    assert projet.structure[0].repliques == [
        {"voix": "Femme", "lignes": 4},
        {"voix": "Santa", "lignes": 2},
    ]
    assert "Santa" in projet.structure[0].voix_citees
    assert "Femme" in projet.structure[0].voix_citees
    compositeur.close()
    qapp.processEvents()


def test_une_liste_precise_n_est_pas_convertie(qapp, tmp_path):
    from suno_prompt.core.modeles import Projet, VoixNommee
    from suno_prompt.ui.compositeur import Compositeur

    repliques = [{"voix": "Santa", "lignes": 2}, {"voix": "1", "lignes": 2}]
    compositeur = Compositeur(tmp_path)
    compositeur.afficher_projet(
        Projet(
            theme="une note",
            styles=["Pop"],
            voix=[VoixNommee(cle="Santa", nom="Santa", qui="Homme")],
            structure=[
                Section(
                    nom="Verse",
                    voix=["Homme"],
                    voix_citees=["Santa"],
                    repliques=repliques,
                )
            ],
        )
    )
    qapp.processEvents()
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    qapp.processEvents()
    relu = compositeur.lire_projet()
    assert relu.structure[0].repliques == repliques
    compositeur.structure.cocher_voix("Femme")
    qapp.processEvents()
    encore = compositeur.lire_projet()
    assert encore.structure[0].repliques == repliques
    compositeur.close()
    qapp.processEvents()


def test_ensemble_a_une_voix_s_affiche_et_peut_passer_a_une_voix(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    (tmp_path / "structures.json").write_text(
        json.dumps(
            {"Ancienne": {"structure": [{"nom": "Chorus", "voix": ["Duo"]}]}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(qui="Homme")
    qapp.processEvents()
    compositeur.structure.combo_perso.setCurrentText("Ancienne")
    compositeur.structure._charger_perso()
    qapp.processEvents()
    assert compositeur.structure.mode_ensemble.isChecked()
    assert compositeur.structure.note_seul.isHidden() is False
    projet = compositeur.lire_projet()
    assert projet.structure[0].voix_citees == ["Homme"]
    assert projet.structure[0].repliques == "ensemble"
    assert projet.ensemble == []
    assert [carte["cle"] for carte in compositeur.editeur_voix.cartes()] == ["Homme"]
    compositeur.structure.choisir_repliques("une voix")
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == "une voix"
    compositeur.close()
    qapp.processEvents()


def test_une_voix_reste_tant_que_les_cases_ne_changent_pas(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse")])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == "une voix"
    compositeur.structure.cocher_voix("Femme")
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == "ensemble"
    compositeur.structure.choisir_repliques("une voix")
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == "une voix"
    assert compositeur.lire_projet().structure[0].repliques == "une voix"
    compositeur.close()
    qapp.processEvents()


def test_decocher_une_voix_garde_sa_ligne_pour_la_recocher(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse")])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    compositeur.structure.cocher_voix("Femme")
    qapp.processEvents()
    compositeur.structure.choisir_repliques("liste")
    compositeur.structure.ajouter_ligne_replique("Santa", 2)
    compositeur.structure.ajouter_ligne_replique("Femme", 4)
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa", False)
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == [{"voix": "Femme", "lignes": 4}]
    compositeur.structure.cocher_voix("Santa", True)
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == [
        {"voix": "Santa", "lignes": 2},
        {"voix": "Femme", "lignes": 4},
    ]
    compositeur.structure._retirer_ligne(compositeur.structure._widgets_lignes[0])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa", False)
    compositeur.structure.cocher_voix("Santa", True)
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == [{"voix": "Femme", "lignes": 4}]
    compositeur.close()
    qapp.processEvents()


def test_retirer_une_ligne_l_oublie_et_la_cle_inconnue_reste(qapp, tmp_path):
    from suno_prompt.core.modeles import Projet, VoixNommee
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.afficher_projet(
        Projet(
            theme="une note",
            styles=["Pop"],
            voix=[
                VoixNommee(cle="Santa", nom="Santa", qui="Homme"),
                VoixNommee(cle="Femme", qui="Femme"),
            ],
            structure=[
                Section(
                    nom="Verse",
                    voix_citees=["Santa"],
                    repliques=[
                        {"voix": "Santa", "lignes": 2},
                        {"voix": "1", "lignes": 3},
                    ],
                )
            ],
        )
    )
    qapp.processEvents()
    assert compositeur.structure.mode_liste.isChecked()
    assert compositeur.structure.lignes_replique() == [
        {"voix": "Santa", "lignes": 2},
        {"voix": "1", "lignes": 3},
    ]
    compositeur.structure.choisir_repliques("une voix")
    qapp.processEvents()
    compositeur.structure.choisir_repliques("liste")
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == [
        {"voix": "Santa", "lignes": 2},
        {"voix": "1", "lignes": 3},
    ]
    ligne = compositeur.structure._widgets_lignes[1]
    ligne.combo.setCurrentIndex(ligne.combo.findData("Santa"))
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == [
        {"voix": "Santa", "lignes": 2},
        {"voix": "Santa", "lignes": 3},
    ]
    compositeur.close()
    qapp.processEvents()


def test_decocher_la_derniere_voix_laisse_la_liste_vide(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse")])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    qapp.processEvents()
    compositeur.structure.choisir_repliques("liste")
    compositeur.structure.ajouter_ligne_replique("Santa", 2)
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa", False)
    qapp.processEvents()
    assert compositeur.structure.mode_liste.isChecked()
    assert compositeur.structure.mode_une.isChecked() is False
    assert compositeur.lire_projet().structure[0].repliques == []
    compositeur.close()
    qapp.processEvents()


def test_un_dictionnaire_inattendu_n_est_pas_reecrit_a_l_ouverture(qapp, tmp_path):
    from suno_prompt.core.modeles import Projet, VoixNommee
    from suno_prompt.ui.compositeur import Compositeur

    inconnu = {"mode": "autre", "lignes": 3}
    compositeur = Compositeur(tmp_path)
    compositeur.afficher_projet(
        Projet(
            theme="une note",
            styles=["Pop"],
            voix=[VoixNommee(cle="Santa", nom="Santa", qui="Homme")],
            structure=[Section(nom="Verse", voix_citees=["Santa"], repliques=inconnu)],
        )
    )
    qapp.processEvents()
    assert compositeur.structure.mode_une.isChecked() is False
    assert compositeur.structure.mode_ensemble.isChecked() is False
    assert compositeur.structure.mode_alterner.isChecked() is False
    assert compositeur.structure.mode_liste.isChecked() is False
    assert "Encore indiqué" in compositeur.structure.note_inattendue.text()
    assert compositeur.structure.note_inattendue.isHidden() is False
    assert compositeur.lire_projet().structure[0].repliques == inconnu
    compositeur.close()
    qapp.processEvents()


def test_l_instrumental_masque_les_repliques_sans_les_effacer(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse", voix_citees=["Santa"], repliques="ensemble")])
    qapp.processEvents()
    compositeur.voix_sans_paroles.setChecked(True)
    qapp.processEvents()
    assert compositeur.structure._bloc_repliques.isHidden() is False
    assert compositeur.lire_projet().structure[0].repliques == "ensemble"
    compositeur.instrumental.setChecked(True)
    qapp.processEvents()
    assert compositeur.structure._bloc_voix.isHidden()
    assert compositeur.structure._bloc_repliques.isHidden()
    assert compositeur.structure.note_instrumental_structure.isHidden() is False
    assert "instrumental" in compositeur.structure.note_instrumental_structure.text()
    assert compositeur.lire_projet().structure[0].repliques == "ensemble"
    compositeur.instrumental.setChecked(False)
    qapp.processEvents()
    assert compositeur.structure._bloc_repliques.isHidden() is False
    assert compositeur.structure.mode_ensemble.isChecked()
    assert compositeur.lire_projet().structure[0].repliques == "ensemble"
    compositeur.close()
    qapp.processEvents()


def test_le_bilan_accorde_l_alternance(qapp, tmp_path):
    from suno_prompt.core.modeles import Projet, VoixNommee
    from suno_prompt.ui.bilan import blocs_bilan

    projet = Projet(
        theme="une note",
        styles=["Pop"],
        voix=[
            VoixNommee(cle="Santa", nom="Santa", qui="Homme"),
            VoixNommee(cle="Femme", qui="Femme"),
        ],
        structure=[
            Section(
                nom="Verse",
                voix_citees=["Santa", "Femme"],
                repliques={"mode": "alterner", "lignes": 1},
            ),
            Section(
                nom="Chorus",
                voix_citees=["Santa", "Femme"],
                repliques={"mode": "alterner", "lignes": 2},
            ),
            Section(nom="Bridge", voix_citees=["Santa"], repliques="ensemble"),
            Section(
                nom="Outro",
                voix_citees=["Santa"],
                repliques=[{"voix": "Santa", "lignes": 2}, {"voix": "Femme", "lignes": 4}],
            ),
        ],
    )
    texte = "\n".join(
        ligne.texte for bloc in blocs_bilan(projet, cle_presente=True) for ligne in bloc.lignes
    )
    assert "alternance toutes les 1 ligne" in texte
    assert "alternance toutes les 2 lignes" in texte
    assert "chanté par : Santa, ensemble" in texte
    assert "répliques : Santa (2), Femme (4)" in texte
