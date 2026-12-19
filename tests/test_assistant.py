"""Moteur de l'assistant, sans réseau et sans interface."""

import json
import re
from datetime import datetime

import pytest

from suno_prompt.core.assistant import (
    appliquer_changements,
    comparer,
    lire_reponse_assistant,
)
from suno_prompt.core.catalogues import fournisseurs, obtenir_fournisseur
from suno_prompt.core.cout import arrondir_cout, calculer_cout
from suno_prompt.core.modeles import NIVEAUX_AUDACE
from suno_prompt.core.prompts import PHRASES_AUDACE, messages_assistant
from suno_prompt.providers.assistant import MAX_TOKENS_ASSISTANT, repondre_assistant
from suno_prompt.providers.client import ouvrir_client
from suno_prompt.providers.erreurs import Annulation, ErreurIA, ErreurTransport
from suno_prompt.providers.secrets import CoffreMemoire
from suno_prompt.storage.conversations import (
    ajouter_message,
    charger_conversation,
    derniere_conversation,
    nouvelle_conversation,
)
from tests.fakes import FauxTransport, client_pour, projet_valide

FOURNISSEURS = ("DeepSeek", "OpenAI", "Groq", "OpenRouter", "xAI")


def _proposition():
    return {
        "message": "Voilà une piste. Le tempo est une idée, à toi de voir.",
        "questions": [],
        "proposition": {
            "theme": "brume sur le quai",
            "styles": ["Techno", "Zzz"],
            "tempo_bpm": 132,
            "audace": "inventive",
            "langue": "Français",
            "structure": [
                {
                    "nom": "Intro",
                    "lignes": 0,
                    "interpretation": "war drums, distant horn",
                },
                {"nom": "Verse", "lignes": 4},
                {"nom": "Chorus", "lignes": 4},
            ],
        },
    }


def _json_proposition():
    return json.dumps(_proposition(), ensure_ascii=False)


def test_lire_json_valide_entoure_et_virgule_finale():
    lu = lire_reponse_assistant(_json_proposition())
    assert lu.message.startswith("Voilà")
    assert lu.questions == []
    assert lu.proposition["theme"] == "brume sur le quai"
    assert lu.proposition["tempo_bpm"] == 132

    entoure = "Bien sûr :\n" + _json_proposition() + "\nVoilà."
    assert lire_reponse_assistant(entoure).proposition["styles"] == ["Techno", "Zzz"]

    virgule = 'Note {"message": "ok", "questions": ["Une question ?",], "proposition": null,}'
    lu = lire_reponse_assistant(virgule)
    assert lu.message == "ok"
    assert lu.questions == ["Une question ?"]
    assert lu.proposition is None


