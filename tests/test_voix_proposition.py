"""Voix nommées dans l'assistant et le préremplissage. Aucun appel d'IA."""

import json

import pytest

from suno_prompt.core.assistant import (
    RapportApplication,
    appliquer_changements,
    comparer,
    decrire_structure_retouche,
    lire_reponse_assistant,
)
from suno_prompt.core.modeles import Projet, ResultatGeneration, Section, VoixNommee
from suno_prompt.core.parametres_ia import appliquer_parametres_ia, assainir_parametres
from suno_prompt.core.prompts import messages_assistant
from suno_prompt.core.voix_proposition import sections_fusionnees
from suno_prompt.providers.generation import retoucher_paroles
from suno_prompt.storage.conversations import ajouter_message, charger_conversation, nouvelle_conversation
from suno_prompt.storage.prompts import charger_prompt, sauvegarder_prompt
from tests.fakes import FauxTransport, client_pour, projet_valide

_CLES_INTERDITES = {
    "cite",
    "cite_indique",
    "repliques_indique",
    "citations_non_reliees",
    "personnages",
}


def _cles(valeur, trouve: set[str]) -> None:
    if isinstance(valeur, dict):
        for cle, item in valeur.items():
            trouve.add(cle)
            _cles(item, trouve)
    elif isinstance(valeur, list):
        for item in valeur:
            _cles(item, trouve)


def _santa():
    return VoixNommee(
        cle="Santa",
        nom="Santa",
        balise="Santa",
        qui="Homme",
        facon=["Voix chuchotée"],
        timbres=["Douce / soft"],
        libre="warm",
        techniques=["growl"],
        effets=["reverb"],
    )


def _groot():
    return VoixNommee(cle="Groot", nom="Groot", qui="Homme", facon=["Rap"])


def _liste():
    return [{"voix": "Santa", "lignes": 2}, {"voix": "Groot", "lignes": 2}]


def _projet_verse():
    return Projet(
        theme="une note",
        styles=["Pop"],
        voix=[_santa(), _groot()],
        structure=[
            Section(nom="Verse", lignes=4, voix_citees=["Santa", "Groot"], repliques=_liste())
        ],
    )


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def test_une_proposition_de_voix_nommees_cree_les_cartes_et_les_quatre_modes():
    proposition = {
        "personnages": [
            {"nom": "Santa", "balise": "Santa", "qui": "Homme", "facon": ["Voix chuchotée"]},
            {"nom": "Groot", "qui": "femme", "facon": ["Rap"]},
        ],
        "structure": [
            {"nom": "Verse", "cite": ["Santa"], "repliques": "une voix"},
            {"nom": "Chorus", "cite": ["Santa", "Groot"], "repliques": "ensemble"},
            {"nom": "Bridge", "cite": ["Santa", "Groot"], "repliques": {"mode": "alterner", "lignes": 3}},
            {
                "nom": "Hook",
                "cite": ["Santa", "Groot"],
                "repliques": [
                    {"voix": "Santa", "lignes": 2},
                    {"voix": "Groot", "lignes": 4},
                ],
            },
        ],
    }
    changements = comparer(Projet(), proposition)
    texte = " ".join(changement.libelle for changement in changements)
    assert "Voix ajoutée : Santa" in texte
    assert "Voix ajoutée : Groot" in texte
    assert "alternance toutes les 3 lignes" in texte
    assert "répliques : Santa (2), Groot (4)" in texte
    projet = appliquer_changements(Projet(), changements)
    assert [voix.cle for voix in projet.voix] == ["Santa", "Groot"]
    assert projet.voix[1].qui == "Femme"
    assert [section.voix_citees for section in projet.structure] == [
        ["Santa"],
        ["Santa", "Groot"],
        ["Santa", "Groot"],
        ["Santa", "Groot"],
    ]
    assert projet.structure[0].repliques == "une voix"
    assert projet.structure[1].repliques == "ensemble"
    assert projet.structure[2].repliques == {"mode": "alterner", "lignes": 3}
    assert projet.structure[3].repliques == [
        {"voix": "Santa", "lignes": 2},
        {"voix": "Groot", "lignes": 4},
    ]
    assert "Duo" not in projet.ensemble
    assert "Trio" not in projet.ensemble


