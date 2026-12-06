"""Copie de l'ancien dossier et du coffre. Dossiers temporaires seulement."""

from pathlib import Path

import pytest

from suno_prompt.providers.secrets import SERVICE, SERVICE_ANCIEN, CoffreSysteme
from suno_prompt.storage.chemins import (
    NOM_ANCIEN_DOSSIER,
    NOM_APPLICATION,
    NOM_COPIE_TRAVAIL,
    NOM_MARQUEUR_COFFRE,
    dossier_donnees,
)
from suno_prompt.storage.erreurs import ErreurStockage
from suno_prompt.storage.migration import (
    MESSAGE_COFFRE,
    MESSAGE_COPIE,
    migrer_donnees,
    supprimer_copie_de_travail,
    verifier_arbres,
)

FICHIERS = {
    "reglages.json": b"{pas-du-json",
    "journal.log": b"journal",
    "couts/journal_couts.jsonl": b"cout\n",
    "conversations/a.json": b"conversation",
    "saved_prompts/chanson.json": b"chanson",
    ".env": b"XAI_API_KEY=valeur-fichier\n",
}
CLE = "XAI_API_KEY"
VALEUR = "secret-test"


class CoffreDeuxServices:
    """Deux services en mémoire. Les lectures retiennent le nom, pas pour l'afficher."""

    def __init__(self):
        self.valeurs: dict[tuple[str, str], str] = {}
        self.lectures: list[tuple[str, str]] = []

    def lire(self, service, nom):
        self.lectures.append((service, nom))
        return self.valeurs.get((service, nom))

    def ecrire(self, service, nom, valeur):
        self.valeurs[(service, nom)] = valeur

    def effacer(self, service, nom):
        self.valeurs.pop((service, nom), None)


def _zone(tmp_path, monkeypatch):
    appdata = tmp_path / "appdata"
    appdata.mkdir()
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("SUNO_DATA_DIR", raising=False)
    programme = tmp_path / "programme"
    programme.mkdir()
    return appdata, programme


def _ecrire_ancien(ancien: Path) -> None:
    for relatif, contenu in FICHIERS.items():
        chemin = ancien.joinpath(*relatif.split("/"))
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(contenu)
    (ancien / "saved_structures").mkdir(parents=True, exist_ok=True)


def _octets(racine: Path) -> dict[str, bytes]:
    trouve = {}
    for chemin in racine.rglob("*"):
        if chemin.is_file() and not chemin.is_symlink():
            trouve[chemin.relative_to(racine).as_posix()] = chemin.read_bytes()
    return trouve


def _migrer(programme, appdata, coffre, noms=(CLE,)):
    return migrer_donnees(
        racine=programme,
        appdata=appdata,
        coffre=coffre,
        noms=list(noms),
    )


