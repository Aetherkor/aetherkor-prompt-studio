"""Retouches ciblées et historique. Aucun appel réseau."""

import json

import pytest

from suno_prompt.core.assistant import decrire_structure_retouche, lire_reponse_assistant
from suno_prompt.core.modeles import Section
from suno_prompt.core.prompts import (
    PRINCIPE_VOIX_SANS_PAROLES,
    messages_retouche_interpretation,
    messages_style,
    messages_titre,
)
from suno_prompt.core.texte import decouper_sections, mettre_en_forme_paroles
from suno_prompt.core.modeles import VoixNommee
from suno_prompt.core.versions import (
    HistoriqueVersions,
    VersionMorceau,
    appliquer_instantane,
    historique_depuis,
    instantane_projet,
)
from suno_prompt.providers.erreurs import ErreurIA
from suno_prompt.providers.generation import (
    appels_estimes_retouche,
    regenerer_style,
    retoucher_interpretation,
    retoucher_paroles,
    retoucher_titre,
)
from tests.fakes import FauxTransport, client_pour, projet_valide
from tests.test_fenetre import TransportMemoire, _attendre, _fenetre, _repondre_message

CHANSON = (
    "[Verse]\n"
    "le jour se lève\n"
    "[Chorus]\n"
    "refrain doux\n"
    "[Verse]\n"
    "la nuit tombe\n"
    "[Chorus]\n"
    "refrain doux\n"
    "[Final Chorus]\n"
    "dernier refrain"
)
APRES_GUERRE = (
    "[Verse]\n"
    "le jour se lève\n"
    "[Chorus]\n"
    "refrain guerrier\n"
    "[Verse]\n"
    "la nuit tombe\n"
    "[Chorus]\n"
    "refrain guerrier\n"
    "[Final Chorus]\n"
    "dernier refrain"
)
APRES_ENCORE = (
    "[Verse]\n"
    "le jour se lève\n"
    "[Chorus]\n"
    "refrain encore\n"
    "[Verse]\n"
    "la nuit tombe\n"
    "[Chorus]\n"
    "refrain encore\n"
    "[Final Chorus]\n"
    "dernier refrain"
)
STYLE = "hardstyle, night"


def _client(transport):
    return client_pour("DeepSeek", transport)


def _version(origine, paroles, libelle=""):
    return VersionMorceau(
        date="2026-01-01 00:00:00",
        origine=origine,
        libelle=libelle or origine,
        paroles=paroles,
        prompt_style=STYLE,
        traduction="",
        titre_chanson="",
        projet={"theme": "une nuit d'été"},
    )


def _systeme(requete) -> str:
    return requete.messages[0]["content"]


def _utilisateur(requete) -> str:
    return requete.messages[1]["content"]


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def test_decouper_garde_deux_refrains_et_ignore_le_preambule():
    texte = "notes avant\n[Intro] [warm pads, soft]\n[Chorus]\na\n[Chorus]\nb"
    blocs = decouper_sections(texte)
    assert [bloc.nom for bloc in blocs] == ["Intro", "Chorus", "Chorus"]
    assert blocs[0].texte == "[Intro] [warm pads, soft]"
    assert blocs[1].texte == "[Chorus]\na"
    assert "notes avant" not in blocs[0].texte


def test_refrain_plus_guerrier_ne_change_que_les_refrains():
    transport = FauxTransport().preparer(
        "[Bridge]\npont ignoré\n[Chorus]\nrefrain guerrier"
    )
    projet = projet_valide()
    resultat = retoucher_paroles(
        projet,
        _client(transport),
        CHANSON,
        ["Chorus"],
        "refrain plus guerrier",
        STYLE,
    )
    assert resultat.paroles == APRES_GUERRE
    assert resultat.prompt_style == STYLE
    assert "dernier refrain" in resultat.paroles
    assert "le jour se lève" in resultat.paroles
    assert "pont ignoré" not in resultat.paroles
    assert any("Section ignorée" in note for note in resultat.avertissements)
    assert len(transport.requetes) == 1
    assert "Réécris seulement : [Chorus]." in _utilisateur(transport.requetes[0])
    assert "refrain plus guerrier" in _utilisateur(transport.requetes[0])
    assert resultat.cout_usd is not None and resultat.cout_usd > 0


def test_sans_section_visee_les_paroles_restent():
    transport = FauxTransport().preparer("[Verse]\nautre texte")
    projet = projet_valide(structure=[Section(nom="Verse"), Section(nom="Chorus")])
    with pytest.raises(ErreurIA, match="n'ont pas changé"):
        retoucher_paroles(
            projet, _client(transport), CHANSON, ["Chorus"], "refrain plus guerrier", STYLE
        )
    assert [section.nom for section in projet.structure] == ["Verse", "Chorus"]
    assert len(transport.requetes) == 1