def test_une_citation_inconnue_n_ecrit_pas_de_cle_et_reste_sur_la_ligne():
    proposition = {
        "personnages": [{"nom": "Santa", "qui": "Homme"}],
        "structure": [{"nom": "Verse", "cite": ["Santa", "Fantôme"], "repliques": "une voix"}],
    }
    changements = comparer(Projet(), proposition)
    texte = " ".join(changement.libelle for changement in changements)
    assert "citation non reliée : Fantôme" in texte
    projet = appliquer_changements(Projet(), changements)
    assert projet.structure[0].voix_citees == ["Santa"]
    assert "Fantôme" not in projet.structure[0].voix_citees


def test_une_citation_ambiguë_est_dite_sur_la_ligne():
    projet = Projet(
        voix=[
            VoixNommee(cle="A", nom="Echo", qui="Homme"),
            VoixNommee(cle="B", balise="Echo", qui="Femme"),
        ]
    )
    changements = comparer(projet, {"structure": [{"nom": "Verse", "cite": ["echo"]}]})
    texte = " ".join(changement.libelle for changement in changements)
    assert "ambiguë" in texte
    applique = appliquer_changements(projet, changements)
    assert applique.structure[0].voix_citees == []


def test_assainir_reste_idempotent_avec_des_voix_nommees():
    payload = {
        "personnages": [
            {"nom": "Santa", "qui": "homme", "facon": ["Voix chuchotée"], "timbres": ["Douce / soft"]},
            {"nom": "", "qui": "Femme"},
            {"nom": "", "qui": "Homme"},
            {"nom": "Santa", "qui": "Femme"},
        ],
        "structure": [
            {
                "nom": "Verse",
                "cite": ["Santa", "Santa"],
                "repliques": [{"voix": "Santa", "lignes": 2}],
            }
        ],
    }
    propre = assainir_parametres(payload)
    assert propre == assainir_parametres(propre)
    assert [carte["nom"] for carte in propre["personnages"]] == ["Santa", "", ""]
    assert "cle" not in propre["personnages"][0]
    assert propre["structure"][0]["cite_indique"] is True
    assert "cite" not in propre["structure"][0]


def test_le_preremplissage_ne_change_pas_les_cartes_deja_la():
    projet = _projet_verse()
    projet.theme = ""
    cles = [voix.cle for voix in projet.voix]
    appliquer_parametres_ia(
        projet,
        {
            "theme": "un quai",
            "personnages": [{"nom": "Nova", "qui": "Femme"}, {"nom": "Santa", "qui": "Femme"}],
            "voix_types": ["Enfant"],
            "structure": [{"nom": "Chorus", "cite": ["Nova"]}],
        },
    )
    assert projet.theme == "un quai"
    assert [voix.cle for voix in projet.voix] == cles
    assert projet.voix[0].qui == "Homme"
    assert [section.nom for section in projet.structure] == ["Verse"]
    assert projet.structure[0].voix_citees == ["Santa", "Groot"]


def test_le_preremplissage_relie_seulement_un_qui_unique():
    seul = Projet(voix=[VoixNommee(cle="Santa", nom="Santa", qui="Homme")])
    appliquer_parametres_ia(seul, {"structure": [{"nom": "Verse", "voix": ["Homme"]}]})
    assert seul.structure[0].voix_citees == ["Santa"]
    assert seul.structure[0].repliques == "une voix"

    deux = Projet(
        voix=[
            VoixNommee(cle="Santa", nom="Santa", qui="Homme"),
            VoixNommee(cle="Groot", nom="Groot", qui="Homme"),
        ]
    )
    appliquer_parametres_ia(deux, {"structure": [{"nom": "Verse", "voix": ["Homme"]}]})
    assert deux.structure[0].voix_citees == []