def test_la_copie_reprend_tout_et_laisse_l_ancien(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    ancien = appdata / NOM_ANCIEN_DOSSIER
    _ecrire_ancien(ancien)
    avant = _octets(ancien)
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR

    assert _migrer(programme, appdata, coffre) is None

    nouveau = appdata / NOM_APPLICATION
    assert _octets(nouveau) == avant
    assert (nouveau / "saved_structures").is_dir()
    assert _octets(ancien) == avant
    assert not (appdata / NOM_COPIE_TRAVAIL).exists()
    assert coffre.valeurs[(SERVICE, CLE)] == VALEUR
    assert coffre.valeurs[(SERVICE_ANCIEN, CLE)] == VALEUR
    marqueur = appdata / NOM_MARQUEUR_COFFRE
    assert marqueur.is_file()
    assert marqueur.read_bytes() == b""
    assert VALEUR.encode() not in marqueur.read_bytes()
    assert dossier_donnees(racine=programme) == nouveau


def test_une_cle_effacee_ne_revient_pas(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    _ecrire_ancien(appdata / NOM_ANCIEN_DOSSIER)
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR
    assert _migrer(programme, appdata, coffre) is None

    coffre.effacer(SERVICE, CLE)
    coffre.lectures.clear()
    assert _migrer(programme, appdata, coffre) is None

    assert (SERVICE, CLE) not in coffre.valeurs
    assert coffre.lectures == []
    assert coffre.valeurs[(SERVICE_ANCIEN, CLE)] == VALEUR


def test_la_cle_deja_presente_n_est_pas_ecrasee(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    _ecrire_ancien(appdata / NOM_ANCIEN_DOSSIER)
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE, CLE)] = "deja-nouvelle"
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR

    assert _migrer(programme, appdata, coffre) is None

    assert coffre.valeurs[(SERVICE, CLE)] == "deja-nouvelle"
    assert (SERVICE_ANCIEN, CLE) not in coffre.lectures


def test_une_copie_ratee_est_recommencee_au_lancement_suivant(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    ancien = appdata / NOM_ANCIEN_DOSSIER
    _ecrire_ancien(ancien)
    avant = _octets(ancien)
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR
    monkeypatch.setattr(
        "suno_prompt.storage.migration.verifier_arbres",
        lambda source, copie: False,
    )

    assert _migrer(programme, appdata, coffre) == MESSAGE_COPIE

    copie = appdata / NOM_COPIE_TRAVAIL
    assert copie.is_dir()
    assert not (appdata / NOM_APPLICATION).exists()
    assert not (appdata / NOM_MARQUEUR_COFFRE).exists()
    assert coffre.lectures == []
    assert _octets(ancien) == avant
    (copie / "intrus.txt").write_bytes(b"intrus")

    monkeypatch.setattr(
        "suno_prompt.storage.migration.verifier_arbres",
        verifier_arbres,
    )
    assert _migrer(programme, appdata, coffre) is None

    nouveau = appdata / NOM_APPLICATION
    assert not copie.exists()
    assert not (nouveau / "intrus.txt").exists()
    assert _octets(nouveau) == avant
    assert _octets(ancien) == avant
    assert coffre.valeurs[(SERVICE, CLE)] == VALEUR
    assert (appdata / NOM_MARQUEUR_COFFRE).is_file()


def test_le_nouveau_dossier_existant_n_est_pas_ecrase(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    ancien = appdata / NOM_ANCIEN_DOSSIER
    nouveau = appdata / NOM_APPLICATION
    _ecrire_ancien(ancien)
    nouveau.mkdir()
    (nouveau / "deja.txt").write_bytes(b"deja")
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR

    assert _migrer(programme, appdata, coffre) is None

    assert (nouveau / "deja.txt").read_bytes() == b"deja"
    assert not (nouveau / "reglages.json").exists()
    assert _octets(ancien)["reglages.json"] == FICHIERS["reglages.json"]
    assert coffre.valeurs[(SERVICE, CLE)] == VALEUR

    coffre.effacer(SERVICE, CLE)
    coffre.lectures.clear()
    (appdata / NOM_COPIE_TRAVAIL).mkdir()
    (appdata / NOM_COPIE_TRAVAIL / "brouillon.txt").write_bytes(b"brouillon")
    assert _migrer(programme, appdata, coffre) is None
    assert not (appdata / NOM_COPIE_TRAVAIL).exists()
    assert (nouveau / "deja.txt").read_bytes() == b"deja"
    assert (SERVICE, CLE) not in coffre.valeurs
    assert coffre.lectures == []


def test_sans_ancien_dossier_rien_n_est_cree(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    coffre = CoffreDeuxServices()
    assert _migrer(programme, appdata, coffre) is None
    assert list(appdata.iterdir()) == []
    assert coffre.lectures == []


def test_le_mode_portable_ne_copie_pas(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    _ecrire_ancien(appdata / NOM_ANCIEN_DOSSIER)
    (programme / "portable.flag").write_text("", encoding="utf-8")
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR
    assert _migrer(programme, appdata, coffre) is None
    assert not (appdata / NOM_APPLICATION).exists()
    assert coffre.lectures == []
    assert dossier_donnees(racine=programme) == programme / "user_data"


def test_un_dossier_force_ne_copie_pas(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    _ecrire_ancien(appdata / NOM_ANCIEN_DOSSIER)
    monkeypatch.setenv("SUNO_DATA_DIR", str(tmp_path / "force"))
    coffre = CoffreDeuxServices()
    assert _migrer(programme, appdata, coffre) is None
    assert not (appdata / NOM_APPLICATION).exists()
    assert coffre.lectures == []


def test_pendant_les_tests_on_ne_touche_pas_appdata_tout_seul(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    ancien = appdata / NOM_ANCIEN_DOSSIER
    ancien.mkdir()
    (ancien / "reglages.json").write_bytes(b"x")
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR
    assert migrer_donnees(racine=programme, coffre=coffre, noms=[CLE]) is None
    assert not (appdata / NOM_APPLICATION).exists()
    assert (ancien / "reglages.json").read_bytes() == b"x"
    assert coffre.lectures == []


def test_la_verification_compare_les_tailles_sans_ouvrir(tmp_path, monkeypatch):
    source = tmp_path / "source"
    copie = tmp_path / "copie"
    source.mkdir()
    copie.mkdir()
    (source / "a.txt").write_bytes(b"abc")
    (copie / "a.txt").write_bytes(b"abc")
    (source / "vide").mkdir()
    (copie / "vide").mkdir()

    def interdit(*args, **kwargs):
        raise AssertionError("le contenu ne doit pas être ouvert")

    monkeypatch.setattr("builtins.open", interdit)
    assert verifier_arbres(source, copie) is True
    monkeypatch.undo()
    (copie / "a.txt").write_bytes(b"ab")
    monkeypatch.setattr("builtins.open", interdit)
    assert verifier_arbres(source, copie) is False


def test_refus_de_supprimer_l_ancien_dossier(tmp_path):
    ancien = tmp_path / NOM_ANCIEN_DOSSIER
    nouveau = tmp_path / NOM_APPLICATION
    ancien.mkdir()
    (ancien / "reglages.json").write_bytes(b"garde")
    with pytest.raises(ErreurStockage):
        supprimer_copie_de_travail(ancien, ancien, nouveau)
    assert (ancien / "reglages.json").read_bytes() == b"garde"

    marqueur = tmp_path / NOM_MARQUEUR_COFFRE
    marqueur.write_bytes(b"")
    with pytest.raises(ErreurStockage):
        supprimer_copie_de_travail(marqueur, ancien, nouveau)
    assert marqueur.is_file()


def test_un_lien_a_la_place_de_la_copie_ne_detruit_pas_l_ancien(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    ancien = appdata / NOM_ANCIEN_DOSSIER
    _ecrire_ancien(ancien)
    copie = appdata / NOM_COPIE_TRAVAIL
    try:
        copie.symlink_to(ancien, target_is_directory=True)
    except OSError:
        pytest.skip("les liens de dossier ne sont pas disponibles")
    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR

    assert _migrer(programme, appdata, coffre) is None

    assert (ancien / "reglages.json").read_bytes() == FICHIERS["reglages.json"]
    nouveau = appdata / NOM_APPLICATION
    assert nouveau.is_dir()
    assert not nouveau.is_symlink()
    assert (nouveau / "reglages.json").read_bytes() == FICHIERS["reglages.json"]
    assert not copie.exists()


def test_le_coffre_du_quotidien_utilise_le_nouveau_service(monkeypatch):
    import keyring

    vus = []

    def get_password(service, nom):
        vus.append((service, nom))
        return None

    monkeypatch.setattr(keyring, "get_password", get_password)
    CoffreSysteme().lire(CLE)
    assert vus == [(SERVICE, CLE)]
    assert SERVICE == "AetherkorPromptStudio"
    assert SERVICE_ANCIEN == "SunoPromptGenerator"


def test_un_echec_du_coffre_ne_montre_pas_la_cle(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    _ecrire_ancien(appdata / NOM_ANCIEN_DOSSIER)

    class CoffreCasse:
        def lire(self, service, nom):
            raise RuntimeError(VALEUR + " ne doit pas sortir")

        def ecrire(self, service, nom, valeur):
            raise AssertionError("ecrire")

    message = _migrer(programme, appdata, CoffreCasse())
    assert message == MESSAGE_COFFRE
    assert VALEUR not in message
    assert (appdata / NOM_APPLICATION / "reglages.json").read_bytes() == FICHIERS["reglages.json"]
    assert not (appdata / NOM_MARQUEUR_COFFRE).exists()

    coffre = CoffreDeuxServices()
    coffre.valeurs[(SERVICE_ANCIEN, CLE)] = VALEUR
    assert _migrer(programme, appdata, coffre) is None
    assert coffre.valeurs[(SERVICE, CLE)] == VALEUR
    assert (appdata / NOM_MARQUEUR_COFFRE).is_file()


def test_dossier_donnees_reste_sur_l_ancien_tant_que_la_copie_n_est_pas_faite(
    tmp_path, monkeypatch
):
    appdata, programme = _zone(tmp_path, monkeypatch)
    ancien = appdata / NOM_ANCIEN_DOSSIER
    ancien.mkdir()
    assert dossier_donnees(racine=programme) == ancien
    nouveau = appdata / NOM_APPLICATION
    nouveau.mkdir()
    assert dossier_donnees(racine=programme) == nouveau


def test_les_noms_du_catalogue_sont_ceux_de_la_copie(tmp_path, monkeypatch):
    appdata, programme = _zone(tmp_path, monkeypatch)
    _ecrire_ancien(appdata / NOM_ANCIEN_DOSSIER)
    coffre = CoffreDeuxServices()
    assert migrer_donnees(racine=programme, appdata=appdata, coffre=coffre) is None
    lus = [nom for service, nom in coffre.lectures if service == SERVICE_ANCIEN]
    assert lus == [
        "DEEPSEEK_API_KEY",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "XAI_API_KEY",
    ]
    assert all(valeur != VALEUR for valeur in coffre.valeurs.values())