def test_une_autre_langue_demande_la_traduction():
    transport = (
        FauxTransport()
        .preparer("[Chorus]\nwar chorus")
        .preparer("[Chorus]\nrefrain de guerre")
    )
    projet = projet_valide(langue="Anglais")
    resultat = retoucher_paroles(
        projet, _client(transport), CHANSON, ["Chorus"], "a fiercer chorus", STYLE
    )
    assert len(transport.requetes) == 2
    assert "Traduis" in _systeme(transport.requetes[1])
    assert "war chorus" in resultat.paroles
    assert resultat.traduction == "[Chorus]\nrefrain de guerre"
    assert resultat.prompt_style == STYLE
    assert "dernier refrain" in resultat.paroles


def test_ajoute_un_pont_calme_sans_reescrire_le_reste():
    paroles = "[Verse]\nbonjour\n[Chorus]\nrefrain"
    transport = FauxTransport().preparer(
        "[Verse]\nchangé\n[Bridge]\ncalme et lent"
    )
    projet = projet_valide()
    structure = [Section(nom="Verse"), Section(nom="Bridge"), Section(nom="Chorus")]
    resultat = retoucher_paroles(
        projet,
        _client(transport),
        paroles,
        [],
        "ajoute un pont calme",
        STYLE,
        structure=structure,
    )
    assert resultat.paroles == "[Verse]\nbonjour\n[Bridge]\ncalme et lent\n[Chorus]\nrefrain"
    assert "changé" not in resultat.paroles
    assert any("Section ignorée" in note for note in resultat.avertissements)
    assert [section.nom for section in projet.structure] == ["Verse", "Bridge", "Chorus"]
    assert "Réécris seulement : [Bridge]." in _utilisateur(transport.requetes[0])
    assert len(transport.requetes) == 1


def test_retirer_une_section_ne_fait_aucun_appel():
    paroles = "[Verse]\nbonjour\n[Outro]\nfin"
    transport = FauxTransport()
    projet = projet_valide()
    resultat = retoucher_paroles(
        projet,
        _client(transport),
        paroles,
        [],
        "retire l'outro",
        STYLE,
        structure=[Section(nom="Verse")],
    )
    assert transport.requetes == []
    assert resultat.paroles == "[Verse]\nbonjour"
    assert [section.nom for section in projet.structure] == ["Verse"]


def test_voix_d_homme_au_couplet_2_garde_les_mots():
    paroles = "[Verse 1]\nligne une\n[Verse 2]\nligne deux du couplet\n[Chorus]\nrefrain"
    transport = FauxTransport().preparer(
        "[Verse 2] [Male Vocal]\nligne  deux du couplet"
    )
    projet = projet_valide(
        structure=[
            Section(nom="Verse 1"),
            Section(nom="Verse 2"),
            Section(nom="Chorus"),
        ]
    )
    resultat = retoucher_interpretation(
        projet,
        _client(transport),
        paroles,
        ["Verse 2"],
        "voix d'homme au couplet 2",
        STYLE,
    )
    assert resultat.paroles == (
        "[Verse 1]\n"
        "ligne une\n"
        "[Verse 2] [Male Vocal]\n"
        "ligne deux du couplet\n"
        "[Chorus]\n"
        "refrain"
    )
    assert projet.structure[1].voix == ["Homme"]
    assert projet.structure[0].voix == []
    assert projet.voix_types == []
    assert resultat.prompt_style == STYLE
    assert len(transport.requetes) == 1


def test_interpretation_qui_change_un_mot_est_refusee():
    paroles = "[Verse 2]\nligne deux du couplet"
    transport = FauxTransport().preparer("[Verse 2] [Male Vocal]\nligne deux du combat")
    projet = projet_valide(structure=[Section(nom="Verse 2", voix=["Femme"])])
    with pytest.raises(ErreurIA, match="refusée"):
        retoucher_interpretation(
            projet, _client(transport), paroles, ["Verse 2"], "voix d'homme", STYLE
        )
    assert projet.structure[0].voix == ["Femme"]
    assert paroles == "[Verse 2]\nligne deux du couplet"


def test_solo_plus_depouille_en_instrumental_sans_chant():
    paroles = "[Intro] [soft pads]\n[Solo] [guitar lead]\n[Outro] [fade]"
    transport = FauxTransport().preparer("[Solo] [sparse guitar]\nla la la")
    projet = projet_valide(instrumental=True)
    resultat = retoucher_paroles(
        projet,
        _client(transport),
        paroles,
        ["Solo"],
        "le solo plus dépouillé",
        "instrumental, no vocals",
    )
    assert resultat.paroles == "[Intro] [soft pads]\n[Solo] [sparse guitar]\n[Outro] [fade]"
    assert "la la la" not in resultat.paroles
    assert resultat.prompt_style == "instrumental, no vocals"
    assert any("balises" in note for note in resultat.avertissements)
    systeme = _systeme(transport.requetes[0])
    assert "sans aucune ligne chantée" in systeme
    assert len(transport.requetes) == 1


