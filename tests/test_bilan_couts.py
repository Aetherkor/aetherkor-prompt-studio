"""Onglet Coûts : totaux, filtres, CSV. Journal fictif dans tmp_path."""

import ast
import csv
import json
from datetime import datetime
from io import StringIO
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QFontMetrics

from suno_prompt.core.bilan_couts import copies_du_dossier, ecrire_csv, vue
from suno_prompt.storage.journal_couts import chemin_journal_couts
from tests.test_fenetre import TransportMemoire, _fenetre


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _appel(**extra) -> dict:
    ligne = {
        "date": "2026-11-23 10:00:00",
        "id_generation": "",
        "fournisseur": "DeepSeek",
        "modele": "deepseek-chat",
        "type_appel": "style",
        "jetons_entree": 10,
        "jetons_sortie": 4,
        "jetons_raisonnement": 0,
        "cout_usd": 0.1,
        "heure_pointe": "inconnu",
        "issue": "ok",
        "titre": "Nuit",
        "id_morceau": "nuit.json",
    }
    ligne.update(extra)
    return ligne


def _ecrire(dossier, lignes) -> Path:
    chemin = chemin_journal_couts(dossier)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        "".join(json.dumps(ligne, ensure_ascii=False) + "\n" for ligne in lignes),
        encoding="utf-8",
    )
    return chemin


def _cout(groupe: dict, cle: str) -> float:
    return groupe[cle]["cout"]


def test_totaux_par_jour_semaine_mois_et_tout():
    lundi = datetime(2026, 11, 23)
    dimanche = datetime(2026, 11, 29)
    lundi_suivant = datetime(2026, 11, 30)
    assert lundi.weekday() == 0
    assert dimanche.weekday() == 6
    assert lundi_suivant.weekday() == 0
    lignes = [
        _appel(date="2026-11-23 10:00:00", cout_usd=0.10, id_morceau="a.json"),
        _appel(date="2026-11-25 11:00:00", cout_usd=0.20, type_appel="paroles", id_morceau="a.json"),
        _appel(date="2026-11-29 12:00:00", cout_usd=0.30, type_appel="titre", id_morceau="b.json"),
        _appel(date="2026-11-30 09:00:00", cout_usd=0.40, id_morceau="b.json"),
        _appel(date="2026-10-31 09:00:00", cout_usd=0.50, id_morceau="c.json"),
    ]
    tout = vue(lignes)
    assert tout["total"] == pytest.approx(1.50)
    assert _cout(tout["par_jour"], "2026-11-23") == pytest.approx(0.10)
    assert _cout(tout["par_jour"], "2026-11-29") == pytest.approx(0.30)
    assert _cout(tout["par_semaine"], "2026-11-23") == pytest.approx(0.60)
    assert _cout(tout["par_semaine"], "2026-11-30") == pytest.approx(0.40)
    assert _cout(tout["par_semaine"], "2026-10-26") == pytest.approx(0.50)
    assert _cout(tout["par_mois"], "2026-11") == pytest.approx(1.00)
    assert _cout(tout["par_mois"], "2026-10") == pytest.approx(0.50)

    jour = vue(lignes, periode="jour:2026-11-23")
    assert jour["total"] == pytest.approx(0.10)
    semaine = vue(lignes, periode="semaine:2026-11-23")
    assert semaine["total"] == pytest.approx(0.60)
    assert "2026-11-30" not in semaine["par_jour"]
    assert "2026-11-29" in semaine["par_jour"]
    mois = vue(lignes, periode="mois:2026-11")
    assert mois["total"] == pytest.approx(1.00)
    assert "2026-10" not in mois["par_mois"]


