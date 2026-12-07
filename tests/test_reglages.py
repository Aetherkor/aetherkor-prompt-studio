"""Réglages, aperçu et surcharge de prix. Aucune fenêtre, aucun réseau."""

from suno_prompt.core.modeles import Projet, Section
from suno_prompt.providers.client import appliquer_surcharge
from suno_prompt.storage.reglages import Reglages, projet_depuis_donnees, projet_vers_donnees
from suno_prompt.ui.apercu import formater_cout, formater_usage, paquet_suno, texte_apercu
from suno_prompt.ui.theme import COULEUR_ATTENTION, COULEUR_DEPASSEMENT, COULEUR_OK, couleur_compteur

from .fakes import client_pour, projet_valide
from .fakes import FauxTransport


def test_reglages_projet_et_prix(tmp_path):
    projet = projet_valide(styles=["Pop"], tempo_bpm=120, generer_titre=True)
    projet.structure = [Section(nom="Verse", lignes=4)]
    reglages = Reglages(tmp_path)
    reglages.definir_projet(projet, "une ballade")
    reglages.definir_surcharge("xAI", "grok-test", 3.5, 9)
    reglages.definir_theme("clair")
    reglages.enregistrer()

    relu = Reglages(tmp_path)
    charge = relu.charger_projet()
    assert charge is not None
    projet_relu, brief = charge
    assert brief == "une ballade"
    assert projet_relu.theme == "une nuit d'été"
    assert projet_relu.styles == ["Pop"]
    assert projet_relu.structure[0].nom == "Verse"
    assert projet_relu.structure[0].lignes == 4
    assert relu.theme_visuel() == "clair"
    assert relu.surcharge("xAI")["modele"] == "grok-test"
    assert relu.surcharge("DeepSeek") == {}

    client = appliquer_surcharge(client_pour("xAI", FauxTransport()), relu.surcharge("xAI"))
    assert client.config["modele"] == "grok-test"
    assert client.config["prix_prompt"] == 3.5
    assert client.config["store"] is False

    deepseek = client_pour("DeepSeek", FauxTransport())
    prix_catalogue = deepseek.config["prix_prompt"]
    appliquer_surcharge(deepseek, {"modele": "autre", "prix_prompt": "abc", "prix_completion": "xyz"})
    assert deepseek.config["modele"] == "autre"
    assert deepseek.config["prix_prompt"] == prix_catalogue


def test_reglages_corrompus_ne_bloquent_pas(tmp_path):
    chemin = tmp_path / "reglages.json"
    chemin.write_text("{", encoding="utf-8")
    reglages = Reglages(tmp_path)
    assert reglages.theme_visuel() == "sombre"
    assert (tmp_path / "reglages.illisible.json").is_file()
    reglages.definir_theme("clair")
    reglages.enregistrer()
    assert Reglages(tmp_path).theme_visuel() == "clair"


def test_audace_enregistree_et_ancienne_session():
    projet = projet_valide(audace="inventive")
    donnees = projet_vers_donnees(projet, "")
    assert donnees["audace"] == "inventive"
    relu, _brief = projet_depuis_donnees(donnees)
    assert relu.audace == "inventive"

    ancienne = projet_vers_donnees(projet_valide(), "")
    del ancienne["audace"]
    relu, _brief = projet_depuis_donnees(ancienne)
    assert relu.audace == "équilibrée"

    inconnue = projet_vers_donnees(projet_valide(), "")
    inconnue["audace"] = "folle"
    relu, _brief = projet_depuis_donnees(inconnue)
    assert relu.audace == "équilibrée"


def test_une_session_garde_une_ancienne_consigne(tmp_path):
    reglages = Reglages(tmp_path)
    reglages.definir_projet(projet_valide(), "ancienne consigne")
    reglages.enregistrer()

    relu = Reglages(tmp_path)
    projet, brief = relu.charger_projet()
    assert brief == "ancienne consigne"
    assert projet.theme == "une nuit d'été"
    relu.definir_projet(projet, "")
    relu.enregistrer()

    _projet, brief_garde = Reglages(tmp_path).charger_projet()
    assert brief_garde == "ancienne consigne"


def test_donnees_projet_ignore_un_fichier_vide():
    projet, brief = projet_depuis_donnees(None)
    assert isinstance(projet, Projet)
    assert brief == ""
    donnees = projet_vers_donnees(projet_valide(), "")
    assert "cle" not in donnees
    assert "api_key" not in donnees


def test_mots_uses_restent_hors_de_la_chanson(tmp_path):
    from datetime import datetime

    from suno_prompt.core.modeles import ResultatGeneration
    from suno_prompt.storage.prompts import construire_enregistrement

    reglages = Reglages(tmp_path)
    assert reglages.mots_uses() == ""
    reglages.donnees["mots_uses"] = 3
    assert reglages.mots_uses() == ""
    reglages.definir_mots_uses("néon\npluie acide")
    reglages.enregistrer()
    assert Reglages(tmp_path).mots_uses() == "néon\npluie acide"

    donnees = projet_vers_donnees(projet_valide(mots_uses="néon"), "brief")
    assert "mots_uses" not in donnees
    enregistrement = construire_enregistrement(
        projet_valide(mots_uses="néon"),
        ResultatGeneration(
            paroles="la pluie",
            prompt_style="hardstyle",
            theme="pluie",
            style_musical="Hardstyle",
        ),
        "Pluie",
        datetime(2026, 1, 1, 12, 0, 0),
    )
    assert "mots_uses" not in enregistrement
    assert enregistrement["exclude"] == ""
    assert enregistrement["paroles"] == "la pluie"


def test_compteur_et_paquet_suno():
    assert couleur_compteur(10) == COULEUR_OK
    assert couleur_compteur(900) == COULEUR_ATTENTION
    assert couleur_compteur(1001) == COULEUR_DEPASSEMENT
    assert formater_cout(0.0009) == "$0.0009"
    assert formater_cout(None) == "—"
    usage = formater_usage(
        {"prompt_tokens": "x", "completion_tokens": "y", "total_tokens": "z"},
        "abc",
    )
    assert "Jetons : 0" in usage
    assert "—" in usage
    texte = paquet_suno("Nuit", "hardstyle", "[Verse]\nbonjour")
    assert "Titre :" in texte and "Style :" in texte and "Paroles :" in texte
    apercu = texte_apercu(projet_valide(), "style")
    assert "--- Système ---" in apercu
    assert "une nuit d'été" in apercu