def test_retouche_en_voix_sans_paroles_garde_les_sons():
    paroles = "[Chorus] [Female Vocal]\nah ah ah\n[Verse] [Female Vocal]\noh oh"
    transport = FauxTransport().preparer("[Chorus] [Female Vocal]\nooh ooh ooh")
    projet = projet_valide(
        voix_sans_paroles=True,
        structure=[
            Section(nom="Chorus", paroles="vocalises", voix=["Femme"]),
            Section(nom="Verse", paroles="vocalises", voix=["Femme"]),
        ],
    )
    resultat = retoucher_paroles(
        projet,
        _client(transport),
        paroles,
        ["Chorus"],
        "refrain plus aérien",
        STYLE,
    )
    assert resultat.paroles == (
        "[Chorus] [Female Vocal]\nooh ooh ooh\n[Verse] [Female Vocal]\noh oh"
    )
    assert "ooh ooh ooh" in resultat.paroles
    assert not any("balises" in note for note in resultat.avertissements)
    systeme = _systeme(transport.requetes[0])
    assert PRINCIPE_VOIX_SANS_PAROLES in systeme
    assert "instrumental, no vocals" not in systeme
    assert "Boîte à outils Suno" not in systeme
    assert "uniquement en" not in systeme


def test_retouche_d_une_section_en_vocalises():
    paroles = "[Verse]\nles mots restent\n[Chorus] [Female Vocal]\nah ah ah"
    transport = FauxTransport().preparer("[Chorus] [Female Vocal]\nooh ooh ooh")
    projet = projet_valide(
        structure=[
            Section(nom="Verse", paroles="paroles"),
            Section(nom="Chorus", paroles="vocalises", voix=["Femme"]),
        ]
    )
    resultat = retoucher_paroles(
        projet, _client(transport), paroles, ["Chorus"], "refrain sans mots", STYLE
    )
    assert "les mots restent" in resultat.paroles
    assert "ooh ooh ooh" in resultat.paroles
    assert "ah ah ah" not in resultat.paroles
    systeme = _systeme(transport.requetes[0])
    assert PRINCIPE_VOIX_SANS_PAROLES in systeme
    assert "instrumental, no vocals" not in systeme
    assert "Boîte à outils Suno" not in systeme


def test_consigne_de_style_et_de_titre_laisse_les_paroles():
    projet = projet_valide()
    sans_style = messages_style(projet)
    assert messages_style(projet, "")[1]["content"] == sans_style[1]["content"]
    assert messages_style(projet, "   ")[1]["content"] == sans_style[1]["content"]
    assert "Consigne de retouche" not in sans_style[1]["content"]
    avec_style = messages_style(projet, "plus sombre")
    assert "Consigne de retouche : plus sombre" in avec_style[1]["content"]
    sans_titre = messages_titre(projet)
    assert messages_titre(projet, "")[1]["content"] == sans_titre[1]["content"]
    assert "Consigne de retouche : plus court" in messages_titre(projet, "plus court")[1]["content"]

    transport = FauxTransport().preparer("hardstyle, darker night")
    style = regenerer_style(projet, _client(transport), consigne="plus sombre")
    assert style.paroles == ""
    assert style.prompt_style == "hardstyle, darker night"
    assert "Consigne de retouche : plus sombre" in _utilisateur(transport.requetes[0])

    titres = FauxTransport().preparer("Nuit d'été")
    titre = retoucher_titre(projet, _client(titres), "plus court")
    assert titre.paroles == ""
    assert titre.prompt_style == ""
    assert titre.titre_chanson == "Nuit d'été"


def test_estimation_ne_appelle_pas_le_modele():
    transport = FauxTransport()
    projet = projet_valide()
    appels = appels_estimes_retouche(
        projet,
        {"cible": "paroles", "sections": ["Chorus"], "consigne": "refrain plus guerrier"},
        CHANSON,
        STYLE,
    )
    assert appels
    assert transport.requetes == []


def test_la_reponse_assistant_porte_la_retouche():
    brut = json.dumps(
        {
            "message": "Je peux rendre le refrain plus guerrier.",
            "questions": [],
            "proposition": None,
            "retouche": {
                "cible": "paroles",
                "sections": ["Chorus"],
                "consigne": "refrain plus guerrier",
                "structure": None,
            },
        },
        ensure_ascii=False,
    )
    reponse = lire_reponse_assistant(brut)
    assert reponse.retouche["sections"] == ["Chorus"]
    assert reponse.retouche["consigne"] == "refrain plus guerrier"
    assert reponse.message.startswith("Je peux")
    mauvais = json.dumps(
        {
            "message": "D'accord.",
            "questions": [],
            "proposition": None,
            "retouche": {"cible": "tempo", "sections": [], "consigne": "", "structure": None},
        }
    )
    assert lire_reponse_assistant(mauvais).retouche is None
    assert lire_reponse_assistant(mauvais).message == "D'accord."