def test_le_rattachement_prefere_la_liaison_puis_id_morceau():
    lignes = [
        _appel(id_generation="g1", id_morceau="autre.json", titre="Autre", cout_usd=1),
        {
            "date": "2026-11-23 10:01:00",
            "id_generation": "g1",
            "type_appel": "liaison",
            "origine": "chanson",
            "fichier": "vraie.json",
            "titre": "Vraie",
            "id_morceau": "vraie.json",
            "issue": "ok",
            "heure_pointe": "inconnu",
        },
        _appel(
            id_generation="g2",
            type_appel="paroles",
            id_morceau="seule.json",
            titre="Seule",
            cout_usd=2,
        ),
        {
            "date": "2026-11-23 10:02:00",
            "id_generation": "g2",
            "type_appel": "liaison",
            "origine": "assistant",
            "fichier": "discussion.json",
            "issue": "ok",
        },
        {
            "date": "2026-11-23 10:03:00",
            "id_generation": "g3",
            "type_appel": "liaison",
            "origine": "chanson",
            "fichier": "liee.json",
            "titre": "Liée",
            "issue": "ok",
        },
        _appel(id_generation="g3", type_appel="titre", id_morceau="", titre="", cout_usd=4),
    ]
    resultat = vue(lignes)
    par_chanson = {bloc["chanson"]: bloc for bloc in resultat["par_chanson"]}
    assert set(par_chanson) == {"vraie.json", "seule.json", "liee.json"}
    assert par_chanson["vraie.json"]["titre"] == "Vraie"
    assert par_chanson["vraie.json"]["cout"] == pytest.approx(1)
    assert par_chanson["seule.json"]["titre"] == "Seule"
    assert par_chanson["liee.json"]["titre"] == "Liée"
    assert par_chanson["liee.json"]["cout"] == pytest.approx(4)
    assert resultat["total"] == pytest.approx(7)
    assert resultat["nombre_chansons"] == 3
    assert all(ligne["type_appel"] != "liaison" for ligne in resultat["detail"])
    assert len(resultat["detail"]) == 3


def test_les_reprises_sont_a_part_et_hors_du_filtre_de_type():
    lignes = [
        _appel(cout_usd=1, type_appel="style"),
        _appel(
            type_appel="reprise",
            reprise=True,
            origine="chanson",
            issue="reprise",
            cout_usd=2,
            date="2026-11-23 12:00:00",
        ),
    ]
    tout = vue(lignes)
    assert tout["total"] == pytest.approx(3)
    assert [bloc["type"] for bloc in tout["par_type"]] == ["style"]
    assert "reprise" not in tout["choix"]["types"]
    assert len(tout["historique"]) == 1
    assert tout["historique"][0]["issue"] == "reprise"
    assert len(tout["detail"]) == 1
    assert tout["detail"][0]["type_appel"] == "style"
    assert tout["historique_total"]["cout"] == pytest.approx(2)
    assert tout["statuts"]["ok"]["cout"] == pytest.approx(1)

    filtre = vue(lignes, type_appel="style")
    assert filtre["total"] == pytest.approx(3)
    assert filtre["historique"] == []
    assert [bloc["type"] for bloc in filtre["par_type"]] == ["style"]
    assert filtre["detail"][0]["type_appel"] == "style"
    assert filtre["historique_total"]["nombre"] == 1


def test_les_statuts_ok_erreur_et_annule_sont_separes():
    lignes = [
        _appel(cout_usd=1.0, issue="ok"),
        _appel(cout_usd=0.5, issue="ok", date="2026-11-23 11:00:00"),
        _appel(cout_usd=None, issue="erreur", date="2026-11-23 12:00:00"),
        _appel(cout_usd=None, issue="annulé", date="2026-11-23 13:00:00"),
    ]
    resultat = vue(lignes)
    assert resultat["statuts"]["ok"]["nombre"] == 2
    assert resultat["statuts"]["ok"]["cout"] == pytest.approx(1.5)
    assert resultat["statuts"]["erreur"]["nombre"] == 1
    assert resultat["statuts"]["erreur"]["cout"] == pytest.approx(0)
    assert resultat["statuts"]["erreur"]["chiffre"] is False
    assert resultat["statuts"]["annulé"]["nombre"] == 1
    assert resultat["statuts"]["annulé"]["cout"] == pytest.approx(0)
    assert resultat["statuts"]["annulé"]["chiffre"] is False
    assert resultat["total"] == pytest.approx(1.5)
    assert sum(resultat["statuts"][nom]["nombre"] for nom in ("ok", "erreur", "annulé")) == 4