def test_une_structure_acceptee_garde_les_citations_du_meme_rang():
    projet = _projet_verse()
    proposition = {"structure": [{"nom": "Verse", "lignes": 6}]}
    changements = comparer(projet, proposition)
    structure = next(changement for changement in changements if changement.champ == "structure")
    assert "détails modifiés" in structure.libelle
    assert "citations gardées : Verse" in structure.libelle
    applique = appliquer_changements(projet, changements)
    assert applique.structure[0].lignes == 6
    assert applique.structure[0].voix_citees == ["Santa", "Groot"]
    assert applique.structure[0].repliques == _liste()

    identique = comparer(projet, {"structure": [{"nom": "Verse", "lignes": 4}]})
    assert "détails modifiés" not in " ".join(changement.libelle for changement in identique)

    numerotee = appliquer_changements(
        projet,
        comparer(projet, {"structure": [{"nom": "Verse 1", "lignes": 6}]}),
    )
    assert numerotee.structure[0].nom == "Verse 1"
    assert numerotee.structure[0].voix_citees == ["Santa", "Groot"]
    assert numerotee.structure[0].repliques == _liste()


def test_une_section_retiree_emporte_ses_repliques_sur_la_ligne():
    projet = _projet_verse()
    changements = comparer(projet, {"structure": [{"nom": "Chorus", "lignes": 4}]})
    structure = next(changement for changement in changements if changement.champ == "structure")
    assert "Verse retirée" in structure.libelle
    assert "répliques : Santa (2), Groot (2)" in structure.libelle
    detail = decrire_structure_retouche(
        projet.structure,
        [{"nom": "Chorus"}],
        projet,
    )
    assert "Retirée : Verse" in detail
    assert "répliques : Santa (2), Groot (2)" in detail


def test_la_retouche_avec_structure_garde_les_citations():
    projet = _projet_verse()
    projet.langue = "Français"
    projet.structure.append(Section(nom="Chorus", lignes=4, voix_citees=["Santa"], repliques="une voix"))
    transport = FauxTransport().preparer("[Bridge]\nle pont")
    retoucher_paroles(
        projet,
        client_pour("DeepSeek", transport),
        "[Verse]\nbonjour\n\n[Chorus]\nrefrain",
        [],
        "une section de plus",
        "pop",
        structure=[
            {"nom": "Verse", "lignes": 6},
            {"nom": "Bridge"},
            {"nom": "Chorus"},
        ],
    )
    assert projet.structure[0].voix_citees == ["Santa", "Groot"]
    assert projet.structure[0].repliques == _liste()
    assert projet.structure[1].nom == "Bridge"
    assert projet.structure[1].voix_citees == []
    assert projet.structure[2].voix_citees == ["Santa"]


def test_la_ligne_type_de_voix_avec_une_seule_carte_change_cette_carte():
    projet = Projet(voix=[_santa()])
    changements = comparer(projet, {"voix_types": ["Femme"]})
    assert [changement.champ for changement in changements] == ["voix_modifiee"]
    assert "Santa" in changements[0].libelle
    assert "Femme" in changements[0].libelle
    applique = appliquer_changements(projet, changements)
    assert applique.voix[0].qui == "Femme"
    assert applique.voix[0].facon == ["Voix chuchotée"]

    deux = Projet(voix=[_santa(), _groot()])
    assert comparer(deux, {"voix_types": ["Femme"], "voix_timbres": ["Rauque"]}) == []


