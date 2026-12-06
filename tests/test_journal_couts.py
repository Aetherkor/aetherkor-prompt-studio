"""Journal des coûts, reprise et prévision. Aucun appel payant."""

import json
import time
from datetime import datetime

import pytest

from suno_prompt.core.catalogues import obtenir_fournisseur
from suno_prompt.core.cout import calculer_cout
from suno_prompt.core.estimation import estimer_generation
from suno_prompt.core.modeles import ResultatGeneration, Section
from suno_prompt.providers.erreurs import Annulation, ErreurIA, ErreurTransport
from suno_prompt.providers.generation import generer, proposer_parametres, retoucher_titre
from suno_prompt.storage.bibliotheque import agreger_couts, dupliquer_prompt
from suno_prompt.storage.conversations import ajouter_message, nouvelle_conversation
from suno_prompt.storage.journal_couts import (
    JournalCouts,
    chemin_journal_couts,
    lire_journal_couts,
    reprendre_historique,
)
from suno_prompt.storage.prompts import charger_prompt, lister_prompts, sauvegarder_prompt
from suno_prompt.ui.apercu import formater_cout
from tests.fakes import FauxTransport, client_pour, projet_valide


def _lignes(dossier):
    return lire_journal_couts(dossier)


def _texte(dossier) -> str:
    chemin = chemin_journal_couts(dossier)
    if not chemin.is_file():
        return ""
    return chemin.read_text(encoding="utf-8")


def _client(transport, dossier):
    client = client_pour("DeepSeek", transport)
    client.journal = JournalCouts(dossier)
    return client


def test_une_ligne_par_appel_et_son_type(tmp_path):
    transport = FauxTransport().preparer("dark pop, slow").preparer("[Verse]\nbonjour")
    client = _client(transport, tmp_path)
    resultat = generer(projet_valide(), client)
    assert resultat.paroles == "[Verse]\nbonjour"
    lignes = _lignes(tmp_path)
    assert [ligne["type_appel"] for ligne in lignes] == ["style", "paroles"]
    identifiant = lignes[0]["id_generation"]
    config = obtenir_fournisseur("DeepSeek")
    for ligne in lignes:
        assert ligne["id_generation"] == identifiant
        assert ligne["issue"] == "ok"
        assert ligne["heure_pointe"] == "inconnu"
        assert ligne["fournisseur"] == "DeepSeek"
        assert ligne["source_tarif"] == "catalogue"
        assert ligne["date_tarifs"] == config["tarifs_mis_a_jour"]
        assert ligne["prix_prompt"] == pytest.approx(config["prix_prompt"])
        assert ligne["prix_completion"] == pytest.approx(config["prix_completion"])
        assert ligne["jetons_entree"] == 1000
        assert ligne["jetons_sortie"] == 500
        assert ligne["jetons_raisonnement"] == 0
        assert ligne["cout_usd"] == pytest.approx(
            calculer_cout(config, {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500})
        )
    brut = _texte(tmp_path)
    assert "une nuit d'été" not in brut
    assert "Contexte musical" not in brut
    assert "dark pop, slow" not in brut


def test_une_relance_a_son_propre_type(tmp_path):
    transport = (
        FauxTransport()
        .preparer("voix douce, piano lent")
        .preparer("dark pop, slow")
        .preparer("[Verse]\nbonjour")
    )
    client = _client(transport, tmp_path)
    generer(projet_valide(), client)
    assert [ligne["type_appel"] for ligne in _lignes(tmp_path)] == [
        "style",
        "relance_style_anglais",
        "paroles",
    ]


def test_retouche_titre_et_reglages_ont_leur_type(tmp_path):
    transport = FauxTransport().preparer("Nuit claire").preparer("{}")
    client = _client(transport, tmp_path)
    retoucher_titre(projet_valide(), client, "plus court")
    proposer_parametres(client, "un brief", "un thème")
    assert [ligne["type_appel"] for ligne in _lignes(tmp_path)] == [
        "retouche_titre",
        "proposer_reglages",
    ]


def test_une_erreur_est_notee_et_remontee(tmp_path):
    transport = FauxTransport()
    transport.erreurs = [ErreurTransport(status=500, temporaire=False)]
    client = _client(transport, tmp_path)
    with pytest.raises(ErreurIA):
        generer(projet_valide(), client)
    lignes = _lignes(tmp_path)
    assert len(lignes) == 1
    assert lignes[0]["type_appel"] == "style"
    assert lignes[0]["issue"] == "erreur"
    assert lignes[0]["cout_usd"] is None
    assert lignes[0]["heure_pointe"] == "inconnu"
    assert "une nuit d'été" not in _texte(tmp_path)