def test_annuler_puis_retablir_retrouve_la_premiere_version():
    historique = HistoriqueVersions()
    historique.enregistrer(_version("generation", CHANSON, "Génération"))
    historique.enregistrer(_version("retouche", APRES_GUERRE, "Retouche : Chorus"))
    historique.enregistrer(_version("retouche", APRES_ENCORE, "Retouche : Chorus"))
    assert historique.annuler().paroles == APRES_GUERRE
    assert historique.annuler().paroles == CHANSON
    assert historique.annuler() is None
    assert historique.retablir().paroles == APRES_GUERRE
    assert historique.retablir().paroles == APRES_ENCORE

    vide = historique_depuis(None)
    assert vide.versions == []
    assert vide.peut_annuler() is False
    assert vide.annuler() is None


def test_la_premiere_generation_reste_apres_quinze_versions():
    historique = HistoriqueVersions()
    historique.enregistrer(_version("generation", "v0", "Génération"))
    for indice in range(1, 16):
        historique.enregistrer(_version("retouche", f"v{indice}", f"Retouche {indice}"))
    assert len(historique.versions) == 15
    assert historique.versions[0].origine == "generation"
    assert historique.versions[0].paroles == "v0"
    assert historique.versions[1].paroles == "v2"
    assert historique.courante().paroles == "v15"


def test_instantane_garde_les_voix_declarees():
    from tests.fakes import projet_valide

    repliques = [{"voix": "Santa", "lignes": 2}]
    projet = projet_valide(
        voix=[VoixNommee(cle="Santa", nom="Santa", qui="Homme", balise="Santa")],
        ensemble=["Duo"],
        voix_hors=["Zzz voix"],
        structure=[
            Section(
                nom="Verse",
                voix=["Homme"],
                voix_citees=["Santa"],
                repliques=repliques,
            )
        ],
    )
    instantane = instantane_projet(projet)
    autre = projet_valide()
    appliquer_instantane(autre, instantane)
    assert autre.voix[0].cle == "Santa"
    assert autre.voix[0].nom == "Santa"
    assert autre.ensemble == ["Duo"]
    assert autre.voix_hors == ["Zzz voix"]
    assert autre.structure[0].voix_citees == ["Santa"]
    assert autre.structure[0].repliques == repliques


def test_instantane_sans_secret():
    projet = projet_valide()
    projet.api_key = "sk-faux-secret"
    projet.authorization = "Authorization: Bearer sk-faux-secret"
    instantane = instantane_projet(projet)
    texte = json.dumps(instantane)
    assert "api_key" not in instantane
    assert "api_key" not in texte
    assert "Authorization" not in texte
    assert "sk-faux-secret" not in texte


def test_la_carte_ne_lance_rien_toute_seule(qapp):
    from PySide6.QtWidgets import QFrame, QLabel, QPushButton

    from suno_prompt.ui.assistant import PanneauAssistant

    panneau = PanneauAssistant()
    panneau.show()
    qapp.processEvents()
    recu = []
    panneau.lancer_retouche.connect(lambda retouche: recu.append(retouche))
    retouche = {
        "cible": "paroles",
        "sections": ["Chorus"],
        "consigne": "refrain plus guerrier",
        "structure": None,
    }
    panneau.montrer_retouche(
        retouche,
        "Retouche proposée : paroles → Chorus. Coût estimé ≈ $0.0010",
    )
    qapp.processEvents()
    assert recu == []
    assert panneau.findChild(QFrame, "carte_proposition") is None
    carte = panneau.findChild(QFrame, "carte_retouche")
    assert carte is not None
    assert "Retouche proposée" in carte.findChild(QLabel, "titre_retouche").text()
    lancer = next(bouton for bouton in carte.findChildren(QPushButton) if bouton.text() == "Lancer")
    lancer.click()
    qapp.processEvents()
    assert recu == [retouche]
    panneau.close()
    qapp.processEvents()


