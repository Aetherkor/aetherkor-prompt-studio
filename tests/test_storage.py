"""Sauvegardes compatibles avec les anciens JSON, import, dossiers de données."""

from datetime import datetime
from pathlib import Path

import json

import pytest

from suno_prompt.core.modeles import Projet, ResultatGeneration, Section
from suno_prompt.providers.generation import generer
from suno_prompt.storage.chemins import dossier_donnees
from suno_prompt.storage.erreurs import ErreurStockage
from suno_prompt.storage.import_legacy import importer_dossier
from suno_prompt.storage.prompts import (
    charger_prompt,
    ecrire_prompt,
    lister_prompts,
    mettre_a_jour_prompt,
    projet_depuis_enregistrement,
    resultat_depuis_enregistrement,
    sauvegarder_manuel,
    sauvegarder_prompt,
)
from suno_prompt.storage.structures import (
    charger_structures,
    enregistrer_structure,
    supprimer_structure,
)
from tests.fakes import FauxTransport, client_pour, projet_valide


def _resultat():
    return ResultatGeneration(
        paroles="[Verse]\nbonjour",
        prompt_style="pop, piano",
        theme="la mer",
        style_musical="Pop, Jazz",
        usage={"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
        cout_usd=0.00123456789,
        fournisseur="OpenAI",
        modele="gpt-4o-mini",
    )


def test_ancien_json_liste_de_noms(tmp_path):
    ancien = {
        "titre": "Vieux",
        "theme": "la mer",
        "style_musical": "Pop, Jazz",
        "voix_types": ["Femme"],
        "voix_timbres": [],
        "instruments": ["Piano"],
        "structure": ["Intro", "Verse"],
        "instrumental": False,
        "tempo_bpm": 90,
        "tempo_min": 80,
        "tempo_max": 100,
        "tonalite": "Do",
        "tonalite_libre": "",
        "mode_musical": "Mineur",
        "signature_rythmique": "4/4",
        "references_artistes": False,
        "enrichir_paroles_style": True,
        "langue": "Français",
        "exclude": "",
        "temperature": 0.7,
        "longueur": "Moyenne",
        "titre_chanson": "",
        "paroles": "[Verse]\nbonjour",
        "prompt_style": "pop, piano",
        "cout_usd": 0.001,
        "usage_tokens": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
        "date": "2024-01-02 03:04:05",
    }
    ecrire_prompt(tmp_path, "20240102_030405_000001.json", ancien)
    projet = projet_depuis_enregistrement(charger_prompt(tmp_path, "20240102_030405_000001.json"))
    assert projet.styles == ["Pop", "Jazz"]
    assert [section.nom for section in projet.structure] == ["Intro", "Verse"]
    assert projet.structure[0].lignes == 0
    assert projet.utiliser_fourchette_tempo is True
    assert projet.langue_personnalisee is False
    assert resultat_depuis_enregistrement(ancien).traduction == ""
    assert projet.fournisseur == "DeepSeek"


def test_fichier_corrompu_ignore(tmp_path):
    moment = datetime(2026, 10, 24, 12, 0, 0, 1)
    sauvegarder_prompt(tmp_path, projet_valide(theme="la mer", styles=["Pop"]), _resultat(), "Auto", moment)
    (tmp_path / "casse.json").write_text("{", encoding="utf-8")
    liste, avertissements = lister_prompts(tmp_path)
    assert len(liste) == 1
    assert any("casse.json" in message for message in avertissements)
    assert charger_prompt(tmp_path, "casse.json") is None


def test_deduplication_renomme_sans_nouveau_fichier(tmp_path):
    moment = datetime(2026, 10, 24, 12, 0, 0, 1)
    projet = projet_valide(theme="la mer", styles=["Pop"])
    resultat = _resultat()
    nom = sauvegarder_prompt(tmp_path, projet, resultat, "Auto", moment)
    data = charger_prompt(tmp_path, nom)
    data["favori"] = True
    ecrire_prompt(tmp_path, nom, data)

    nom_manuel = sauvegarder_manuel(
        tmp_path,
        projet,
        resultat,
        "Mon titre",
        nom,
        resultat.signature(),
        moment=datetime(2026, 10, 24, 18, 0, 0),
    )
    assert nom_manuel == nom
    assert len(list(tmp_path.glob("*.json"))) == 1
    relu = charger_prompt(tmp_path, nom)
    assert relu["titre"] == "Mon titre"
    assert relu["date"] == "2026-10-24 18:00:00"
    assert relu["favori"] is True
    assert relu["paroles"] == resultat.paroles

    projet.instruments = ["Piano"]
    projet.tempo_bpm = 96
    projet.structure = [Section(nom="Bridge", lignes=2)]
    nom_reglages = sauvegarder_manuel(
        tmp_path,
        projet,
        resultat,
        "Mon titre",
        nom,
        resultat.signature(),
        moment=datetime(2026, 10, 24, 18, 2, 0),
    )
    assert nom_reglages == nom
    assert len(list(tmp_path.glob("*.json"))) == 1
    relu = charger_prompt(tmp_path, nom)
    assert relu["instruments"] == ["Piano"]
    assert relu["tempo_bpm"] == 96
    assert relu["structure"][0]["nom"] == "Bridge"
    assert relu["structure"][0]["lignes"] == 2
    assert relu["favori"] is True
    assert relu["tags"] == []
    assert relu["cout_usd"] == pytest.approx(0.00123457)

    resultat.paroles = "autres paroles"
    nom_nouveau = sauvegarder_manuel(
        tmp_path,
        projet,
        resultat,
        "Variante",
        nom,
        ("la mer", "Pop, Jazz", "[Verse]\nbonjour", "pop, piano"),
        moment=datetime(2026, 10, 24, 18, 5, 0),
    )
    assert nom_nouveau != nom
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_une_chanson_avec_brief_se_relit_et_garde_la_cle(tmp_path):
    from suno_prompt.storage.bibliotheque import dupliquer_prompt

    moment = datetime(2026, 10, 24, 12, 0, 0, 1)
    projet = projet_valide(theme="la mer", styles=["Pop"])
    resultat = _resultat()
    nom = sauvegarder_prompt(tmp_path, projet, resultat, "Auto", moment)
    data = charger_prompt(tmp_path, nom)
    data["brief"] = "ancienne consigne libre"
    ecrire_prompt(tmp_path, nom, data)

    relu = projet_depuis_enregistrement(charger_prompt(tmp_path, nom))
    assert relu.theme == "la mer"
    assert relu.brief == ""

    mettre_a_jour_prompt(
        tmp_path,
        nom,
        relu,
        resultat,
        "Auto",
        moment=datetime(2026, 10, 24, 18, 0, 0),
    )
    encore = charger_prompt(tmp_path, nom)
    assert encore["brief"] == "ancienne consigne libre"
    assert encore["theme"] == "la mer"

    copie = dupliquer_prompt(tmp_path, nom, moment=datetime(2026, 10, 24, 19, 0, 0))
    assert charger_prompt(tmp_path, copie)["brief"] == "ancienne consigne libre"


def test_cout_arrondi_a_huit_decimales(tmp_path):
    nom = sauvegarder_prompt(
        tmp_path,
        Projet(theme="la mer", styles=["Pop"]),
        _resultat(),
        "Auto",
        datetime(2026, 1, 1, 0, 0, 0, 1),
    )
    assert charger_prompt(tmp_path, nom)["cout_usd"] == 0.00123457


def test_structures_et_fichier_illisible(tmp_path):
    enregistrer_structure(
        tmp_path,
        "Balade",
        [{"nom": "Solo", "note": "garder"}],
        moment=datetime(2026, 5, 1, 8, 0, 0),
    )
    data, erreurs = charger_structures(tmp_path)
    assert erreurs == []
    assert data["Balade"]["structure"][0]["note"] == "garder"
    assert data["Balade"]["structure"][0]["lignes"] == 0
    assert supprimer_structure(tmp_path, "Balade") is True
    assert charger_structures(tmp_path)[0] == {}

    (tmp_path / "structures.json").write_text("{", encoding="utf-8")
    with pytest.raises(ErreurStockage):
        enregistrer_structure(tmp_path, "Pop", [Section(nom="Intro")])
    assert (tmp_path / "structures.json").read_text(encoding="utf-8") == "{"


def test_import_ancien_dossier(tmp_path):
    source = tmp_path / "ancien"
    (source / "saved_prompts").mkdir(parents=True)
    (source / "saved_structures").mkdir()
    (source / "saved_prompts" / "20200101_000000_000001.json").write_text(
        '{"theme": "mer", "paroles": "a"}', encoding="utf-8"
    )
    (source / "saved_prompts" / "casse.json").write_text("{", encoding="utf-8")
    (source / "saved_structures" / "structures.json").write_text(
        '{"Balade": {"structure": ["Intro"], "date": "2020-01-01 00:00:00"}}',
        encoding="utf-8",
    )
    destination_prompts = tmp_path / "prompts"
    destination_structures = tmp_path / "structures"
    rapport = importer_dossier(source, destination_prompts, destination_structures)
    assert rapport.prompts_copies == 1
    assert rapport.prompts_ignores == 1
    assert rapport.structures_ajoutees == 1
    rapport_bis = importer_dossier(source, destination_prompts, destination_structures)
    assert rapport_bis.prompts_deja_presents == 1
    assert rapport_bis.structures_ajoutees == 0
    assert charger_structures(destination_structures)[0]["Balade"]["structure"] == ["Intro"]


def test_dossiers_de_donnees(tmp_path, monkeypatch):
    monkeypatch.delenv("SUNO_DATA_DIR", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    assert dossier_donnees(racine=tmp_path / "programme") == tmp_path / "appdata" / "AetherkorPromptStudio"

    racine = tmp_path / "portable"
    racine.mkdir()
    (racine / "portable.flag").write_text("", encoding="utf-8")
    assert dossier_donnees(racine=racine) == racine / "user_data"

    monkeypatch.setenv("SUNO_DATA_DIR", str(tmp_path / "force"))
    assert dossier_donnees(racine=racine) == tmp_path / "force"


def test_sans_racine_le_drapeau_portable_est_vu(tmp_path, monkeypatch):
    monkeypatch.delenv("SUNO_DATA_DIR", raising=False)
    monkeypatch.setattr(
        "suno_prompt.storage.chemins.dossier_programme",
        lambda: tmp_path,
    )
    (tmp_path / "portable.flag").write_text("", encoding="utf-8")
    assert dossier_donnees() == tmp_path / "user_data"


def test_fourchette_enregistree_meme_si_le_tempo_est_a_zero(tmp_path):
    projet = projet_valide(tempo_bpm=0, utiliser_fourchette_tempo=True)
    projet.tempo_min = 90
    projet.tempo_max = 110
    nom = sauvegarder_prompt(
        tmp_path,
        projet,
        _resultat(),
        "Auto",
        datetime(2026, 2, 2, 0, 0, 0, 1),
    )
    data = charger_prompt(tmp_path, nom)
    assert data["tempo_bpm"] == 0
    assert data["tempo_min"] == 90
    assert data["tempo_max"] == 110

    projet.utiliser_fourchette_tempo = False
    nom_sans = sauvegarder_prompt(
        tmp_path,
        projet,
        _resultat(),
        "Auto",
        datetime(2026, 2, 2, 0, 0, 1, 1),
    )
    sans = charger_prompt(tmp_path, nom_sans)
    assert sans["tempo_min"] == 0
    assert sans["tempo_max"] == 0


def test_liste_survit_si_la_date_du_fichier_manque(tmp_path, monkeypatch):
    (tmp_path / "a.json").write_text('{"titre": "A"}', encoding="utf-8")
    original = Path.stat

    def stat_casse(self, *args, **kwargs):
        if self.name == "a.json":
            raise FileNotFoundError(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat_casse)
    trouves, avertissements = lister_prompts(tmp_path)
    assert [nom for nom, _data in trouves] == ["a.json"]
    assert avertissements == []


def test_generation_enregistree_se_recharge(tmp_path):
    transport = FauxTransport().preparer("style pop").preparer("[Verse]\nla mer")
    resultat = generer(projet_valide(theme="la mer", styles=["Pop", "Jazz"]), client_pour("OpenAI", transport))
    nom = sauvegarder_prompt(tmp_path, projet_valide(theme="la mer", styles=["Pop", "Jazz"]), resultat, "Auto")
    projet = projet_depuis_enregistrement(charger_prompt(tmp_path, nom))
    assert projet.styles == ["Pop", "Jazz"]
    assert projet_depuis_enregistrement(charger_prompt(tmp_path, nom)).langue == "Français"


def test_ancienne_sauvegarde_sans_interpretation(tmp_path):
    from suno_prompt.storage.reglages import projet_depuis_donnees

    section = {
        "nom": "Verse",
        "lignes": 4,
        "rimes": "ABAB",
        "ambiance": "pluie",
        "intensite": "douce",
        "vocal": "auto",
        "paroles": "auto",
        "voix": ["Femme"],
        "voix_libre": "",
        "note": "garder",
    }
    ancien = {
        "titre": "Vieux",
        "theme": "la mer",
        "style_musical": "Pop, Jazz",
        "voix_types": ["Femme"],
        "voix_timbres": [],
        "instruments": ["Piano"],
        "structure": [section],
        "instrumental": False,
        "tempo_bpm": 90,
        "tempo_min": 0,
        "tempo_max": 0,
        "tonalite": "Do",
        "tonalite_libre": "",
        "mode_musical": "Mineur",
        "signature_rythmique": "4/4",
        "references_artistes": False,
        "enrichir_paroles_style": True,
        "langue": "Français",
        "exclude": "",
        "temperature": 0.7,
        "longueur": "Moyenne",
        "titre_chanson": "",
        "paroles": "[Verse]\nbonjour",
        "prompt_style": "pop, piano",
        "cout_usd": 0.001,
        "usage_tokens": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
        "date": "2024-01-02 03:04:05",
    }
    nom = "20240102_030405_000002.json"
    ecrire_prompt(tmp_path, nom, ancien)
    chemin = tmp_path / nom
    octets = chemin.read_bytes()
    relu = charger_prompt(tmp_path, nom)
    assert relu == ancien
    assert "interpretation" not in relu["structure"][0]
    assert chemin.read_bytes() == octets

    projet = projet_depuis_enregistrement(relu)
    assert projet.theme == ancien["theme"]
    assert projet.styles == ["Pop", "Jazz"]
    assert projet.instruments == ["Piano"]
    assert projet.tempo_bpm == 90
    assert projet.tonalite == "Do"
    assert projet.langue == "Français"
    verse = projet.structure[0]
    assert verse.nom == "Verse"
    assert verse.lignes == 4
    assert verse.rimes == "ABAB"
    assert verse.ambiance == "pluie"
    assert verse.intensite == "douce"
    assert verse.voix == ["Femme"]
    assert verse.interpretation == ""

    session = {"theme": "la mer", "styles": ["Pop"], "structure": [dict(section)]}
    copie = dict(session["structure"][0])
    charge, _brief = projet_depuis_donnees(session)
    assert session["structure"][0] == copie
    assert charge.theme == "la mer"
    assert charge.structure[0].nom == "Verse"
    assert charge.structure[0].lignes == 4
    assert charge.structure[0].interpretation == ""


def test_aller_retour_voix_declarees_et_repliques(tmp_path):
    from suno_prompt.core.modeles import VoixNommee
    from suno_prompt.storage.prompts import projet_depuis_enregistrement
    from suno_prompt.storage.reglages import projet_depuis_donnees, projet_vers_donnees

    repliques = [{"voix": "Santa", "lignes": 2}, {"voix": "Femme", "lignes": 2}]
    projet = Projet(
        theme="une note",
        styles=["Pop"],
        voix=[
            VoixNommee(cle="Santa", nom="Santa", balise="Santa", qui="Homme"),
            VoixNommee(cle="Femme", nom="", qui="Femme"),
        ],
        structure=[
            Section(
                nom="Verse",
                voix=["Homme"],
                voix_citees=["Santa", "Femme"],
                repliques=repliques,
            )
        ],
    )
    donnees = projet_vers_donnees(projet, "brief")
    chemin = tmp_path / "chanson.json"
    chemin.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")
    relu = projet_depuis_enregistrement(json.loads(chemin.read_text(encoding="utf-8")))
    assert [(voix.cle, voix.nom, voix.qui) for voix in relu.voix] == [
        ("Santa", "Santa", "Homme"),
        ("Femme", "", "Femme"),
    ]
    assert relu.structure[0].voix_citees == ["Santa", "Femme"]
    assert relu.structure[0].repliques == repliques
    assert relu.voix_types == ["Homme", "Femme"]
    session, brief = projet_depuis_donnees(donnees)
    assert brief == "brief"
    assert session.structure[0].repliques == repliques
    relu.voix[0].qui = "Femme"
    assert relu.voix[0].cle == "Santa"
    assert relu.structure[0].voix_citees == ["Santa", "Femme"]

    personnage = projet_depuis_enregistrement(
        {
            "theme": "une note",
            "style_musical": "Pop",
            "voix_types": ["Homme", "Femme"],
            "voix": [
                {
                    "cle": "Homme",
                    "nom": "Homme",
                    "qui": "Femme",
                    "facon": [],
                    "timbres": [],
                    "libre": "",
                    "techniques": [],
                    "effets": [],
                    "balise": "",
                    "effectif": "",
                },
                {
                    "cle": "Femme",
                    "nom": "",
                    "qui": "Homme",
                    "facon": [],
                    "timbres": [],
                    "libre": "",
                    "techniques": [],
                    "effets": [],
                    "balise": "",
                    "effectif": "",
                },
            ],
            "structure": [
                {
                    "nom": "Verse",
                    "voix": ["Femme"],
                    "voix_citees": ["Homme"],
                    "repliques": "une voix",
                }
            ],
        }
    )
    assert [voix.cle for voix in personnage.voix] == ["Homme", "Femme"]
    assert personnage.structure[0].voix_citees == ["Homme"]
    personnage.voix[1].qui = "Femme"
    assert personnage.voix[1].cle == "Femme"


def test_interpretation_enregistree_puis_relue(tmp_path):
    from suno_prompt.storage.reglages import projet_depuis_donnees, projet_vers_donnees

    projet = projet_valide(
        structure=[Section(nom="Verse", lignes=4, interpretation="war drums, distant horn")]
    )
    donnees = projet_vers_donnees(projet, "brief")
    assert donnees["structure"][0]["interpretation"] == "war drums, distant horn"
    relu, brief = projet_depuis_donnees(donnees)
    assert brief == "brief"
    assert relu.structure[0].interpretation == "war drums, distant horn"
    assert relu.structure[0].nom == "Verse"
    assert relu.structure[0].lignes == 4

    nom = sauvegarder_prompt(
        tmp_path, projet, _resultat(), "Auto", datetime(2026, 3, 3, 0, 0, 0, 1)
    )
    data = charger_prompt(tmp_path, nom)
    assert data["structure"][0]["interpretation"] == "war drums, distant horn"
    charge = projet_depuis_enregistrement(data)
    assert charge.structure[0].interpretation == "war drums, distant horn"
    assert charge.structure[0].lignes == 4


def test_sauvegarde_avec_versions_ne_contient_pas_de_secret(tmp_path):
    from suno_prompt.core.versions import VersionMorceau, historique_depuis, instantane_projet

    projet = projet_valide()
    projet.api_key = "sk-faux-secret"
    projet.authorization = "Authorization: Bearer sk-faux-secret"
    instantane = instantane_projet(projet)
    assert "api_key" not in instantane
    assert "sk-faux-secret" not in str(instantane)
    assert "Authorization" not in str(instantane)
    version = VersionMorceau(
        date="2026-01-01 00:00:00",
        origine="generation",
        libelle="Génération",
        paroles="[Verse]\nbonjour",
        prompt_style="pop, piano",
        traduction="",
        titre_chanson="",
        projet=instantane,
    ).vers_dict()
    nom = sauvegarder_prompt(
        tmp_path,
        projet,
        _resultat(),
        "Auto",
        datetime(2026, 4, 4, 0, 0, 0, 1),
        versions=[version],
        version_courante=0,
    )
    chemin = tmp_path / nom
    texte = chemin.read_text(encoding="utf-8")
    assert "api_key" not in texte
    assert "Authorization" not in texte
    assert "sk-faux-secret" not in texte
    assert not chemin.with_name(chemin.name + ".tmp").exists()
    data = charger_prompt(tmp_path, nom)
    assert data["paroles"] == "[Verse]\nbonjour"
    assert data["versions"][0]["origine"] == "generation"
    assert data["versions"][0]["paroles"] == "[Verse]\nbonjour"
    assert data["version_courante"] == 0
    assert "api_key" not in data["versions"][0]["projet"]

    ancien = {
        "titre": "Vieux",
        "theme": "la mer",
        "style_musical": "Pop",
        "paroles": "[Verse]\nbonjour",
        "prompt_style": "pop, piano",
        "langue": "Français",
        "date": "2024-01-02 03:04:05",
    }
    ecrire_prompt(tmp_path, "20240102_030405_000099.json", ancien)
    relu = charger_prompt(tmp_path, "20240102_030405_000099.json")
    assert relu == ancien
    assert "versions" not in relu
    historique = historique_depuis(relu.get("versions"))
    assert historique.versions == []
    assert historique.peut_annuler() is False