def test_une_annulation_est_notee(tmp_path):
    transport = FauxTransport()
    client = _client(transport, tmp_path)
    phrase = "PHRASE-PROMPT-UNIQUE-7781"
    with pytest.raises(Annulation):
        client.completer(
            [{"role": "user", "content": phrase}],
            temperature=0,
            max_tokens=16,
            annule=lambda: True,
            type_appel="style",
        )
    assert transport.requetes == []
    lignes = _lignes(tmp_path)
    assert len(lignes) == 1
    assert lignes[0]["issue"] == "annulé"
    assert lignes[0]["type_appel"] == "style"
    assert phrase not in _texte(tmp_path)


def test_echec_decriture_n_interrompt_pas_la_generation(tmp_path):
    chemin = chemin_journal_couts(tmp_path)
    chemin.parent.mkdir(parents=True)
    chemin.mkdir()
    transport = FauxTransport().preparer("dark pop, slow").preparer("[Verse]\nbonjour")
    client = _client(transport, tmp_path)
    resultat = generer(projet_valide(), client)
    assert resultat.paroles == "[Verse]\nbonjour"
    journal = (tmp_path / "journal.log").read_text(encoding="utf-8")
    assert "écriture impossible" in journal
    assert "sk-" not in journal.lower()


def test_aucune_cle_ni_aucun_prompt_dans_le_journal(tmp_path):
    # Import local : pytest 9 collecte tout nom qui commence par « test ».
    from suno_prompt.providers.client import tester_connexion

    cle = "sk-cle-secrete-ABCDEF"
    journal = JournalCouts(tmp_path)
    transport = FauxTransport().preparer("OK")
    message = tester_connexion("DeepSeek", transport=transport, cle=cle, journal=journal)
    assert "fonctionne" in message
    brut = _texte(tmp_path)
    assert cle not in brut
    assert "sk-" not in brut.lower()
    assert "Réponds uniquement OK" not in brut
    lignes = _lignes(tmp_path)
    assert len(lignes) == 1
    assert lignes[0]["type_appel"] == "test_cle"
    assert lignes[0]["issue"] == "ok"
    assert lignes[0]["heure_pointe"] == "inconnu"
    assert not (tmp_path / "journal.log").exists()


def _attendre(application, predicat, delai=5):
    from PySide6.QtCore import QElapsedTimer

    horloge = QElapsedTimer()
    horloge.start()
    while horloge.elapsed() < delai * 1000:
        application.processEvents()
        if predicat():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _fenetre(qapp, tmp_path, transport):
    from suno_prompt.providers.secrets import CoffreMemoire
    from suno_prompt.ui.fenetre import FenetrePrincipale

    coffre = CoffreMemoire()
    coffre.ecrire("DEEPSEEK_API_KEY", "sk-cle-fenetre-ABCDEF999")
    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=coffre, transport=transport)
    fenetre.show()
    qapp.processEvents()
    return fenetre


def test_la_sauvegarde_ajoute_une_liaison_sans_rewriter(qapp, tmp_path):
    transport = FauxTransport().preparer("dark pop, slow").preparer("[Verse]\nbonjour")
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    fenetre.generer()
    assert _attendre(
        qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text()
    )
    lignes = _lignes(tmp_path)
    assert [ligne["type_appel"] for ligne in lignes] == ["style", "paroles", "liaison"]
    identifiant = lignes[0]["id_generation"]
    assert all(ligne["id_generation"] == identifiant for ligne in lignes)
    assert "fichier" not in lignes[0]
    liaison = lignes[2]
    assert liaison["origine"] == "chanson"
    assert liaison["fichier"].endswith(".json")
    assert (tmp_path / "saved_prompts" / liaison["fichier"]).is_file()
    assert liaison["titre"]
    assert liaison["heure_pointe"] == "inconnu"
    brut = _texte(tmp_path)
    assert "sk-cle-fenetre-ABCDEF999" not in brut
    assert "Contexte musical" not in brut
    assert "dark pop, slow" not in brut
    assert reprendre_historique(tmp_path) == 0
    assert len(_lignes(tmp_path)) == 3
    fenetre.close()
    qapp.processEvents()