def test_la_part_de_l_assistant_ignore_le_filtre_de_type():
    lignes = [
        _appel(type_appel="assistant", cout_usd=0.4, id_morceau="", titre=""),
        _appel(type_appel="style", cout_usd=1),
        _appel(
            type_appel="reprise",
            reprise=True,
            origine="assistant",
            issue="reprise",
            cout_usd=0.6,
            id_morceau="",
            titre="",
        ),
        _appel(
            type_appel="reprise",
            reprise=True,
            origine="chanson",
            issue="reprise",
            cout_usd=2,
        ),
    ]
    tout = vue(lignes)
    assert tout["assistant"]["nombre"] == 2
    assert tout["assistant"]["cout"] == pytest.approx(1.0)
    assert tout["total"] == pytest.approx(4.0)
    assert tout["nombre_chansons"] == 1

    filtre = vue(lignes, type_appel="style")
    assert filtre["assistant"]["cout"] == pytest.approx(1.0)
    assert filtre["assistant"]["nombre"] == 2
    assert filtre["total"] == pytest.approx(4.0)
    assert [bloc["type"] for bloc in filtre["par_type"]] == ["style"]


def test_les_filtres_periode_fournisseur_type_et_chanson():
    lignes = [
        _appel(date="2026-11-23 10:00:00", fournisseur="DeepSeek", type_appel="style", id_morceau="a.json", cout_usd=1),
        _appel(date="2026-11-23 11:00:00", fournisseur="OpenAI", type_appel="paroles", id_morceau="a.json", cout_usd=2),
        _appel(date="2026-11-30 10:00:00", fournisseur="DeepSeek", type_appel="style", id_morceau="b.json", cout_usd=4),
        _appel(date="2026-11-23 12:00:00", fournisseur="DeepSeek", type_appel="titre", id_morceau="b.json", cout_usd=8),
    ]
    periode = vue(lignes, periode="jour:2026-11-23")
    assert periode["total"] == pytest.approx(11)
    assert {ligne["cout"] for ligne in periode["detail"]} == {1, 2, 8}

    fournisseur = vue(lignes, fournisseur="OpenAI")
    assert [ligne["fournisseur"] for ligne in fournisseur["detail"]] == ["OpenAI"]
    assert fournisseur["total"] == pytest.approx(2)

    type_appel = vue(lignes, type_appel="titre")
    assert [ligne["type_appel"] for ligne in type_appel["detail"]] == ["titre"]
    assert type_appel["par_type"][0]["type"] == "titre"

    chanson = vue(lignes, chanson="b.json")
    assert chanson["nombre_chansons"] == 1
    assert {ligne["chanson"] for ligne in chanson["detail"]} == {"b.json"}
    assert chanson["total"] == pytest.approx(12)

    combine = vue(
        lignes,
        periode="jour:2026-11-23",
        fournisseur="DeepSeek",
        type_appel="style",
        chanson="a.json",
    )
    assert len(combine["detail"]) == 1
    assert combine["detail"][0]["cout"] == pytest.approx(1)
    assert combine["total"] == pytest.approx(1)