def test_annuler_dans_la_fenetre_revient_a_la_premiere_version(qapp, tmp_path):
    from PySide6.QtWidgets import QFrame, QLabel, QPushButton

    transport = TransportMemoire().preparer(STYLE).preparer(CHANSON)
    transport.preparer("[Chorus]\nrefrain guerrier").preparer("[Chorus]\nrefrain encore")
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    fenetre.generer()
    assert _attendre(qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text())
    resultats = fenetre.compositeur.resultats
    premiere = resultats.paroles.toPlainText()
    assert premiere == mettre_en_forme_paroles(CHANSON)
    assert premiere == fenetre._historique.versions[0].paroles
    cout_depart = fenetre._resultat.cout_usd
    assert not resultats.bouton_annuler_version.isEnabled()
    assert resultats.bouton_annuler_version is not fenetre.compositeur.bouton_annuler
    assert resultats.bouton_annuler_version.objectName() == "bouton_annuler_version"
    assert resultats.bouton_retablir_version.objectName() == "bouton_retablir_version"
    assert resultats.bouton_versions.objectName() == "bouton_versions"
    assert fenetre.compositeur.bouton_annuler.text() == "Arrêter la génération"
    assert not fenetre.compositeur.bouton_annuler.isEnabled()

    avant = len(transport.requetes)
    fenetre._proposer_retouche(
        {
            "cible": "paroles",
            "sections": ["Chorus"],
            "consigne": "refrain plus guerrier",
            "structure": None,
        }
    )
    qapp.processEvents()
    assert len(transport.requetes) == avant
    carte = fenetre.compositeur.assistant.findChild(QFrame, "carte_retouche")
    titre = carte.findChild(QLabel, "titre_retouche").text()
    assert titre.startswith("Retouche proposée : paroles → Chorus")
    assert "≈" in titre
    assert "$" in titre
    next(bouton for bouton in carte.findChildren(QPushButton) if bouton.text() == "Ignorer").click()
    qapp.processEvents()
    assert len(transport.requetes) == avant
    assert "Retouche ignorée" in fenetre.compositeur.banniere.text()
    assert fenetre.compositeur.assistant.total.text() == "Discussion : —"

    retouche = {
        "cible": "paroles",
        "sections": ["Chorus"],
        "consigne": "refrain plus guerrier",
        "structure": None,
    }
    fenetre.lancer_retouche(retouche)
    assert _attendre(
        qapp, lambda: resultats.paroles.toPlainText() == mettre_en_forme_paroles(APRES_GUERRE)
    )
    assert resultats.bouton_annuler_version.isEnabled()
    assert not fenetre.compositeur.bouton_annuler.isEnabled()
    fenetre.lancer_retouche(dict(retouche, consigne="refrain encore"))
    assert _attendre(
        qapp, lambda: resultats.paroles.toPlainText() == mettre_en_forme_paroles(APRES_ENCORE)
    )
    derniere = resultats.paroles.toPlainText()
    assert fenetre._resultat.cout_usd > cout_depart
    assert fenetre.compositeur.assistant.total.text() == "Discussion : —"
    dossier = tmp_path / "saved_prompts"
    assert len(list(dossier.glob("*.json"))) == 1

    resultats.bouton_annuler_version.click()
    qapp.processEvents()
    resultats.bouton_annuler_version.click()
    qapp.processEvents()
    assert resultats.paroles.toPlainText() == premiere
    assert not resultats.bouton_annuler_version.isEnabled()
    resultats.bouton_retablir_version.click()
    qapp.processEvents()
    resultats.bouton_retablir_version.click()
    qapp.processEvents()
    assert resultats.paroles.toPlainText() == derniere

    fichier = next(dossier.glob("*.json"))
    texte = fichier.read_text(encoding="utf-8")
    assert "api_key" not in texte
    assert "secret-test" not in texte
    assert "Authorization" not in texte
    assert len(list(dossier.glob("*.json"))) == 1

    vus = []
    fenetre.compositeur.plafond.setText("0")
    _repondre_message("Annuler", vus)
    nombre = len(transport.requetes)
    fenetre.lancer_retouche(retouche)
    qapp.processEvents()
    assert vus == ["Annuler"]
    assert len(transport.requetes) == nombre
    assert resultats.paroles.toPlainText() == derniere
    fenetre.close()
    qapp.processEvents()


def test_interpretation_conserve_la_traduction():
    paroles = "[Verse 2] [Female Vocal]\nhello night\n[Chorus]\nold chorus"
    traduction = "[Verse 2] [Female Vocal]\nbonjour la nuit\n[Chorus]\nancien refrain"
    transport = FauxTransport().preparer("[Verse 2] [Male Vocal]\nhello night")
    projet = projet_valide(
        langue="Anglais",
        structure=[Section(nom="Verse 2", voix=["Femme"]), Section(nom="Chorus")],
    )
    resultat = retoucher_interpretation(
        projet,
        _client(transport),
        paroles,
        ["Verse 2"],
        "voix d'homme au couplet 2",
        STYLE,
        traduction=traduction,
    )
    assert resultat.paroles == (
        "[Verse 2] [Male Vocal]\nhello night\n[Chorus]\nold chorus"
    )
    assert resultat.traduction == (
        "[Verse 2] [Male Vocal]\nbonjour la nuit\n[Chorus]\nancien refrain"
    )
    assert "bonjour la nuit" in resultat.traduction
    assert "ancien refrain" in resultat.traduction
    assert resultat.prompt_style == STYLE
    assert len(transport.requetes) == 1