def test_une_ligne_de_carte_ne_vide_pas_les_champs_absents():
    projet = Projet(voix=[_santa()])
    changements = comparer(
        projet,
        {"personnages": [{"nom": "Santa", "qui": "Femme", "facon": [], "balise": "", "libre": ""}]},
    )
    assert len(changements) == 1
    applique = appliquer_changements(projet, changements)
    voix = applique.voix[0]
    assert voix.cle == "Santa"
    assert voix.nom == "Santa"
    assert voix.balise == "Santa"
    assert voix.qui == "Femme"
    assert voix.facon == ["Voix chuchotée"]
    assert voix.timbres == ["Douce / soft"]
    assert voix.libre == "warm"
    assert voix.techniques == ["growl"]
    assert voix.effets == ["reverb"]
    assert voix.effectif == ""


def test_tout_appliquer_ne_perd_ni_citation_ni_replique_ni_carte():
    projet = _projet_verse()
    projet.structure.append(
        Section(nom="Bridge", repliques={"mode": "libre", "voix": "Santa"})
    )
    proposition = {"theme": "un autre quai", "structure": [{"nom": "Verse", "lignes": 8}, {"nom": "Bridge"}]}
    changements = comparer(projet, proposition)
    for changement in changements:
        changement.coche = True
    applique = appliquer_changements(projet, changements)
    assert applique.theme == "un autre quai"
    assert [voix.cle for voix in applique.voix] == ["Santa", "Groot"]
    assert applique.structure[0].voix_citees == ["Santa", "Groot"]
    assert applique.structure[0].repliques == _liste()
    assert applique.structure[1].repliques == {"mode": "libre", "voix": "Santa"}


def test_un_dictionnaire_inattendu_traverse_la_proposition():
    inconnu = {"mode": "libre", "voix": "Santa"}
    projet = Projet(
        voix=[_santa()],
        structure=[Section(nom="Verse", voix_citees=["Santa"], repliques=inconnu)],
    )
    proposition = {"structure": [{"nom": "Verse", "repliques": "une voix", "lignes": 4}]}
    applique = appliquer_changements(projet, comparer(projet, proposition))
    assert applique.structure[0].repliques == inconnu
    assert applique.structure[0].voix_citees == ["Santa"]


def test_une_liste_vide_ou_inconnue_n_ecrit_rien():
    projet = _projet_verse()
    vide = appliquer_changements(
        projet,
        comparer(projet, {"structure": [{"nom": "Verse", "repliques": []}]}),
    )
    assert vide.structure[0].repliques == _liste()
    texte = appliquer_changements(
        projet,
        comparer(projet, {"structure": [{"nom": "Verse", "repliques": "autre chose"}]}),
    )
    assert texte.structure[0].repliques == _liste()


def test_une_liste_partielle_nomme_les_voix_retirees():
    projet = _projet_verse()
    changements = comparer(
        projet,
        {
            "structure": [
                {
                    "nom": "Verse",
                    "repliques": [
                        {"voix": "Santa", "lignes": 2},
                        {"voix": "Fantôme", "lignes": 2},
                    ],
                }
            ]
        },
    )
    texte = " ".join(changement.libelle for changement in changements)
    assert "voix retirées de la liste : Fantôme" in texte
    assert "répliques : Santa (2), Groot (2) → répliques : Santa (2)" in texte
    applique = appliquer_changements(projet, changements)
    assert applique.structure[0].repliques == [{"voix": "Santa", "lignes": 2}]
    assert applique.structure[0].voix_citees == ["Santa", "Groot"]


def test_une_citation_qui_retire_une_voix_montre_la_liste():
    projet = _projet_verse()
    changements = comparer(projet, {"structure": [{"nom": "Verse", "cite": ["Santa"]}]})
    texte = " ".join(changement.libelle for changement in changements)
    assert "citations Santa, Groot → Santa" in texte
    assert "répliques : Santa (2), Groot (2) → répliques : Santa (2)" in texte
    assert "voix retirées de la liste : Groot" in texte
    applique = appliquer_changements(projet, changements)
    assert applique.structure[0].voix_citees == ["Santa"]
    assert applique.structure[0].repliques == [{"voix": "Santa", "lignes": 2}]