def test_le_csv_utilise_point_virgule_virgule_et_bom(tmp_path):
    lignes = [
        _appel(cout_usd=1.25, titre="Nuit; claire", id_morceau="nuit.json"),
        _appel(cout_usd=0.00001, date="2026-11-23 11:00:00", type_appel="paroles"),
        _appel(cout_usd=None, issue="erreur", date="2026-11-23 12:00:00", type_appel="titre"),
        _appel(
            type_appel="reprise",
            reprise=True,
            origine="chanson",
            issue="reprise",
            cout_usd=0.5,
            date="2026-11-23 13:00:00",
        ),
    ]
    resultat = vue(lignes)
    assert all(ligne["heure_pointe"] == "inconnu" for ligne in resultat["detail"] + resultat["historique"])
    chemin = tmp_path / "bilan.csv"
    ecrire_csv(chemin, resultat)
    brut = chemin.read_bytes()
    assert brut.startswith(b"\xef\xbb\xbf")
    assert b"$" not in brut
    assert not (tmp_path / "couts" / "journal_couts.jsonl").exists()
    texte = brut.decode("utf-8-sig")
    assert ";" in texte
    rangees = list(csv.reader(StringIO(texte), delimiter=";"))
    assert rangees[0][0] == "Date"
    assert rangees[0][7] == "Coût USD"
    assert rangees[0][-1] == "Historique"
    assert rangees[1][5] == "Nuit; claire"
    assert rangees[1][7] == "1,2500"
    assert rangees[1][-1] == ""
    assert rangees[2][7] == "0,00001000"
    assert rangees[3][7] == ""
    assert rangees[3][6] == "erreur"
    assert rangees[4][-1] == "oui"
    assert rangees[4][3] == "reprise"

    sans_historique = vue(lignes, type_appel="style")
    ecrire_csv(tmp_path / "filtre.csv", sans_historique)
    filtre = list(csv.reader((tmp_path / "filtre.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert all(ligne[-1] != "oui" for ligne in filtre[1:])
    assert chemin_journal_couts(tmp_path).exists() is False


def test_le_nombre_de_chansons_ignore_les_copies(tmp_path):
    assert copies_du_dossier(tmp_path) == set()
    assert not (tmp_path / "saved_prompts").exists()
    prompts = tmp_path / "saved_prompts"
    prompts.mkdir()
    (prompts / "a.json").write_text("{}", encoding="utf-8")
    (prompts / "copie.json").write_text(json.dumps({"copie_de": "a.json"}), encoding="utf-8")
    copies = copies_du_dossier(tmp_path)
    assert copies == {"copie.json"}
    lignes = [
        _appel(id_morceau="a.json", cout_usd=0.10, titre="Nuit"),
        _appel(id_morceau="copie.json", cout_usd=0.10, titre="Copie", date="2026-11-23 11:00:00"),
        _appel(id_morceau="", titre="", cout_usd=0.05, date="2026-11-23 12:00:00"),
    ]
    resultat = vue(lignes, copies=copies)
    assert resultat["nombre_chansons"] == 1
    assert resultat["total"] == pytest.approx(0.25)
    assert resultat["nombre_copies"] == 1
    sans = {bloc["chanson"] for bloc in resultat["par_chanson"] if not bloc["copie"] and bloc["chanson"]}
    assert sans == {"a.json"}


def test_estimation_n_importe_plus_providers_generation():
    chemin = Path(__file__).resolve().parents[1] / "src" / "suno_prompt" / "core" / "estimation.py"
    source = chemin.read_text(encoding="utf-8")
    assert "providers" not in source
    arbre = ast.parse(source)
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            assert all("providers" not in alias.name for alias in noeud.names)
        if isinstance(noeud, ast.ImportFrom):
            assert "providers" not in (noeud.module or "")
    from suno_prompt.core.estimation import (
        MAX_TOKENS_STYLE,
        MAX_TOKENS_TITRE,
        appels_estimes_retouche,
    )
    from suno_prompt.providers.generation import (
        MAX_TOKENS_STYLE as style_generation,
        MAX_TOKENS_TITRE as titre_generation,
        appels_estimes_retouche as estime_generation,
    )

    assert MAX_TOKENS_STYLE == style_generation == 450
    assert MAX_TOKENS_TITRE == titre_generation == 64
    assert appels_estimes_retouche is estime_generation


def test_le_decoupage_de_retouche_vient_d_estimation():
    from suno_prompt.core import estimation
    from suno_prompt.providers import generation

    assert generation._sections_proposees is estimation._sections_proposees
    assert generation._plan_sections is estimation._plan_sections
    assert generation._tout_le_morceau is estimation._tout_le_morceau


def test_l_onglet_couts_se_rafraichit_sans_ecrire_le_journal(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    prompts = tmp_path / "saved_prompts"
    prompts.mkdir(exist_ok=True)
    (prompts / "copie.json").write_text(json.dumps({"copie_de": "nuit.json"}), encoding="utf-8")
    lignes = [
        _appel(cout_usd=0.10),
        _appel(id_morceau="copie.json", titre="Copie", cout_usd=0.10, date="2026-11-23 11:00:00"),
        _appel(
            type_appel="reprise",
            reprise=True,
            origine="chanson",
            issue="reprise",
            cout_usd=0.20,
            date="2026-11-23 12:00:00",
        ),
    ]
    chemin = _ecrire(tmp_path, lignes)
    avant = chemin.read_bytes()
    fenetre.onglets.setCurrentWidget(fenetre.couts)
    qapp.processEvents()
    page = fenetre.couts
    assert [fenetre.onglets.tabText(i) for i in range(fenetre.onglets.count())] == [
        "Compositeur",
        "Bibliothèque",
        "Coûts",
        "Paramètres",
    ]
    assert page.detail.topLevelItemCount() == 2
    assert page.historique.topLevelItemCount() == 1
    assert page.historique.isVisible()
    assert "1 chanson" in page.totaux.text()
    assert "les copies ne sont pas recomptées" in page.totaux.text()
    assert "Assistant :" in page.assistant.text()
    assert "Historique :" in page.statuts.text()
    assert page._vue["total"] == pytest.approx(0.40)
    assert page.detail.topLevelItem(0).text(11) == "inconnu"

    page.exporter_csv(tmp_path / "bilan.csv")
    assert chemin.read_bytes() == avant
    assert (tmp_path / "bilan.csv").read_bytes().startswith(b"\xef\xbb\xbf")

    index = page.type_appel.findData("style")
    assert index >= 0
    assert page.type_appel.findData("reprise") < 0
    page.type_appel.setCurrentIndex(index)
    qapp.processEvents()
    assert page.historique.isHidden()
    assert page._vue["total"] == pytest.approx(0.40)
    assert page._vue["historique"] == []
    page.exporter_csv(tmp_path / "filtre.csv")
    assert chemin.read_bytes() == avant

    lignes.append(_appel(type_appel="paroles", cout_usd=0.05, date="2026-11-23 14:00:00"))
    _ecrire(tmp_path, lignes)
    ecrit = chemin.read_bytes()
    fenetre.onglets.setCurrentWidget(fenetre.compositeur)
    qapp.processEvents()
    fenetre.onglets.setCurrentWidget(fenetre.couts)
    qapp.processEvents()
    page.type_appel.setCurrentIndex(0)
    qapp.processEvents()
    assert page.detail.topLevelItemCount() == 3
    assert chemin.read_bytes() == ecrit
    fenetre.close()
    qapp.processEvents()


def test_l_onglet_couts_reste_lisible_en_1280_par_720(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    _ecrire(
        tmp_path,
        [
            _appel(cout_usd=0.10),
            _appel(type_appel="paroles", cout_usd=0.20, date="2026-11-25 10:00:00"),
            _appel(
                type_appel="reprise",
                reprise=True,
                origine="chanson",
                issue="reprise",
                cout_usd=0.30,
                date="2026-11-29 10:00:00",
            ),
        ],
    )
    fenetre.resize(1280, 720)
    fenetre.onglets.setCurrentWidget(fenetre.couts)
    qapp.processEvents()
    qapp.processEvents()
    page = fenetre.couts
    assert fenetre.width() == 1280
    assert fenetre.height() == 720
    for widget in (
        page.totaux,
        page.statuts,
        page.assistant,
        page.periodes,
        page.repartitions,
        page.libelle_periode,
        page.libelle_fournisseur,
        page.libelle_type,
        page.libelle_chanson,
        page.periode,
        page.fournisseur,
        page.type_appel,
        page.chanson,
        page.bouton_exporter,
        page.libelle_detail,
        page.detail,
        page.titre_historique,
        page.historique,
    ):
        assert _dans_la_fenetre(widget, fenetre), widget
    for libelle in (
        page.libelle_periode,
        page.libelle_fournisseur,
        page.libelle_type,
        page.libelle_chanson,
        page.bouton_exporter,
        page.libelle_detail,
        page.titre_historique,
    ):
        assert libelle.width() >= QFontMetrics(libelle.font()).horizontalAdvance(libelle.text())
    for libelle in page._libelles:
        assert libelle.height() + 2 >= libelle.heightForWidth(libelle.width())
    assert "Jours :" in page.periodes.text()
    assert "Semaines :" in page.periodes.text()
    assert "Mois :" in page.periodes.text()
    assert page.detail.topLevelItemCount() == 2
    assert page.historique.topLevelItemCount() == 1
    assert page.detail.height() >= 80
    entete = page.detail.header()
    for colonne in range(page.detail.columnCount()):
        texte = page.detail.headerItem().text(colonne)
        largeur = QFontMetrics(entete.font()).horizontalAdvance(texte)
        assert entete.sectionSize(colonne) >= largeur
    barre = fenetre.onglets.tabBar()
    for titre in ("Bibliothèque", "Coûts", "Paramètres"):
        index = next(i for i in range(fenetre.onglets.count()) if fenetre.onglets.tabText(i) == titre)
        assert barre.tabRect(index).width() >= QFontMetrics(barre.font()).horizontalAdvance(titre)
    fenetre.close()
    qapp.processEvents()


def test_l_onglet_couts_reste_lisible_avec_un_gros_journal(qapp, tmp_path):
    titre_long = "Nuit très longue " * 6
    lignes = []
    for indice in range(100):
        lignes.append(
            _appel(
                type_appel="reprise",
                reprise=True,
                origine="chanson",
                issue="reprise",
                cout_usd=round(0.01 * ((indice % 17) + 1), 4),
                date=f"2026-{(indice % 6) + 1:02d}-{(indice % 27) + 1:02d} 10:00:00",
                id_morceau=f"chanson-{indice:03d}.json",
                titre=titre_long + str(indice),
                id_generation="",
            )
        )
    lignes.append(_appel(cout_usd=0.0374, titre="Petite", date="2026-11-23 15:00:00", id_morceau="petite.json"))
    _ecrire(tmp_path, lignes)
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    fenetre.resize(1280, 720)
    fenetre.onglets.setCurrentWidget(fenetre.couts)
    qapp.processEvents()
    qapp.processEvents()
    page = fenetre.couts

    visibles = (
        page.totaux,
        page.chiffre_mois,
        page.chiffre_semaine,
        page.chiffre_aujourdhui,
        page.assistant,
        page.statuts,
        page.periode,
        page.fournisseur,
        page.type_appel,
        page.chanson,
        page.bouton_exporter,
        page.table_periodes,
        page.table_fournisseurs,
        page.table_chansons,
        page.detail,
        page.historique,
    )
    for widget in visibles:
        assert _dans_la_fenetre(widget, fenetre), widget
    boites = [_boite(widget, fenetre) for widget in visibles]
    for gauche in range(len(boites)):
        for droite in range(gauche + 1, len(boites)):
            assert not boites[gauche].intersects(boites[droite]), (visibles[gauche], visibles[droite])
    assert _boite(page.assistant, fenetre).bottom() <= _boite(page.bouton_exporter, fenetre).top()
    assert _boite(page.bouton_exporter, fenetre).bottom() <= _boite(page.detail, fenetre).top()
    assert _boite(page.detail, fenetre).bottom() <= _boite(page.historique, fenetre).top()
    assert page.detail.height() >= 80
    assert page.historique.height() >= 60
    assert page.periodes.height() <= 64
    assert page.repartitions.height() <= 64
    assert page.statuts.height() <= 64
    assert len(page.periodes.text()) < 80
    assert len(page.repartitions.text()) < 40
    assert "chanson" in page.totaux.text()
    assert page.table_chansons.topLevelItemCount() >= 100
    assert page.historique.topLevelItemCount() >= 100
    assert page.historique.verticalScrollBar().maximum() > 0
    assert page.table_chansons.verticalScrollBar().maximum() > 0

    montant = None
    for index in range(page.detail.topLevelItemCount()):
        ligne = page.detail.topLevelItem(index)
        if ligne.text(7) == "0,0374 $":
            montant = ligne
            break
    assert montant is not None
    assert montant.text(0) == "23/11/2026 15:00"
    assert montant.text(11) == "inconnu"

    morceau = None
    for index in range(page.table_chansons.topLevelItemCount()):
        candidat = page.table_chansons.topLevelItem(index)
        if candidat.toolTip(0).startswith(titre_long):
            morceau = candidat
            break
    assert morceau is not None
    assert morceau.toolTip(0) == morceau.text(0)
    assert page.table_chansons.columnWidth(0) + 12 < QFontMetrics(
        page.table_chansons.font()
    ).horizontalAdvance(morceau.text(0))

    page.table_chansons.sortByColumn(1, Qt.SortOrder.DescendingOrder)
    premier = page.table_chansons.topLevelItem(0)
    suivant = page.table_chansons.topLevelItem(1)
    assert float(premier.data(1, Qt.ItemDataRole.UserRole)) >= float(suivant.data(1, Qt.ItemDataRole.UserRole))
    fichier = premier.data(0, Qt.ItemDataRole.UserRole + 1)
    page.table_chansons.itemClicked.emit(premier, 0)
    qapp.processEvents()
    assert page.chanson.currentData() == fichier
    assert page.historique.topLevelItemCount() >= 1
    for index in range(page.historique.topLevelItemCount()):
        assert page.historique.topLevelItem(index).toolTip(4) == fichier
    for index in range(page.detail.topLevelItemCount()):
        assert page.detail.topLevelItem(index).toolTip(4) == fichier
    assert _dans_la_fenetre(page.bouton_exporter, fenetre)
    assert _dans_la_fenetre(page.detail, fenetre)
    assert not _boite(page.bouton_exporter, fenetre).intersects(_boite(page.detail, fenetre))
    fenetre.close()
    qapp.processEvents()


def test_l_infobulle_distingue_deux_chansons_au_meme_titre(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    prompts = tmp_path / "saved_prompts"
    prompts.mkdir(exist_ok=True)
    (prompts / "copie.json").write_text(json.dumps({"copie_de": "alpha.json"}), encoding="utf-8")
    _ecrire(
        tmp_path,
        [
            _appel(id_morceau="alpha.json", titre="Même nuit", cout_usd=0.10),
            _appel(id_morceau="beta.json", titre="Même nuit", cout_usd=0.20, date="2026-11-23 11:00:00"),
            _appel(id_morceau="copie.json", titre="Même nuit", cout_usd=0.30, date="2026-11-23 12:00:00"),
            _appel(id_morceau="", titre="", cout_usd=0.40, date="2026-11-23 13:00:00"),
        ],
    )
    fenetre.onglets.setCurrentWidget(fenetre.couts)
    qapp.processEvents()
    page = fenetre.couts

    trouves = {}
    for index in range(page.table_chansons.topLevelItemCount()):
        item = page.table_chansons.topLevelItem(index)
        trouves[item.data(0, Qt.ItemDataRole.UserRole + 1)] = item
    assert set(trouves) == {"alpha.json", "beta.json", "copie.json", ""}
    for fichier in ("alpha.json", "beta.json", "copie.json"):
        item = trouves[fichier]
        assert item.toolTip(0) == item.text(0)
        assert item.toolTip(0).startswith("Même nuit")
        assert fichier in item.toolTip(0)
    assert trouves["alpha.json"].toolTip(0) != trouves["beta.json"].toolTip(0)
    assert trouves[""].text(0) == "Sans chanson"
    assert "alpha.json" not in trouves[""].toolTip(0)

    assert "2 chansons" in page.totaux.text()
    assert "les copies ne sont pas recomptées" in page.totaux.text()
    assert "Chansons : 2" in page.repartitions.text()
    assert "4 au tableau" in page.repartitions.text()
    assert len(page.repartitions.text()) < 40

    for fichier in ("alpha.json", "beta.json", "copie.json"):
        index = page.chanson.findData(fichier)
        assert index >= 0
        info = page.chanson.itemData(index, Qt.ItemDataRole.ToolTipRole)
        assert isinstance(info, str)
        assert info.startswith("Même nuit")
        assert fichier in info
    fenetre.close()
    qapp.processEvents()


def _boite(widget, fenetre) -> QRect:
    coin = widget.mapTo(fenetre, QPoint(0, 0))
    return QRect(coin.x(), coin.y(), widget.width(), widget.height())


def _dans_la_fenetre(widget, fenetre) -> bool:
    if not widget.isVisible() or widget.width() < 8 or widget.height() < 8:
        return False
    coin = widget.mapTo(fenetre, QPoint(0, 0))
    if coin.x() < -1 or coin.y() < -1:
        return False
    return coin.x() + widget.width() <= fenetre.width() + 2 and coin.y() + widget.height() <= fenetre.height() + 2