def test_un_refrain_d_interpretation_vaut_pour_chaque_chorus():
    paroles = (
        "[Verse]\n"
        "ligne une\n"
        "[Chorus]\n"
        "refrain doux\n"
        "[Verse]\n"
        "ligne deux\n"
        "[Chorus]\n"
        "refrain  doux\n"
        "[Final Chorus]\n"
        "dernier refrain"
    )
    transport = FauxTransport().preparer("[Chorus] [Male Vocal]\nrefrain doux")
    projet = projet_valide(
        structure=[
            Section(nom="Verse"),
            Section(nom="Chorus"),
            Section(nom="Verse"),
            Section(nom="Chorus"),
            Section(nom="Final Chorus", voix=["Femme"]),
        ]
    )
    resultat = retoucher_interpretation(
        projet,
        _client(transport),
        paroles,
        ["Chorus"],
        "voix d'homme sur les refrains",
        STYLE,
    )
    assert resultat.paroles == (
        "[Verse]\n"
        "ligne une\n"
        "[Chorus] [Male Vocal]\n"
        "refrain doux\n"
        "[Verse]\n"
        "ligne deux\n"
        "[Chorus] [Male Vocal]\n"
        "refrain  doux\n"
        "[Final Chorus]\n"
        "dernier refrain"
    )
    assert projet.structure[1].voix == ["Homme"]
    assert projet.structure[3].voix == ["Homme"]
    assert projet.structure[4].voix == ["Femme"]
    assert len(transport.requetes) == 1

    different = "[Chorus]\nrefrain doux\n[Chorus]\nrefrain autre"
    refus = FauxTransport().preparer("[Chorus] [Male Vocal]\nrefrain doux")
    projet_refus = projet_valide(
        structure=[Section(nom="Chorus", voix=["Femme"]), Section(nom="Chorus", voix=["Femme"])]
    )
    with pytest.raises(ErreurIA, match="refusée"):
        retoucher_interpretation(
            projet_refus,
            _client(refus),
            different,
            ["Chorus"],
            "voix d'homme",
            STYLE,
        )
    assert projet_refus.structure[0].voix == ["Femme"]
    assert projet_refus.structure[1].voix == ["Femme"]


def test_interpretation_met_a_jour_la_section():
    paroles = "[Verse 2]\nligne deux du couplet"
    transport = FauxTransport().preparer(
        "[Verse 2] [Male Vocal, Whisper, Soft, rain-soaked, close-mic]\n"
        "ligne deux du couplet"
    )
    section = Section(
        nom="Verse 2",
        voix=["Femme"],
        vocal="chanté",
        intensite="explosive",
        ambiance="soleil",
        interpretation="bright",
    )
    projet = projet_valide(structure=[section])
    resultat = retoucher_interpretation(
        projet,
        _client(transport),
        paroles,
        ["Verse 2"],
        "voix d'homme, chuchotée, douce",
        STYLE,
    )
    assert resultat.paroles == (
        "[Verse 2] [Male Vocal, Whisper, Soft, rain-soaked, close-mic]\n"
        "ligne deux du couplet"
    )
    assert section.voix == ["Homme"]
    assert section.vocal == "chuchoté"
    assert section.intensite == "douce"
    assert section.ambiance == "rain-soaked"
    assert section.interpretation == "close-mic"


def test_une_retouche_d_instruments_garde_les_voix_du_morceau():
    paroles = "[Verse]\npluie fine\n\n[Chorus]\npluie fine"
    transport = FauxTransport().preparer(
        "[Verse] [heavy bass drop]\npluie fine\n\n[Chorus] [soft pads]\npluie fine"
    ).preparer("soft night")
    projet = projet_valide(
        voix_types=["Femme", "Homme"],
        structure=[
            Section(nom="Verse", voix=["Femme"]),
            Section(nom="Chorus", voix=["Femme"]),
        ],
    )
    resultat = retoucher_interpretation(
        projet,
        _client(transport),
        paroles,
        [],
        "seulement des instruments",
        STYLE,
    )
    assert projet.voix_types == ["Femme", "Homme"]
    assert [section.voix for section in projet.structure] == [["Femme"], ["Femme"]]
    assert "heavy bass drop" in resultat.paroles
    assert "soft pads" in resultat.paroles
    assert "pluie fine" in resultat.paroles
    assert len(transport.requetes) == 2