def test_la_reprise_ne_cree_pas_de_doublon(tmp_path):
    assert reprendre_historique(tmp_path) == 0
    assert not chemin_journal_couts(tmp_path).exists()
    prompts = tmp_path / "saved_prompts"
    moment = datetime(2024, 3, 2, 1, 0, 0)
    nom = sauvegarder_prompt(
        prompts,
        projet_valide(),
        ResultatGeneration(
            paroles="SECRET-PAROLE-CHANSON",
            prompt_style="SECRET-STYLE-CHANSON",
            cout_usd=0.2,
            usage={"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
            fournisseur="DeepSeek",
            modele="deepseek-chat",
            titre_chanson="Nuit ancienne",
        ),
        "Nuit ancienne",
        moment=moment,
    )
    avant = (prompts / nom).read_bytes()
    conversation, _data = nouvelle_conversation(
        tmp_path / "conversations", "DeepSeek", moment=moment
    )
    ajouter_message(
        tmp_path / "conversations",
        conversation,
        {"role": "user", "texte": "SECRET-TEXTE-USER", "date": "2024-03-02 01:00:01"},
        moment=moment,
    )
    ajouter_message(
        tmp_path / "conversations",
        conversation,
        {
            "role": "assistant",
            "texte": "SECRET-TEXTE-ASSISTANT",
            "json_brut": "SECRET-JSON-ASSISTANT",
            "cout_usd": 0.03,
            "usage": {"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10},
            "date": "2024-05-01 08:00:00",
        },
        moment=moment,
    )
    assert reprendre_historique(tmp_path) == 2
    assert (prompts / nom).read_bytes() == avant
    lignes = _lignes(tmp_path)
    assert [ligne["type_appel"] for ligne in lignes] == ["reprise", "reprise"]
    assert [ligne["origine"] for ligne in lignes] == ["chanson", "assistant"]
    chanson = lignes[0]
    assert chanson["date"] == "2024-03-02 01:00:00"
    assert chanson["fichier"] == nom
    assert chanson["titre"] == "Nuit ancienne"
    assert chanson["cout_usd"] == pytest.approx(0.2)
    assert chanson["jetons_entree"] == 10
    assert chanson["heure_pointe"] == "inconnu"
    assert "etapes" not in chanson
    assert lignes[1]["date"] == "2024-05-01 08:00:00"
    assert lignes[1]["cout_usd"] == pytest.approx(0.03)
    assert lignes[1]["index"] == 1
    brut = _texte(tmp_path)
    assert "SECRET-PAROLE-CHANSON" not in brut
    assert "SECRET-STYLE-CHANSON" not in brut
    assert "SECRET-TEXTE-USER" not in brut
    assert "SECRET-TEXTE-ASSISTANT" not in brut
    assert "SECRET-JSON-ASSISTANT" not in brut
    assert reprendre_historique(tmp_path) == 0
    assert len(_lignes(tmp_path)) == 2


def test_une_copie_ne_compte_pas_deux_fois_et_une_nouvelle_generation_compte(tmp_path):
    prompts = tmp_path / "saved_prompts"
    original = sauvegarder_prompt(
        prompts,
        projet_valide(),
        ResultatGeneration(
            paroles="[Verse]\nbonjour",
            prompt_style="dark pop",
            cout_usd=0.10,
            fournisseur="DeepSeek",
            modele="deepseek-chat",
            titre_chanson="Nuit",
        ),
        "Nuit",
        moment=datetime(2026, 10, 1, 10, 0, 0),
    )
    copie = dupliquer_prompt(prompts, original, moment=datetime(2026, 10, 1, 11, 0, 0))
    data_copie = charger_prompt(prompts, copie)
    assert data_copie["copie_de"] == original
    assert data_copie["cout_usd"] == pytest.approx(0.10)
    assert data_copie["titre"] == "Copie — Nuit"

    entrees, _erreurs = lister_prompts(prompts)
    agregat = agreger_couts(entrees)
    assert agregat["nombre"] == 1
    assert agregat["total"] == pytest.approx(0.10)
    assert reprendre_historique(tmp_path) == 1
    assert _lignes(tmp_path)[0]["fichier"] == original
    assert reprendre_historique(tmp_path) == 0

    nouveau = sauvegarder_prompt(
        prompts,
        projet_valide(),
        ResultatGeneration(
            paroles="[Verse]\nbonjour",
            prompt_style="dark pop",
            cout_usd=0.05,
            fournisseur="DeepSeek",
            modele="deepseek-chat",
            titre_chanson="Nuit reprise",
        ),
        "Nuit reprise",
        moment=datetime(2026, 10, 2, 9, 0, 0),
    )
    assert "copie_de" not in charger_prompt(prompts, nouveau)
    entrees, _erreurs = lister_prompts(prompts)
    assert {nom for nom, _data in entrees} == {original, copie, nouveau}
    agregat = agreger_couts(entrees)
    assert agregat["nombre"] == 2
    assert agregat["total"] == pytest.approx(0.15)
    assert reprendre_historique(tmp_path) == 1
    lignes = _lignes(tmp_path)
    assert [ligne["fichier"] for ligne in lignes if ligne.get("origine") == "chanson"] == [
        original,
        nouveau,
    ]
    assert sum(ligne["cout_usd"] for ligne in lignes) == pytest.approx(0.15)
    assert copie not in _texte(tmp_path)
    assert reprendre_historique(tmp_path) == 0


def test_la_prevision_utilise_les_prix_modifies_et_suit_le_projet(qapp, tmp_path):
    class _Muet:
        def envoyer(self, requete):
            raise AssertionError("aucun appel pendant la prévision")

    fenetre = _fenetre(qapp, tmp_path, _Muet())
    compositeur = fenetre.compositeur
    compositeur.champ_theme.setPlainText("une nuit d'été")
    compositeur.styles.definir(["Hardstyle"])
    qapp.processEvents()
    catalogue = obtenir_fournisseur("DeepSeek")
    attendu = formater_cout(estimer_generation(compositeur.lire_projet(), catalogue))
    assert compositeur.cout_estime.text() == f"Prévision : {attendu}"

    fenetre.reglages.definir_surcharge(
        "DeepSeek",
        "",
        float(catalogue["prix_prompt"]) * 1000,
        float(catalogue["prix_completion"]) * 1000,
    )
    fenetre.parametres.cles_modifiees.emit()
    qapp.processEvents()
    avec_prix = formater_cout(
        estimer_generation(compositeur.lire_projet(), fenetre._config_generation())
    )
    assert avec_prix != attendu
    assert compositeur.cout_estime.text() == f"Prévision : {avec_prix}"

    compositeur.styles.definir(["Hardstyle", "Future Bass"])
    apres_style = formater_cout(
        estimer_generation(compositeur.lire_projet(), fenetre._config_generation())
    )
    assert apres_style != avec_prix
    assert compositeur.cout_estime.text() == f"Prévision : {apres_style}"

    compositeur.structure.definir(
        [Section(nom="Verse"), Section(nom="Chorus"), Section(nom="Bridge")]
    )
    apres_structure = formater_cout(
        estimer_generation(compositeur.lire_projet(), fenetre._config_generation())
    )
    assert apres_structure != apres_style
    assert compositeur.cout_estime.text() == f"Prévision : {apres_structure}"

    projet = compositeur.lire_projet()
    projet.theme = "une nuit d'été " + ("sous la pluie " * 40)
    compositeur.afficher_projet(projet)
    apres_chargement = formater_cout(
        estimer_generation(compositeur.lire_projet(), fenetre._config_generation())
    )
    assert apres_chargement != apres_structure
    assert compositeur.cout_estime.text() == f"Prévision : {apres_chargement}"
    fenetre.close()
    qapp.processEvents()


def test_une_generation_neuve_ne_reprend_pas_le_morceau_affiche(qapp, tmp_path):
    prompts = tmp_path / "saved_prompts"
    nom = sauvegarder_prompt(
        prompts,
        projet_valide(),
        ResultatGeneration(
            paroles="[Verse]\nancien",
            prompt_style="dark pop, slow",
            theme="une nuit d'été",
            style_musical="Hardstyle",
            cout_usd=0.2,
            fournisseur="DeepSeek",
            modele="deepseek-chat",
            titre_chanson="Vieux titre unique",
        ),
        "Vieux titre unique",
        moment=datetime(2024, 1, 2, 8, 0, 0),
    )
    transport = (
        FauxTransport()
        .preparer("dark pop, slow")
        .preparer("dark pop, slow")
        .preparer("[Verse]\nbonjour")
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre._charger_bibliotheque(nom)
    fenetre.lancer_retouche(
        {"cible": "style", "sections": [], "consigne": "plus sombre", "structure": None}
    )
    assert _attendre(
        qapp,
        lambda: any(
            ligne.get("type_appel") == "liaison" and ligne.get("fichier") == nom
            for ligne in _lignes(tmp_path)
        )
        and not fenetre._occupe(),
    )
    retouche = next(ligne for ligne in _lignes(tmp_path) if ligne["type_appel"] == "style")
    assert retouche["id_morceau"] == nom
    assert retouche["titre"] == "Vieux titre unique"

    fenetre.compositeur.generer_titre.setChecked(False)
    fenetre.generer()
    assert _attendre(
        qapp,
        lambda: any(
            ligne.get("type_appel") == "liaison"
            and ligne.get("id_generation") not in ("", retouche["id_generation"])
            for ligne in _lignes(tmp_path)
        )
        and not fenetre._occupe(),
    )
    neuves = [
        ligne
        for ligne in _lignes(tmp_path)
        if ligne["id_generation"] != retouche["id_generation"]
        and ligne["type_appel"] in ("style", "paroles")
    ]
    assert [ligne["type_appel"] for ligne in neuves] == ["style", "paroles"]
    assert all(ligne["id_morceau"] == "" for ligne in neuves)
    assert all(ligne["titre"] == "" for ligne in neuves)
    liaison = next(
        ligne
        for ligne in _lignes(tmp_path)
        if ligne.get("origine") == "chanson"
        and ligne["id_generation"] == neuves[0]["id_generation"]
    )
    assert liaison["fichier"] != nom
    assert liaison["fichier"].endswith(".json")
    fenetre.close()
    qapp.processEvents()


def test_enregistrer_relie_le_journal_qui_a_produit_la_chanson(qapp, tmp_path):
    transport = (
        FauxTransport()
        .preparer("dark pop, slow")
        .preparer("[Verse]\nbonjour")
        .preparer("OK")
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    fenetre.generer()
    assert _attendre(
        qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text()
    )
    id_chanson = _lignes(tmp_path)[0]["id_generation"]
    fenetre.tester_cle("DeepSeek", "", "")
    assert _attendre(qapp, lambda: "fonctionne" in fenetre.parametres.message.text())
    fenetre.enregistrer()
    assert fenetre.compositeur.banniere.text().startswith("Enregistré :")
    lignes = _lignes(tmp_path)
    essais = [ligne for ligne in lignes if ligne["type_appel"] == "test_cle"]
    assert len(essais) == 1
    assert essais[0]["id_generation"] != id_chanson
    liaisons = [
        ligne
        for ligne in lignes
        if ligne.get("type_appel") == "liaison" and ligne.get("origine") == "chanson"
    ]
    assert len(liaisons) == 2
    assert all(ligne["id_generation"] == id_chanson for ligne in liaisons)
    assert all(ligne["fichier"] == fenetre._nom_auto for ligne in liaisons)
    assert "id_generation" not in charger_prompt(tmp_path / "saved_prompts", fenetre._nom_auto)
    fenetre.close()
    qapp.processEvents()


def test_une_liaison_ratee_n_est_pas_comptee_deux_fois(qapp, tmp_path):
    transport = FauxTransport().preparer("dark pop, slow").preparer("[Verse]\nbonjour")
    fenetre = _fenetre(qapp, tmp_path, transport)
    original = fenetre._journal_pour

    def sans_liaison(*args, **kwargs):
        journal = original(*args, **kwargs)
        journal.lier = lambda *_args, **_kwargs: False
        return journal

    fenetre._journal_pour = sans_liaison
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    fenetre.generer()
    assert _attendre(
        qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text()
    )
    lignes = _lignes(tmp_path)
    assert [ligne["type_appel"] for ligne in lignes] == ["style", "paroles"]
    data = charger_prompt(tmp_path / "saved_prompts", fenetre._nom_auto)
    assert data["id_generation"] == lignes[0]["id_generation"]
    assert data["cout_usd"] == pytest.approx(sum(ligne["cout_usd"] for ligne in lignes))
    assert reprendre_historique(tmp_path) == 0
    assert [ligne["type_appel"] for ligne in _lignes(tmp_path)] == ["style", "paroles"]
    fenetre.close()
    qapp.processEvents()