def test_lire_champ_inconnu_et_valeur_hors_limites():
    structure = [{"nom": "Couplet", "interpretation": "[war drums]\ndistant horn"}]
    structure.extend({"nom": "Intro"} for _ in range(30))
    texte = json.dumps(
        {
            "message": "voilà",
            "questions": ["a", "b", "", "c", "d"],
            "couleur": "bleu",
            "proposition": {
                "theme": "brume",
                "tempo_bpm": 20,
                "audace": "folle",
                "langue": "Klingon",
                "exclude": "a\n" + ("b" * 300),
                "structure": structure,
                "inconnu": True,
            },
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(texte)
    assert lu.message == "voilà"
    assert lu.questions == ["a", "b", "c", "d"]
    assert "couleur" not in lu.proposition
    assert "tempo_bpm" not in lu.proposition
    assert "audace" not in lu.proposition
    assert lu.proposition["langue"] == "Klingon"
    assert "inconnu" not in lu.proposition
    assert len(lu.proposition["exclude"]) == 200
    assert "\n" not in lu.proposition["exclude"]
    assert len(lu.proposition["structure"]) == 24
    assert lu.proposition["structure"][0]["nom"] == "Verse"
    assert lu.proposition["structure"][0]["interpretation"] == "war drums distant horn"
    assert "[" not in lu.proposition["structure"][0]["interpretation"]


def test_lire_texte_non_json_ne_propose_rien():
    lu = lire_reponse_assistant("Je ne sais pas encore.")
    assert lu.message == "Je ne sais pas encore."
    assert lu.proposition is None
    assert lu.questions == []
    lu = lire_reponse_assistant("")
    assert lu.message == ""
    assert lu.proposition is None


def test_comparer_et_refus_partiel():
    projet = projet_valide()
    lu = lire_reponse_assistant(_json_proposition())
    changements = comparer(projet, lu.proposition)
    champs = {changement.champ for changement in changements}
    assert "langue" not in champs
    assert "theme" in champs
    assert "tempo_bpm" in champs
    assert "structure" in champs
    tempo = next(changement for changement in changements if changement.champ == "tempo_bpm")
    assert tempo.libelle == "Tempo : vide → 132 BPM"
    assert tempo.ancien == 0
    assert tempo.nouveau == 132
    styles = next(changement for changement in changements if changement.champ == "styles")
    assert styles.ancien == ["Hardstyle"]
    assert styles.nouveau == ["Techno", "Zzz"]
    assert "hors catalogue : Zzz" in styles.libelle
    structure = next(changement for changement in changements if changement.champ == "structure")
    assert structure.libelle == "Structure : 3 sections proposées"

    for changement in changements:
        if changement.champ != "tempo_bpm":
            changement.coche = False
    copie = appliquer_changements(projet, changements)
    assert copie is not projet
    assert projet.tempo_bpm == 0
    assert projet.theme == "une nuit d'été"
    assert projet.styles == ["Hardstyle"]
    assert projet.audace == "équilibrée"
    assert copie.tempo_bpm == 132
    assert copie.theme == "une nuit d'été"
    assert copie.styles == ["Hardstyle"]
    assert copie.audace == "équilibrée"
    assert copie.structure == []

    tout = appliquer_changements(projet, comparer(projet, lu.proposition))
    assert tout.theme == "brume sur le quai"
    assert tout.styles == ["Techno", "Zzz"]
    assert tout.audace == "inventive"
    assert [section.nom for section in tout.structure] == ["Intro", "Verse", "Chorus"]
    assert tout.structure[0].interpretation == "war drums, distant horn"
    assert projet.theme == "une nuit d'été"


def test_un_theme_de_300_mots_remplace_par_40_arrive_decoche():
    ancien = " ".join(f"mot{index}" for index in range(300))
    propose = " ".join(f"autre{index}" for index in range(40))
    assert len(ancien.split()) == 300
    assert len(propose.split()) == 40
    changements = comparer(projet_valide(theme=ancien), {"theme": propose})
    theme = next(changement for changement in changements if changement.champ == "theme")
    assert theme.coche is False
    assert "des passages écrits ne sont pas repris" in theme.libelle


def test_audace_inconnue_est_ignoree_et_les_trois_niveaux_passent():
    for niveau in NIVEAUX_AUDACE:
        lu = lire_reponse_assistant(
            json.dumps({"message": "ok", "questions": [], "proposition": {"audace": niveau}})
        )
        assert lu.proposition["audace"] == niveau
    lu = lire_reponse_assistant(
        json.dumps({"message": "ok", "questions": [], "proposition": {"audace": "folle", "theme": "brume"}})
    )
    assert "audace" not in lu.proposition
    assert comparer(projet_valide(audace="équilibrée"), {"audace": "équilibrée"}) == []


def test_consignes_guident_sans_exemple_de_genre():
    projet = projet_valide()
    messages = messages_assistant([], projet, "une ballade triste")
    systeme = messages[0]["content"]
    assert messages[-1]["content"] == "une ballade triste"
    assert "C'est lui qui décide" in systeme
    assert "au plus 3 questions" in systeme
    assert "faire au mieux" in systeme
    assert "Générer les prompts" in systeme
    assert "une nuit d'été" in systeme
    assert "non choisi" in systeme
    assert "Hardstyle" in systeme
    assert PHRASES_AUDACE["assistant"]["équilibrée"] in systeme
    assert PHRASES_AUDACE["assistant"]["sobre"] not in systeme
    assert PHRASES_AUDACE["assistant"]["inventive"] not in systeme
    assert re.search(r"\bnéon\b", systeme.lower()) is None
    assert "neon" not in systeme.lower()
    assert "Guitar Solo" not in systeme
    assert "<voix>" not in systeme
    assert "commence par {" in systeme


def test_repondre_limite_l_historique_calcule_le_cout_et_n_ecrit_pas_le_projet():
    historique = []
    for index in range(14):
        if index % 2 == 0:
            historique.append({"role": "user", "content": f"question {index}"})
        else:
            historique.append(
                {
                    "role": "assistant",
                    "content": "bulle jolie",
                    "json_brut": json.dumps(
                        {"message": f"reponse {index}", "questions": [], "proposition": None},
                        indent=2,
                    ),
                }
            )
    projet = projet_valide(temperature=0.7)
    transport = FauxTransport().preparer(_json_proposition())
    client = client_pour("DeepSeek", transport)
    resultat = repondre_assistant(client, historique, projet, "fais au mieux")
    assert projet.theme == "une nuit d'été"
    assert projet.styles == ["Hardstyle"]
    requete = transport.requetes[0]
    assert requete.json_mode is True
    assert requete.max_tokens == MAX_TOKENS_ASSISTANT
    assert requete.temperature == 0.5
    contenus = [message["content"] for message in requete.messages]
    assert "question 0" not in "\n".join(contenus)
    assert "question 2" in contenus
    assert "question 12" in contenus
    assert "fais au mieux" == contenus[-1]
    assert "une nuit d'été" in contenus[0]
    assert "bulle jolie" not in "\n".join(contenus)
    assert '{"message":"reponse 3"' in "\n".join(contenus)
    assert len(requete.messages) == 1 + 12 + 1
    assert resultat.reponse.proposition["tempo_bpm"] == 132
    assert resultat.usage["prompt_tokens"] == 1000
    assert resultat.usage["completion_tokens"] == 500
    assert resultat.cout_usd == arrondir_cout(calculer_cout(client.config, resultat.usage))
    assert resultat.fournisseur == "DeepSeek"
    assert resultat.modele == obtenir_fournisseur("DeepSeek")["modele"]
    assert resultat.tronquee is False

    bas = FauxTransport().preparer(_json_proposition())
    repondre_assistant(client_pour("OpenAI", bas), [], projet_valide(temperature=0.2), "bref")
    assert bas.requetes[0].temperature == 0.2


def test_json_casse_est_relance_une_fois():
    transport = FauxTransport().preparer("bonjour, pas de json").preparer(_json_proposition())
    resultat = repondre_assistant(
        client_pour("OpenAI", transport), [], projet_valide(), "une ballade"
    )
    assert len(transport.requetes) == 2
    assert transport.requetes[0].json_mode is True
    assert transport.requetes[1].json_mode is True
    assert "uniquement par un objet JSON" in transport.requetes[1].messages[-1]["content"]
    assert "uniquement par un objet JSON" not in transport.requetes[0].messages[-1]["content"]
    assert resultat.reponse.proposition["theme"] == "brume sur le quai"
    assert resultat.usage["prompt_tokens"] == 2000
    assert resultat.usage["completion_tokens"] == 1000

    transport = FauxTransport().preparer("bonjour").preparer("toujours pas", fin="length")
    resultat = repondre_assistant(
        client_pour("Groq", transport), [], projet_valide(), "une ballade"
    )
    assert resultat.reponse.message == "toujours pas"
    assert resultat.reponse.proposition is None
    assert resultat.tronquee is True
    assert any("Réponse coupée" in texte for texte in resultat.avertissements)


def test_annule_avant_l_appel():
    transport = FauxTransport().preparer(_json_proposition())
    with pytest.raises(Annulation):
        repondre_assistant(
            client_pour("DeepSeek", transport),
            [],
            projet_valide(),
            "une ballade",
            annule=lambda: True,
        )
    assert transport.requetes == []


def test_contexte_court_raccourcit_l_historique():
    transport = FauxTransport().preparer(_json_proposition())
    client = client_pour("OpenRouter", transport)
    client.config["contexte_jetons"] = 10
    historique = [{"role": "user", "content": f"souvenir {index} " + ("x" * 500)} for index in range(4)]
    resultat = repondre_assistant(client, historique, projet_valide(), "suite")
    contenus = "\n".join(message["content"] for message in transport.requetes[0].messages)
    assert "souvenir 0" not in contenus
    assert any(
        "historique raccourci pour tenir dans le contexte de OpenRouter" in texte
        for texte in resultat.avertissements
    )
    assert client.config.get("contexte_jetons") == 10
    assert "contexte_jetons" not in fournisseurs()["OpenRouter"]


@pytest.mark.parametrize("nom", FOURNISSEURS)
def test_fournisseur_json_valide(nom):
    transport = FauxTransport().preparer(_json_proposition())
    client = client_pour(nom, transport)
    resultat = repondre_assistant(client, [], projet_valide(), "une ballade")
    assert resultat.reponse.proposition["theme"] == "brume sur le quai"
    assert resultat.fournisseur == nom
    assert resultat.modele == obtenir_fournisseur(nom)["modele"]
    assert transport.requetes[0].json_mode is True
    assert transport.requetes[0].modele == obtenir_fournisseur(nom)["modele"]
    assert resultat.cout_usd == arrondir_cout(calculer_cout(client.config, resultat.usage))
    if nom == "DeepSeek":
        assert transport.requetes[0].extra_body == {"thinking": {"type": "disabled"}}
    if nom == "xAI":
        assert transport.requetes[0].api == "responses"
        assert transport.requetes[0].raisonnement == "low"


@pytest.mark.parametrize("nom", FOURNISSEURS)
def test_fournisseur_extrait_un_json_au_milieu_du_texte(nom):
    texte = 'Voici mon avis {"message": "salut", "questions": [], "proposition": {"theme": "pluie"}} merci'
    transport = FauxTransport().preparer(texte)
    resultat = repondre_assistant(client_pour(nom, transport), [], projet_valide(), "idée")
    assert len(transport.requetes) == 1
    assert resultat.reponse.message == "salut"
    assert resultat.reponse.proposition["theme"] == "pluie"


@pytest.mark.parametrize("nom", FOURNISSEURS)
def test_fournisseur_replie_si_le_mode_json_est_refuse(nom):
    transport = FauxTransport().preparer(
        'texte {"message": "salut", "questions": [], "proposition": {"theme": "pluie"}}'
    )
    transport.erreurs = [ErreurTransport(status=400, temporaire=False, json_non_supporte=True)]
    resultat = repondre_assistant(client_pour(nom, transport), [], projet_valide(), "idée")
    assert transport.requetes[0].json_mode is True
    assert transport.requetes[1].json_mode is False
    assert resultat.reponse.proposition["theme"] == "pluie"


@pytest.mark.parametrize("nom", FOURNISSEURS)
def test_fournisseur_message_brut_si_le_json_reste_illisible(nom):
    transport = FauxTransport().preparer("pas json").preparer("encore du texte")
    resultat = repondre_assistant(client_pour(nom, transport), [], projet_valide(), "idée")
    assert len(transport.requetes) == 2
    assert resultat.reponse.proposition is None
    assert resultat.reponse.message == "encore du texte"


def test_cle_absente_sans_appel():
    transport = FauxTransport()
    with pytest.raises(ErreurIA) as info:
        ouvrir_client("Groq", coffre=CoffreMemoire(), environ={}, transport=transport)
    assert "Clé API introuvable" in str(info.value)
    assert "Groq" in str(info.value)
    assert transport.requetes == []


def test_discussion_enregistree_puis_relue(tmp_path):
    nom, vide = nouvelle_conversation(
        tmp_path, "DeepSeek", moment=datetime(2026, 11, 19, 10, 0, 0)
    )
    assert vide["version"] == 1
    assert vide["messages"] == []
    assert vide["fournisseur"] == "DeepSeek"
    ajouter_message(
        tmp_path,
        nom,
        {
            "role": "user",
            "texte": "une ballade",
            "api_key": "sk-SECRET-NE-PAS-VOIR",
            "Authorization": "Bearer secret",
            "date": "2026-11-19 10:00:01",
        },
    )
    ajouter_message(
        tmp_path,
        nom,
        {
            "role": "assistant",
            "texte": "Voilà une piste.",
            "json_brut": _json_proposition(),
            "cout_usd": 0.001,
            "usage": {
                "prompt_tokens": 1000,
                "completion_tokens": 500,
                "total_tokens": 1500,
                "cle": "sk-SECRET-NE-PAS-VOIR",
            },
            "date": "2026-11-19 10:00:02",
        },
    )
    relu = charger_conversation(tmp_path, nom)
    assert relu["messages"][0]["texte"] == "une ballade"
    assert relu["messages"][1]["texte"] == "Voilà une piste."
    assert "brume sur le quai" in relu["messages"][1]["json_brut"]
    assert relu["messages"][1]["usage"] == {
        "prompt_tokens": 1000,
        "completion_tokens": 500,
        "total_tokens": 1500,
    }
    assert relu["cout_total_usd"] == pytest.approx(0.001)
    assert relu["modifie_le"] == "2026-11-19 10:00:02"
    brut = (tmp_path / nom).read_text(encoding="utf-8")
    assert "sk-" not in brut
    assert "api_key" not in brut
    assert "Authorization" not in brut
    assert not list(tmp_path.glob("*.tmp"))

    autre, _data = nouvelle_conversation(
        tmp_path, "OpenAI", moment=datetime(2026, 11, 19, 11, 0, 0)
    )
    nom_dernier, derniere = derniere_conversation(tmp_path)
    assert nom_dernier == autre
    assert derniere["fournisseur"] == "OpenAI"
    assert charger_conversation(tmp_path, nom)["fournisseur"] == "DeepSeek"


def test_une_question_objet_garde_cinq_choix_propres():
    from suno_prompt.core.assistant import choix_complets

    choix = ["Calme", "", "Calme", "Vif", "Large", "Court", "Doux"]
    assert len(choix) == 7
    brut = json.dumps(
        {
            "message": "ok",
            "etape": "questions",
            "questions": [
                {
                    "id": "energie",
                    "sujet": "énergie",
                    "question": "Quelle énergie ?",
                    "choix": choix,
                    "champ": "tempo_bpm",
                }
            ],
            "proposition": {"theme": "pluie"},
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(brut)
    question = lu.questions_detaillees[0]
    assert question.choix == ["Calme", "Vif", "Large", "Court", "Doux"]
    assert len(question.choix) <= 5
    assert question.plusieurs is False
    assert question.champ == "tempo_bpm"
    assert question.sujet == "énergie"
    assert lu.questions == ["Quelle énergie ?"]
    assert lu.proposition["theme"] == "pluie"
    assert lu.etape == "questions"
    assert choix_complets(question)[-2:] == ["Autre", "L'assistant décide"]
    assert "Autre" not in question.choix

    trop_long = "x" * 81
    lu_long = lire_reponse_assistant(
        json.dumps(
            {
                "message": "ok",
                "questions": [
                    {
                        "id": "a",
                        "question": "Lequel ?",
                        "choix": ["Un", trop_long, "Un", "", "Deux"],
                        "plusieurs": True,
                    }
                ],
            }
        )
    )
    assert lu_long.questions_detaillees[0].choix == ["Un", "Deux"]
    assert lu_long.questions_detaillees[0].plusieurs is True


def test_une_ancienne_question_en_texte_reste_lue():
    brut = json.dumps(
        {"message": "ok", "questions": ["Une question simple ?"], "proposition": None}
    )
    lu = lire_reponse_assistant(brut)
    assert lu.questions == ["Une question simple ?"]
    assert len(lu.questions_detaillees) == 1
    assert lu.questions_detaillees[0].texte == "Une question simple ?"
    assert lu.questions_detaillees[0].choix == []
    assert lu.questions_detaillees[0].plusieurs is False


def test_un_id_en_double_est_renomme_et_une_question_vide_est_ignoree():
    brut = json.dumps(
        {
            "message": "ok",
            "questions": [
                {"id": "voix", "question": "Qui ?", "choix": ["A", "B"]},
                {"id": "voix", "question": "Laquelle ?", "choix": ["C", "D"]},
                {"id": "vide", "question": "  ", "choix": ["Z"]},
                "Une question simple ?",
            ],
        }
    )
    lu = lire_reponse_assistant(brut)
    assert [question.texte for question in lu.questions_detaillees] == [
        "Qui ?",
        "Laquelle ?",
        "Une question simple ?",
    ]
    assert lu.questions == ["Qui ?", "Laquelle ?", "Une question simple ?"]
    assert lu.questions_detaillees[0].id == "voix"
    assert lu.questions_detaillees[1].id == "voix-2"
    assert lu.questions_detaillees[2].choix == []


def test_le_plafond_depend_du_tour():
    questions = [f"Question {index} ?" for index in range(7)]
    brut = json.dumps(
        {"message": "ok", "questions": questions, "proposition": None},
        ensure_ascii=False,
    )
    premier = lire_reponse_assistant(brut, "", "", [])
    assert premier.questions == questions[:5]
    assert premier.questions_detaillees[0].choix == []

    historique = [
        {
            "role": "assistant",
            "json_brut": json.dumps(
                {"message": "q", "questions": ["Déjà ?"], "proposition": None}
            ),
        }
    ]
    second = lire_reponse_assistant(brut, "", "", historique)
    assert second.questions == questions[:3]


def test_tours_de_questions_compte_puis_repart_apres_une_proposition():
    from suno_prompt.core.assistant import tours_de_questions

    def assistant(questions, proposition=None):
        return {
            "role": "assistant",
            "json_brut": json.dumps(
                {"message": "ok", "questions": questions, "proposition": proposition}
            ),
        }

    historique = [
        {"role": "user", "content": "idée"},
        assistant(["Q1 ?"]),
        {"role": "user", "content": "réponse"},
        assistant(["Q2 ?"]),
    ]
    assert tours_de_questions(historique) == 2
    assert tours_de_questions(historique + [assistant(["Q3 ?"])]) == 2
    assert tours_de_questions(historique + [assistant([], {"theme": "pluie"})]) == 0


def test_formater_reponses_garde_le_texte_libre():
    from suno_prompt.core.assistant import Question, formater_reponses, message_ecrire_maintenant

    questions = [
        Question("1", "énergie", "Quelle énergie ?", ["Calme", "Vif"]),
        Question("2", "voix", "Qui chante ?", ["A", "B"], True),
        Question("3", "réplique", "Quelle réplique ?"),
        Question("4", "fin", "Comment finir ?"),
        Question("5", "tempo", "Quel tempo ?"),
    ]
    texte = formater_reponses(
        questions,
        ["Calme", ["Femme", "Homme"], "« Je s'appelle Groot »", "L'assistant décide", ""],
    )
    assert texte == (
        "Mes réponses :\n"
        "1. Quelle énergie ? → Calme\n"
        "2. Qui chante ? → Femme, Homme\n"
        "3. Quelle réplique ? → « Je s'appelle Groot »\n"
        "4. Comment finir ? → L'assistant décide\n"
        "5. Quel tempo ? → L'assistant décide"
    )
    assert message_ecrire_maintenant() == (
        "Écris maintenant : décide de ce qui reste et propose"
    )


def test_le_mode_questions_change_les_consignes():
    from suno_prompt.core.assistant import tours_de_questions
    from suno_prompt.core.catalogues import aplatir, styles

    actif = messages_assistant([], projet_valide(), "une idée")[0]["content"]
    assert "Avant d'écrire, assure-toi de comprendre" in actif
    assert "Propose directement : décide toi-même" not in actif
    debut = actif.index("Avant d'écrire")
    fin = actif.index("Tiens compte des réglages")
    partie = actif[debut:fin]
    for nom in aplatir(styles()):
        assert nom.casefold() not in partie.casefold()

    coupe = messages_assistant(
        [], projet_valide(), "une idée", questions_actives=False
    )[0]["content"]
    assert "Propose directement : décide toi-même" in coupe
    assert "Avant d'écrire, assure-toi de comprendre" not in coupe

    def tour(texte):
        return {
            "role": "assistant",
            "json_brut": json.dumps(
                {"message": texte, "questions": ["Quoi ?"], "proposition": None}
            ),
        }

    historique = [tour("un"), {"role": "user", "content": "x"}, tour("deux")]
    assert tours_de_questions(historique) == 2
    plafond = messages_assistant(historique, projet_valide(), "suite")[0]["content"]
    assert "Propose directement : décide toi-même" in plafond
    assert "Avant d'écrire, assure-toi de comprendre" not in plafond


def test_messages_assistant_sans_nouveau_parametre():
    messages = messages_assistant([], projet_valide(), "bonjour")
    assert messages[0]["role"] == "system"
    assert messages[-1] == {"role": "user", "content": "bonjour"}
    assert "Avant d'écrire, assure-toi de comprendre" in messages[0]["content"]
    assert "liste vide pour toutes" in messages[0]["content"]


def test_l_historique_renvoie_les_objets_en_json_compact():
    from suno_prompt.core.assistant import preparer_historique

    objet = {
        "message": "Je résume.",
        "etape": "questions",
        "questions": [
            {
                "id": "voix",
                "sujet": "voix",
                "question": "Qui chante ?",
                "choix": ["Femme", "Homme"],
                "plusieurs": False,
                "champ": "voix_types",
            }
        ],
        "proposition": None,
    }
    historique = [
        {
            "role": "assistant",
            "content": "bulle jolie",
            "json_brut": json.dumps(objet, ensure_ascii=False, indent=2),
        }
    ]
    prets = preparer_historique(historique)
    assert prets == [
        {
            "role": "assistant",
            "content": json.dumps(objet, ensure_ascii=False, separators=(",", ":")),
        }
    ]
    assert "bulle jolie" not in prets[0]["content"]


def test_repondre_transmet_le_mode_et_le_theme():
    transport = FauxTransport().preparer(
        json.dumps({"message": "ok", "questions": [], "proposition": None})
    )
    projet = projet_valide(theme="une note deja la")
    repondre_assistant(
        client_pour("DeepSeek", transport),
        [],
        projet,
        "idée",
        questions_actives=False,
    )
    systeme = transport.requetes[0].messages[0]["content"]
    assert "Propose directement : décide toi-même" in systeme
    assert "une note deja la" in systeme
    assert projet.theme == "une note deja la"

    questions = [f"Question {index} ?" for index in range(7)]
    suite = FauxTransport().preparer(
        json.dumps({"message": "suite", "questions": questions, "proposition": None})
    )
    historique = [
        {
            "role": "assistant",
            "json_brut": json.dumps(
                {"message": "q", "questions": ["Déjà ?"], "proposition": None}
            ),
        }
    ]
    resultat = repondre_assistant(
        client_pour("DeepSeek", suite),
        historique,
        projet_valide(theme="une note deja la"),
        "réponse",
    )
    assert resultat.reponse.questions == questions[:3]
    assert "une note deja la" in suite.requetes[0].messages[0]["content"]


def test_questions_avant_ecrire_est_actif_par_defaut(tmp_path):
    from suno_prompt.storage.reglages import Reglages

    assert Reglages(tmp_path).questions_avant_ecrire() is True
    reglages = Reglages(tmp_path)
    reglages.definir_questions_avant_ecrire(False)
    reglages.enregistrer()
    assert Reglages(tmp_path).questions_avant_ecrire() is False


def _tour_questions(texte):
    return {
        "role": "assistant",
        "json_brut": json.dumps(
            {"message": texte, "questions": ["Quoi ?"], "proposition": None},
            ensure_ascii=False,
        ),
    }


def test_un_tour_supplementaire_change_seulement_ce_tour():
    from suno_prompt.core.assistant import (
        QUESTIONS_TOUR_1,
        QUESTIONS_TOUR_2,
        TOURS_QUESTIONS_MAX,
        message_autres_questions,
        plafond_questions,
        tours_de_questions,
    )

    assert QUESTIONS_TOUR_1 == 5
    assert QUESTIONS_TOUR_2 == 3
    assert TOURS_QUESTIONS_MAX == 2
    assert plafond_questions(0) == 5
    assert plafond_questions(1) == 3
    historique = [_tour_questions("un"), {"role": "user", "content": "x"}, _tour_questions("deux")]
    assert tours_de_questions(historique) == 2
    sans_clic = messages_assistant(historique, projet_valide(), "suite")[0]["content"]
    assert "Propose directement : décide toi-même" in sans_clic
    assert "tour de questions supplémentaire" not in sans_clic

    extra = messages_assistant(
        historique,
        projet_valide(),
        message_autres_questions(),
        questions_actives=False,
        autres_questions=True,
    )[0]["content"]
    assert "Avant d'écrire, assure-toi de comprendre" in extra
    assert "tour de questions supplémentaire" in extra
    assert "au plus 3 questions" in extra
    assert "ce qui reste flou" in extra
    assert "Propose directement : décide toi-même" not in extra
    assert message_autres_questions() == "Pose-moi d'autres questions avant de continuer"

    questions = [f"Question {index} ?" for index in range(6)]
    lu = lire_reponse_assistant(
        json.dumps({"message": "encore", "questions": questions, "proposition": None}),
        autres_questions=True,
    )
    assert lu.questions == questions[:3]
    premier = lire_reponse_assistant(
        json.dumps({"message": "debut", "questions": questions, "proposition": None})
    )
    assert len(premier.questions) == 5

    apres_proposition = [
        {
            "role": "assistant",
            "json_brut": json.dumps(
                {"message": "piste", "questions": [], "proposition": {"theme": "brume"}}
            ),
        }
    ]
    normal = messages_assistant(apres_proposition, projet_valide(), "suite")[0]["content"]
    assert "C'est le premier tour" in normal
    suite = apres_proposition + [
        {
            "role": "assistant",
            "tour_supplementaire": True,
            "json_brut": json.dumps(
                {"message": "encore", "questions": ["Le tempo ?"], "proposition": None}
            ),
        }
    ]
    suivant = messages_assistant(suite, projet_valide(), "120")[0]["content"]
    assert "Propose directement : décide toi-même" in suivant
    assert "tour de questions supplémentaire" not in suivant


def test_une_retouche_precise_sapplique_sans_nouvelles_questions():
    actif = messages_assistant([], projet_valide(), "une idée")[0]["content"]
    assert "modification précise" in actif
    assert "change de sujet" in actif
    assert "sans relancer de questions" in actif
    coupe = messages_assistant(
        [], projet_valide(), "une idée", questions_actives=False
    )[0]["content"]
    assert "modification précise" not in coupe
    assert "Propose directement : décide toi-même" in coupe


def test_la_consigne_de_tour_n_est_pas_repetee():
    premier = messages_assistant([], projet_valide(), "une idée")[0]["content"]
    assert premier.count("C'est le premier tour : pose 3 à 5 questions.") == 1
    assert (
        premier.count(
            "Au deuxième tour, tu poseras au plus 3 questions, et seulement si c'est utile."
        )
        == 1
    )
    assert "C'est le deuxième tour" not in premier
    assert "Au 1er tour" not in premier
    assert "au plus 3 questions" in premier
    assert "faire au mieux" in premier

    second = messages_assistant(
        [_tour_questions("un")], projet_valide(), "suite"
    )[0]["content"]
    assert (
        second.count(
            "C'est le deuxième tour : pose au plus 3 questions, et seulement si c'est utile."
        )
        == 1
    )
    assert "C'est le premier tour" not in second
    assert "Au 1er tour" not in second
    assert "au plus 3 questions" in second


def test_le_tour_en_plus_survit_a_l_enregistrement(tmp_path):
    nom, _vide = nouvelle_conversation(
        tmp_path, "DeepSeek", moment=datetime(2026, 12, 2, 9, 0, 0)
    )
    ajouter_message(
        tmp_path,
        nom,
        {"role": "user", "texte": "une idée", "date": "2026-12-02 09:00:01"},
    )
    ajouter_message(
        tmp_path,
        nom,
        {
            "role": "assistant",
            "texte": "Je propose.",
            "json_brut": '{"message": "Je propose."}',
            "date": "2026-12-02 09:00:02",
        },
    )
    ajouter_message(
        tmp_path,
        nom,
        {
            "role": "assistant",
            "texte": "Encore un point.",
            "json_brut": '{"message": "Encore un point.", "questions": ["Le tempo ?"]}',
            "tour_supplementaire": True,
            "api_key": "sk-SECRET-NE-PAS-VOIR",
            "date": "2026-12-02 09:00:03",
        },
    )
    ajouter_message(
        tmp_path,
        nom,
        {
            "role": "user",
            "texte": "la suite",
            "tour_supplementaire": True,
            "api_key": "sk-SECRET-NE-PAS-VOIR",
            "date": "2026-12-02 09:00:04",
        },
    )
    relu = charger_conversation(tmp_path, nom)
    assert "tour_supplementaire" not in relu["messages"][0]
    assert "tour_supplementaire" not in relu["messages"][1]
    assert relu["messages"][2]["tour_supplementaire"] is True
    assert "tour_supplementaire" not in relu["messages"][3]
    brut = (tmp_path / nom).read_text(encoding="utf-8")
    assert "sk-" not in brut
    assert "api_key" not in brut

    ancienne = tmp_path / "2020-01-01_00-00-00.json"
    ancienne.write_text(
        json.dumps(
            {
                "version": 1,
                "fournisseur": "DeepSeek",
                "messages": [{"role": "user", "texte": "ancienne"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    chargee = charger_conversation(tmp_path, ancienne.name)
    assert chargee["messages"][0]["texte"] == "ancienne"
    assert "tour_supplementaire" not in chargee["messages"][0]