def test_consigne_d_interpretation_est_un_principe():
    systeme = messages_retouche_interpretation(
        CHANSON, ["Chorus"], "voix d'homme sur les refrains"
    )[0]["content"]
    assert (
        "Les lignes chantées sont recopiées à l'identique, mot pour mot. "
        "Le tag de section et la balise de voix peuvent évoluer."
    ) in systeme


def test_la_structure_proposee_est_lisible_avant_l_appel(qapp, tmp_path):
    from PySide6.QtWidgets import QFrame, QLabel

    assert decrire_structure_retouche(
        [Section(nom="Verse"), Section(nom="Chorus"), Section(nom="Outro")],
        [{"nom": "Verse"}, {"nom": "Bridge"}, {"nom": "Chorus"}],
    ) == (
        "Ordre proposé : Verse, Bridge (nouvelle), Chorus\n"
        "Retirée : Outro"
    )
    transport = TransportMemoire()
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.afficher_projet(
        projet_valide(
            structure=[
                Section(nom="Verse"),
                Section(nom="Chorus"),
                Section(nom="Outro"),
            ]
        )
    )
    fenetre._proposer_retouche(
        {
            "cible": "paroles",
            "sections": [],
            "consigne": "ajoute un pont calme",
            "structure": [
                {"nom": "Verse"},
                {"nom": "Bridge"},
                {"nom": "Chorus"},
            ],
        }
    )
    qapp.processEvents()
    carte = fenetre.compositeur.assistant.findChild(QFrame, "carte_retouche")
    detail = carte.findChild(QLabel, "detail_structure").text()
    assert "Bridge (nouvelle)" in detail
    assert "Retirée : Outro" in detail
    assert "Ordre proposé : Verse, Bridge (nouvelle), Chorus" in detail
    assert transport.requetes == []
    fenetre.close()
    qapp.processEvents()


def test_annuler_part_de_l_edition_affichee(qapp, tmp_path):
    transport = TransportMemoire().preparer(STYLE).preparer("[Verse]\nbonjour")
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    fenetre.generer()
    assert _attendre(
        qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text()
    )
    resultats = fenetre.compositeur.resultats
    assert resultats.paroles.toPlainText() == "[Verse]\nbonjour"
    assert not resultats.bouton_annuler_version.isEnabled()
    resultats.paroles.setPlainText("[Verse]\nbonjour modifié")
    qapp.processEvents()
    assert resultats.bouton_annuler_version.isEnabled()
    resultats.bouton_annuler_version.click()
    qapp.processEvents()
    assert resultats.paroles.toPlainText() == "[Verse]\nbonjour"
    assert any(version.libelle == "Édition manuelle" for version in fenetre._historique.versions)
    resultats.bouton_retablir_version.click()
    qapp.processEvents()
    assert resultats.paroles.toPlainText() == "[Verse]\nbonjour modifié"

    resultats.bouton_annuler_version.click()
    qapp.processEvents()
    assert resultats.paroles.toPlainText() == "[Verse]\nbonjour"
    resultats.paroles.setPlainText("[Verse]\nautre piste")
    qapp.processEvents()
    resultats.bouton_retablir_version.click()
    qapp.processEvents()
    assert resultats.paroles.toPlainText() == "[Verse]\nautre piste"
    fenetre._restaurer_version(0)
    qapp.processEvents()
    assert resultats.paroles.toPlainText() == "[Verse]\nbonjour"
    assert any("autre piste" in version.paroles for version in fenetre._historique.versions)
    assert fenetre._historique.courante().origine == "restauration"
    assert len(list((tmp_path / "saved_prompts").glob("*.json"))) == 1
    fenetre.close()
    qapp.processEvents()


def test_ancienne_sauvegarde_sans_versions_se_charge(qapp, tmp_path):
    from suno_prompt.storage.prompts import ecrire_prompt

    transport = TransportMemoire()
    fenetre = _fenetre(qapp, tmp_path, transport)
    ancien = {
        "titre": "Vieux",
        "theme": "une nuit d'été",
        "style_musical": "Hardstyle",
        "paroles": "[Verse]\nbonjour",
        "prompt_style": "hardstyle, night",
        "langue": "Français",
        "date": "2024-01-02 03:04:05",
    }
    nom = "20240102_030405_000099.json"
    ecrire_prompt(tmp_path / "saved_prompts", nom, ancien)
    fenetre._charger_bibliotheque(nom)
    qapp.processEvents()
    assert fenetre.compositeur.resultats.paroles.toPlainText() == "[Verse]\nbonjour"
    assert fenetre.compositeur.resultats.style.toPlainText() == "hardstyle, night"
    assert not fenetre.compositeur.resultats.bouton_annuler_version.isEnabled()
    assert fenetre._historique.versions == []
    assert transport.requetes == []
    fenetre.close()
    qapp.processEvents()