def test_des_voix_inconnues_ne_vident_pas_la_liste():
    projet = _projet_verse()
    changements = comparer(
        projet,
        {
            "structure": [
                {
                    "nom": "Verse",
                    "repliques": [{"voix": "Fantôme", "lignes": 2}, {"voix": "Spectre", "lignes": 2}],
                }
            ]
        },
    )
    texte = " ".join(changement.libelle for changement in changements)
    assert "toutes les voix sont inconnues" in texte
    applique = appliquer_changements(projet, changements)
    assert applique.structure[0].repliques == _liste()


def test_l_instrumental_ne_propose_ni_n_applique_de_voix():
    projet = Projet(
        instrumental=True,
        voix=[_santa()],
        structure=[Section(nom="Intro")],
    )
    proposition = {
        "instrumental": True,
        "personnages": [{"nom": "Nova", "qui": "Femme"}],
        "voix_types": ["Femme"],
        "structure": [{"nom": "Intro"}, {"nom": "Solo", "voix": ["Femme"]}],
    }
    changements = comparer(projet, proposition)
    assert "voix_ajoutee" not in {changement.champ for changement in changements}
    assert "voix_types" not in {changement.champ for changement in changements}
    applique = appliquer_changements(projet, changements)
    assert [voix.cle for voix in applique.voix] == ["Santa"]
    assert applique.voix[0].nom == "Santa"

    vide = Projet(instrumental=True)
    appliquer_parametres_ia(
        vide,
        {"personnages": [{"nom": "Nova", "qui": "Femme"}], "voix_types": ["Femme"], "structure": [{"nom": "Verse", "voix": ["Femme"]}]},
    )
    assert vide.voix == []
    assert vide.structure[0].voix == ["Femme"]


def test_la_question_sur_le_nombre_de_voix_n_est_demandee_que_si_rien_ne_la_regle():
    actif = messages_assistant([], projet_valide(), "une idée")[0]["content"]
    assert "Une ou plusieurs voix chantent ?" in actif
    assert "Une seule voix" in actif
    assert "Plusieurs voix ensemble" in actif
    assert "Plusieurs voix qui se répondent" in actif
    assert "personnages" in actif
    assert "écrire maintenant" in actif
    coupe = messages_assistant([], projet_valide(), "Écris maintenant", questions_actives=False)[0]["content"]
    assert "Une ou plusieurs voix chantent ?" not in coupe
    assert "Propose directement" in coupe


def test_une_ancienne_proposition_s_applique_comme_avant():
    projet = _projet_verse()
    ancienne = {
        "message": "voilà",
        "questions": [],
        "proposition": {
            "theme": "brume",
            "structure": [
                {"nom": "Intro", "interpretation": "war drums, distant horn"},
                {"nom": "Verse", "lignes": 4},
                {"nom": "Chorus", "lignes": 4},
            ],
        },
    }
    lu = lire_reponse_assistant(json.dumps(ancienne))
    applique = appliquer_changements(projet, comparer(projet, lu.proposition))
    assert applique.theme == "brume"
    assert applique.structure[1].nom == "Verse"
    assert applique.structure[1].voix_citees == ["Santa", "Groot"]
    assert applique.structure[1].repliques == _liste()
    assert applique.structure[0].voix_citees == []


def test_les_drapeaux_ne_sortent_pas_du_fichier_enregistre(tmp_path):
    proposition = {
        "personnages": [{"nom": "Santa", "qui": "Homme"}],
        "structure": [{"nom": "Verse", "cite": ["Santa", "Fantôme"], "repliques": "une voix"}],
        "theme": "une note",
    }
    projet = appliquer_changements(Projet(styles=["Pop"]), comparer(Projet(styles=["Pop"]), proposition))
    nom = sauvegarder_prompt(tmp_path, projet, ResultatGeneration(theme="une note"), "Note")
    data = charger_prompt(tmp_path, nom)
    trouvees: set[str] = set()
    _cles(data, trouvees)
    assert _CLES_INTERDITES.isdisjoint(trouvees)
    assert data["voix"][0]["cle"] == "Santa"
    assert data["structure"][0]["voix_citees"] == ["Santa"]


def test_une_ancienne_conversation_se_relit_sans_reecrire_les_drapeaux(tmp_path):
    ancienne = {
        "message": "voilà",
        "questions": [],
        "proposition": {"theme": "brume", "tempo_bpm": 100, "structure": [{"nom": "Verse"}]},
    }
    nom, _data = nouvelle_conversation(tmp_path, "DeepSeek")
    ajouter_message(
        tmp_path,
        nom,
        {"role": "assistant", "texte": "voilà", "json_brut": json.dumps(ancienne)},
    )
    relu = charger_conversation(tmp_path, nom)
    brut = relu["messages"][0]["json_brut"]
    assert "cite_indique" not in brut
    assert "personnages" not in brut
    lu = lire_reponse_assistant(brut)
    projet = _projet_verse()
    applique = appliquer_changements(projet, comparer(projet, lu.proposition))
    assert applique.theme == "brume"
    assert applique.tempo_bpm == 100
    assert applique.structure[0].voix_citees == ["Santa", "Groot"]
    assert applique.structure[0].repliques == _liste()


def test_une_voix_ajoutee_decochee_n_est_pas_citee():
    proposition = {
        "personnages": [{"nom": "Nova", "qui": "Femme"}],
        "structure": [{"nom": "Verse", "cite": ["Nova"], "repliques": "une voix"}],
    }
    changements = comparer(Projet(structure=[Section(nom="Verse", voix_citees=["Santa"])]), proposition)
    for changement in changements:
        if changement.champ == "voix_ajoutee":
            changement.coche = False
    rapport = RapportApplication()
    applique = appliquer_changements(
        Projet(structure=[Section(nom="Verse", voix_citees=["Santa"])]),
        changements,
        rapport,
    )
    assert applique.voix == []
    assert applique.structure[0].voix_citees == ["Santa"]
    assert rapport.citations_non_appliquees == 1


def test_deux_voix_sans_nom_restent_deux_voix():
    proposition = {
        "personnages": [
            {"nom": "", "qui": "Homme"},
            {"nom": "", "qui": "Femme"},
        ]
    }
    projet = appliquer_changements(Projet(), comparer(Projet(), proposition))
    assert [voix.cle for voix in projet.voix] == ["Homme", "Femme"]
    assert [voix.nom for voix in projet.voix] == ["", ""]


def test_la_fusion_numerotee_garde_les_citations_dans_la_fonction():
    actuelle = [Section(nom="Verse", voix_citees=["Santa"], repliques=_liste())]
    fusion = sections_fusionnees(actuelle, [{"nom": "Verse 1", "lignes": 8}])
    assert fusion[0].nom == "Verse 1"
    assert fusion[0].voix_citees == ["Santa"]
    assert fusion[0].repliques == _liste()


def test_le_souvenir_des_repliques_survit_a_une_ligne_sans_rapport(qapp, tmp_path):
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
    projet = compositeur.lire_projet()
    projet.theme = "un autre thème"
    compositeur.afficher_projet(projet, raccorder_souvenir=True)
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa", True)
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == [
        {"voix": "Santa", "lignes": 2},
        {"voix": "Femme", "lignes": 4},
    ]
    compositeur.close()
    qapp.processEvents()


def test_ouvrir_une_structure_ne_raccorde_pas_le_souvenir(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse")])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    compositeur.structure.cocher_voix("Femme")
    compositeur.structure.choisir_repliques("liste")
    compositeur.structure.ajouter_ligne_replique("Santa", 2)
    compositeur.structure.ajouter_ligne_replique("Femme", 4)
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa", False)
    qapp.processEvents()
    compositeur.structure.definir(compositeur.lire_projet().structure)
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa", True)
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].repliques == [{"voix": "Femme", "lignes": 4}]
    compositeur.close()
    qapp.processEvents()