def test_retouche_du_refrain_garde_les_lignes_vides():
    paroles = (
        "[Verse]\n"
        "le jour\n"
        "\n"
        "[Chorus]\n"
        "refrain doux\n"
        "\n"
        "\n"
        "[Bridge]\n"
        "pont calme\n"
        "\n"
        "[Chorus]\n"
        "refrain doux\n"
        "\n"
        "[Outro]\n"
        "fin"
    )
    transport = FauxTransport().preparer("[Chorus]\nrefrain neuf")
    resultat = retoucher_paroles(
        projet_valide(),
        _client(transport),
        paroles,
        ["Chorus"],
        "refrain plus neuf",
        STYLE,
    )
    assert resultat.paroles == paroles.replace("refrain doux", "refrain neuf")
    assert len(transport.requetes) == 1


def test_structure_du_refrain_garde_les_lignes_vides():
    paroles = (
        "[Verse]\n"
        "le jour\n"
        "\n"
        "[Chorus]\n"
        "refrain doux\n"
        "\n"
        "\n"
        "[Outro]\n"
        "fin"
    )
    transport = FauxTransport().preparer("[Chorus]\nrefrain neuf")
    resultat = retoucher_paroles(
        projet_valide(),
        _client(transport),
        paroles,
        ["Chorus"],
        "refrain plus neuf",
        STYLE,
        structure=[
            Section(nom="Verse"),
            Section(nom="Chorus"),
            Section(nom="Outro"),
        ],
    )
    assert resultat.paroles == paroles.replace("refrain doux", "refrain neuf")
    assert len(transport.requetes) == 1


def test_une_indication_de_voix_reste_dans_sa_section():
    from suno_prompt.core.texte import cle_section, compter_lignes_chantees, decouper_sections

    paroles = "[Verse 1: Santa]\nhello\n[Groot]\nI am Groot"
    blocs = decouper_sections(paroles)
    assert len(blocs) == 1
    assert cle_section(blocs[0].nom) == "verse 1"
    assert blocs[0].texte == paroles
    assert compter_lignes_chantees(paroles) == 2

    avant = "[Groot]\nI am Groot\n[Verse 1]\nhello"
    gardes = decouper_sections(avant)
    assert len(gardes) == 1
    assert gardes[0].texte == avant

    transport = FauxTransport().preparer(
        "[Verse 1: Santa] [warm vocal]\nhello\n[Groot]\nI am Groot"
    )
    resultat = retoucher_interpretation(
        projet_valide(structure=[Section(nom="Verse 1")]),
        _client(transport),
        paroles,
        ["Verse 1"],
        "voix plus chaude",
        STYLE,
    )
    assert resultat.paroles == (
        "[Verse 1: Santa] [warm vocal]\nhello\n[Groot]\nI am Groot"
    )


def test_ensemble_voix_et_choeur_restent_dans_la_section():
    from suno_prompt.core.texte import cle_section, decouper_sections

    ensemble = "[Verse: Santa & Groot]\nwe deliver\nthe night"
    blocs = decouper_sections(ensemble)
    assert len(blocs) == 1
    assert cle_section(blocs[0].nom) == "verse"
    assert blocs[0].texte == ensemble

    voix = "[Verse]\nhello\n[Voice 1]\none\n[Voice 2]\ntwo\n[Choir]\nall"
    blocs = decouper_sections(voix)
    assert len(blocs) == 1
    assert cle_section(blocs[0].nom) == "verse"
    assert "[Voice 1]" in blocs[0].texte
    assert "[Voice 2]" in blocs[0].texte
    assert "[Choir]" in blocs[0].texte

    deux = "[Verse]\nun\n[Verse]\ndeux"
    blocs = decouper_sections(deux)
    assert len(blocs) == 2
    assert [cle_section(bloc.nom) for bloc in blocs] == ["verse", "verse"]


def test_un_nom_francais_affiche_ouvre_une_section():
    from suno_prompt.core.texte import cle_section, decouper_sections, recoller_sections

    texte = "[Couplet 1]\nun\n[Refrain]\ndeux\n[Pont]\ntrois"
    blocs = decouper_sections(texte)
    assert [cle_section(bloc.nom) for bloc in blocs] == ["couplet 1", "refrain", "pont"]
    reconstruit, _, ok = recoller_sections(texte, texte, [])
    assert ok
    assert reconstruit == texte

    for nom in ("Pré-refrain", "Entracte", "Prechorus"):
        ouverts = decouper_sections(f"[{nom}]\nligne")
        assert len(ouverts) == 1
        assert ouverts[0].nom == nom

    reste = decouper_sections("[Verse]\nligne\n[Groot]\nreste")
    assert len(reste) == 1
    assert cle_section(reste[0].nom) == "verse"
