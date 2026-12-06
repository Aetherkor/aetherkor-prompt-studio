"""Bibliothèque, export, totaux et journal. Aucun appel réseau, aucune boîte de dialogue."""

import json
from datetime import datetime

import pytest

from suno_prompt.core.modeles import ResultatGeneration
from suno_prompt.providers.secrets import CoffreMemoire
from suno_prompt.storage.bibliotheque import (
    agreger_couts,
    dupliquer_prompt,
    filtrer_prompts,
    formater_export,
    mettre_a_jour_prompt,
    nom_export,
    trier_prompts,
)
from suno_prompt.storage.erreurs import ErreurStockage
from suno_prompt.storage.journal import effacer_journal, journaliser, lire_journal
from suno_prompt.storage.prompts import charger_prompt, ecrire_prompt, sauvegarder_prompt, supprimer_prompt
from tests.fakes import projet_valide


def _entrees():
    return [
        ("a.json", {
            "titre": "Nuit",
            "titre_chanson": "Nuit d'été",
            "theme": "la plage",
            "paroles": "bonjour la mer",
            "prompt_style": "hardstyle night",
            "style_musical": "Hardstyle",
            "langue": "Français",
            "fournisseur": "DeepSeek",
            "favori": True,
            "tags": ["été"],
            "date": "2026-10-01 10:00:00",
            "cout_usd": 0.2,
            "traduction": "",
        }),
        ("b.json", {
            "titre": "Jour",
            "theme": "la ville",
            "paroles": "hello ocean",
            "prompt_style": "pop day",
            "style_musical": "Pop",
            "langue": "Anglais",
            "fournisseur": "OpenAI",
            "favori": False,
            "date": "2025-01-01 00:00:00",
            "cout_usd": "illisible",
        }),
        ("c.json", {
            "titre": "Sans date",
            "paroles": "plage secrète",
            "langue": "Français",
            "fournisseur": "DeepSeek",
            "favori": False,
        }),
        ("mauvais", "pas un objet"),
    ]


def test_filtres_tri_et_totaux():
    maintenant = datetime(2026, 10, 24, 12, 0, 0)
    entrees = _entrees()
    trouves = filtrer_prompts(entrees, texte="PLAGE", maintenant=maintenant)
    assert [nom for nom, _data in trouves] == ["a.json", "c.json"]
    favoris = filtrer_prompts(entrees, favoris=True, maintenant=maintenant)
    assert [nom for nom, _data in favoris] == ["a.json"]
    mois = filtrer_prompts(entrees, periode="mois", maintenant=maintenant)
    assert [nom for nom, _data in mois] == ["a.json"]
    annee = filtrer_prompts(entrees, periode="annee", maintenant=maintenant)
    assert [nom for nom, _data in annee] == ["a.json"]
    anglais = filtrer_prompts(entrees, langue="Anglais", fournisseur="OpenAI", maintenant=maintenant)
    assert [nom for nom, _data in anglais] == ["b.json"]

    par_cout = [nom for nom, _data in trier_prompts(entrees[:3], "cout")]
    assert par_cout[0] == "a.json"
    assert [nom for nom, _data in trier_prompts(entrees[:2], "titre")] == ["b.json", "a.json"]
    assert [nom for nom, _data in trier_prompts(entrees[:2], "ancien")] == ["b.json", "a.json"]

    agregat = agreger_couts(entrees)
    assert agregat["nombre"] == 3
    assert agregat["total"] == pytest.approx(0.2)
    assert agregat["mois"]["2026-10"]["nombre"] == 1
    assert agregat["mois"]["2026-10"]["total"] == pytest.approx(0.2)
    assert agregat["mois"]["date inconnue"]["nombre"] == 1


def test_export_et_nom_de_fichier():
    data = _entrees()[0][1]
    texte = formater_export(data)
    assert "Titre :\nNuit d'été" in texte
    assert "Style :\nhardstyle night" in texte
    assert "Paroles :\nbonjour la mer" in texte
    assert "Traduction" not in texte
    assert "Hardstyle" not in texte

    md = formater_export({**data, "traduction": "hello"}, markdown=True)
    assert md.startswith("# Nuit d'été\n")
    assert "## Style" in md
    assert "## Paroles" in md
    assert "## Traduction" in md
    assert "hello" in md

    assert nom_export({"titre": "sauve", "titre_chanson": 'Chanson <nuit>'}, ".md") == "Chanson nuit.md"
    assert nom_export({}, ".txt") == "chanson.txt"
    assert nom_export({"titre": "fin. "}, ".txt") == "fin.txt"
    assert nom_export({"titre": "CON"}, ".txt") == "chanson.txt"
    assert nom_export({"titre": "NUL.txt"}, ".md") == "chanson.md"
    assert nom_export({"titre": "Concert"}, ".txt") == "Concert.txt"


def test_mise_a_jour_conserve_les_champs_inconnus_et_la_copie(tmp_path):
    moment = datetime(2026, 10, 24, 8, 0, 0)
    nom = sauvegarder_prompt(
        tmp_path,
        projet_valide(),
        ResultatGeneration(
            paroles="[Verse]\nbonjour",
            prompt_style="hardstyle night",
            theme="une nuit d'été",
            style_musical="Hardstyle",
            cout_usd=0.01,
            fournisseur="DeepSeek",
            modele="deepseek-chat",
            titre_chanson="Nuit",
        ),
        "Ma nuit",
        moment=moment,
    )
    original = charger_prompt(tmp_path, nom)
    original["note_perso"] = "ne pas perdre"
    original["favori"] = True
    original["tags"] = ["été"]
    ecrire_prompt(tmp_path, nom, original)

    quand = datetime(2026, 10, 24, 9, 30, 0)
    maj = mettre_a_jour_prompt(
        tmp_path,
        nom,
        {"paroles": "[Verse]\nchangé", "theme": "piraté", "note_perso": "ignoré", "tags": "été, nuit, été"},
        moment=quand,
    )
    assert maj["paroles"] == "[Verse]\nchangé"
    assert maj["theme"] == "une nuit d'été"
    assert maj["note_perso"] == "ne pas perdre"
    assert maj["tags"] == ["été", "nuit"]
    assert maj["date"] == "2026-10-24 09:30:00"
    assert maj["favori"] is True

    copie = dupliquer_prompt(tmp_path, nom, moment=quand)
    assert copie != nom
    original_relu = charger_prompt(tmp_path, nom)
    assert original_relu["favori"] is True
    assert original_relu["paroles"] == "[Verse]\nchangé"
    data_copie = charger_prompt(tmp_path, copie)
    assert data_copie["titre"] == "Copie — Ma nuit"
    assert data_copie["favori"] is False
    assert data_copie["tags"] == ["été", "nuit"]
    assert data_copie["note_perso"] == "ne pas perdre"
    assert data_copie["paroles"] == "[Verse]\nchangé"

    with pytest.raises(ErreurStockage):
        mettre_a_jour_prompt(tmp_path, "absent.json", {"titre": "x"})


def test_journal_masque_les_cles_et_reste_court(tmp_path):
    journaliser(tmp_path, "   ")
    journaliser(tmp_path, "échec sk-abcdef1234 puis xai-zzzzzz et gsk_yyyyyy Bearer secret99")
    contenu = lire_journal(tmp_path)
    assert "sk-" not in contenu.lower()
    assert "xai-" not in contenu.lower()
    assert "gsk_" not in contenu.lower()
    assert "secret99" not in contenu
    assert contenu.count("[clé masquée]") == 4

    journaliser(tmp_path, "a" * 600)
    derniere = lire_journal(tmp_path).splitlines()[-1]
    assert derniere.endswith("…")
    assert "a" * 501 not in derniere

    chemin = tmp_path / "journal.log"
    chemin.write_text("\n".join(f"ligne {i} " + ("x" * 180) for i in range(2000)) + "\n", encoding="utf-8")
    assert chemin.stat().st_size > 300_000
    journaliser(tmp_path, "dernier evenement")
    lignes = [ligne for ligne in chemin.read_text(encoding="utf-8").splitlines() if ligne.strip()]
    assert len(lignes) == 1501
    assert lignes[-1].endswith("dernier evenement")
    assert lignes[0].startswith("ligne 500 ")

    effacer_journal(tmp_path)
    assert lire_journal(tmp_path) == "Le journal est vide."


def test_journal_verrouille_ne_bloque_pas(tmp_path, monkeypatch):
    from pathlib import Path

    def boom(*_args, **_kwargs):
        raise OSError("verrou")

    monkeypatch.setattr(Path, "mkdir", boom)
    journaliser(tmp_path, "bonjour")
    assert not (tmp_path / "journal.log").exists()


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _fenetre(qapp, tmp_path):
    from suno_prompt.ui.fenetre import FenetrePrincipale

    coffre = CoffreMemoire()
    coffre.ecrire("DEEPSEEK_API_KEY", "secret-test")
    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=coffre, transport=None)
    fenetre.show()
    qapp.processEvents()
    return fenetre


def _noms(page):
    from PySide6.QtCore import Qt

    return [
        page.liste.item(i).data(Qt.ItemDataRole.UserRole)
        for i in range(page.liste.count())
    ]


def _choisir(page, nom: str) -> None:
    page.liste.setCurrentRow(_noms(page).index(nom))


def _repondre_message(texte_bouton: str) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    def agir():
        candidats = []
        actif = QApplication.activeModalWidget()
        if isinstance(actif, QMessageBox):
            candidats.append(actif)
        candidats.extend(
            widget for widget in QApplication.topLevelWidgets() if isinstance(widget, QMessageBox)
        )
        for widget in candidats:
            for bouton in widget.buttons():
                if bouton.text() == texte_bouton:
                    bouton.click()
                    return

    QTimer.singleShot(0, agir)


def test_fenetre_bibliotheque_charge_modifie_exporte_importe(qapp, tmp_path):
    prompts = tmp_path / "saved_prompts"
    recent = {
        "titre": "Ma nuit",
        "titre_chanson": "Nuit",
        "theme": "une nuit d'été",
        "paroles": "[Verse]\nbonjour la mer",
        "prompt_style": "hardstyle night",
        "style_musical": "Hardstyle",
        "langue": "Français",
        "fournisseur": "DeepSeek",
        "modele": "deepseek-chat",
        "favori": False,
        "tags": [],
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cout_usd": 0.02,
        "traduction": "",
        "structure": ["Verse"],
        "note_perso": "gardée",
    }
    ancien = {
        "titre": "Archive locale",
        "theme": "la ville",
        "paroles": "hello ocean",
        "prompt_style": "pop day",
        "style_musical": "Pop",
        "langue": "Anglais",
        "fournisseur": "OpenAI",
        "favori": False,
        "tags": [],
        "date": "2020-01-01 00:00:00",
        "cout_usd": "illisible",
        "traduction": "bonjour l'océan",
    }
    ecrire_prompt(prompts, "20261024_120000_000001.json", recent)
    ecrire_prompt(prompts, "20200101_000000_000001.json", ancien)

    fenetre = _fenetre(qapp, tmp_path)
    page = fenetre.bibliotheque
    fenetre.compositeur.brief.setPlainText("ma consigne")
    fenetre.compositeur.champ_theme.setPlainText("brouillon d'onglet")
    fenetre.onglets.setCurrentWidget(page)
    qapp.processEvents()

    session = json.loads((tmp_path / "reglages.json").read_text(encoding="utf-8"))
    assert session["projet"]["theme"] == "brouillon d'onglet"
    assert session["projet"]["brief"] == "ma consigne"
    assert "secret-test" not in json.dumps(session)

    assert page.liste.count() == 2
    assert "1 chanson" in page.totaux.text()
    assert "2 chansons" in page.totaux.text()
    assert "$0.0200" in page.totaux.text()
    assert any("—" in page.liste.item(i).text() for i in range(page.liste.count()))

    page.recherche.setText("ocean")
    assert _noms(page) == ["20200101_000000_000001.json"]
    page.recherche.clear()
    page.favoris.setChecked(True)
    assert page.liste.count() == 0
    page.favoris.setChecked(False)
    page.langue.setCurrentText("Anglais")
    assert _noms(page) == ["20200101_000000_000001.json"]
    page.langue.setCurrentIndex(0)
    page.periode.setCurrentText("Ce mois-ci")
    assert _noms(page) == ["20261024_120000_000001.json"]
    page.periode.setCurrentIndex(0)

    recent = "20261024_120000_000001.json"
    _choisir(page, recent)
    assert "[Verse]" in page.apercu.toPlainText()
    page.bouton_charger.click()
    qapp.processEvents()
    assert fenetre.onglets.currentWidget() is fenetre.compositeur
    assert fenetre.compositeur.champ_theme.toPlainText() == "une nuit d'été"
    assert fenetre.compositeur.brief.toPlainText() == "ma consigne"
    assert "Chanson chargée" in fenetre.compositeur.banniere.text()
    assert fenetre._nom_auto == recent

    fenetre.compositeur.resultats.paroles.setPlainText("[Verse]\nbrouillon non sauvé")
    fenetre.onglets.setCurrentWidget(page)
    _choisir(page, recent)
    page.bouton_modifier.click()
    page.edit_paroles.setPlainText("[Verse]\nversion bibliothèque")
    page.bouton_sauver_edit.click()
    qapp.processEvents()
    assert charger_prompt(prompts, recent)["paroles"] == "[Verse]\nversion bibliothèque"
    assert charger_prompt(prompts, recent)["note_perso"] == "gardée"
    assert fenetre.compositeur.resultats.paroles.toPlainText() == "[Verse]\nbrouillon non sauvé"

    page.bouton_charger.click()
    qapp.processEvents()
    assert fenetre.compositeur.resultats.paroles.toPlainText() == "[Verse]\nversion bibliothèque"
    fenetre.onglets.setCurrentWidget(page)
    _choisir(page, recent)
    page.bouton_modifier.click()
    page.edit_titre_chanson.setText("Nuit nouvelle")
    page.edit_style.setPlainText("hardstyle dawn")
    page.edit_traduction.setPlainText("la nuit en français")
    page.bouton_sauver_edit.click()
    qapp.processEvents()
    assert fenetre.compositeur.resultats.titre.text() == "Nuit nouvelle"
    assert fenetre.compositeur.resultats.style.toPlainText() == "hardstyle dawn"
    assert fenetre.compositeur.resultats.traduction.toPlainText() == "la nuit en français"
    assert charger_prompt(prompts, recent)["traduction"] == "la nuit en français"

    page.bouton_renommer.click()
    page.edit_titre.setText("Titre rangé")
    page.bouton_sauver_titre.click()
    assert charger_prompt(prompts, recent)["titre"] == "Titre rangé"
    assert fenetre.compositeur.resultats.titre_sauvegarde.text() == "Titre rangé"

    fenetre.compositeur.resultats.titre_sauvegarde.setText("Nom saisi à la main")
    page.bouton_favori.click()
    qapp.processEvents()
    assert fenetre.compositeur.resultats.titre_sauvegarde.text() == "Nom saisi à la main"
    assert charger_prompt(prompts, recent)["favori"] is True
    assert page.liste.currentItem().text().startswith("★")
    page.mots.setText("été, nuit, été")
    page.bouton_mots.click()
    assert charger_prompt(prompts, recent)["tags"] == ["été", "nuit"]

    page.bouton_dupliquer.click()
    assert page.liste.count() == 3
    from PySide6.QtCore import Qt
    copie = page.liste.currentItem().data(Qt.ItemDataRole.UserRole)
    assert copie != recent
    assert charger_prompt(prompts, copie)["favori"] is False
    assert charger_prompt(prompts, copie)["titre"].startswith("Copie — ")
    assert charger_prompt(prompts, recent)["favori"] is True

    txt = tmp_path / "sortie" / "chanson.txt"
    md = tmp_path / "sortie" / "chanson.md"
    page.exporter_vers(recent, txt, False)
    page.exporter_vers("20200101_000000_000001.json", md, True)
    texte = txt.read_text(encoding="utf-8")
    assert "Titre :" in texte and "Style :" in texte and "Paroles :" in texte
    assert "Traduction" in texte
    assert "la nuit en français" in texte
    assert "secret-test" not in texte
    markdown = md.read_text(encoding="utf-8")
    assert "## Traduction" in markdown
    assert "bonjour l'océan" in markdown

    source = tmp_path / "ancien"
    (source / "saved_prompts").mkdir(parents=True)
    (source / "saved_prompts" / "20190101_000000_000001.json").write_text(
        json.dumps({"titre": "Vieille chanson", "paroles": "ancien refrain", "langue": "Français"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (source / "saved_structures").mkdir()
    (source / "saved_structures" / "structures.json").write_text(
        json.dumps({"Mon modèle": {"structure": [{"nom": "Verse", "lignes": 4}], "date": "2019-01-01 00:00:00"}}),
        encoding="utf-8",
    )
    page.importer_depuis(source)
    qapp.processEvents()
    assert "1 chanson copiée" in page.message.text()
    assert "20190101_000000_000001.json" in _noms(page)
    noms_structures = [
        fenetre.compositeur.structure.combo_perso.itemText(i)
        for i in range(fenetre.compositeur.structure.combo_perso.count())
    ]
    assert "Mon modèle" in noms_structures
    journal = (tmp_path / "journal.log").read_text(encoding="utf-8")
    assert "Import" in journal
    assert "secret-test" not in journal

    journaliser(fenetre.dossier, "fuite sk-abcdef999 dans un message")
    fenetre.onglets.setCurrentWidget(fenetre.parametres)
    qapp.processEvents()
    vue = fenetre.parametres.journal.toPlainText()
    assert "[clé masquée]" in vue
    assert "sk-abcdef" not in vue
    from PySide6.QtWidgets import QLabel
    notes = [etiquette.text() for etiquette in fenetre.parametres.findChildren(QLabel)]
    assert any("Il ne contient pas vos clés." in texte for texte in notes)

    fenetre.bibliotheque.supprime.emit(recent)
    assert fenetre._nom_auto is None
    assert fenetre._signature_auto is None
    supprimer_prompt(prompts, "20261024_120000_000001.json")

    _repondre_message("Fermer sans enregistrer")
    fenetre.close()
    qapp.processEvents()


def test_modifier_une_autre_chanson_demande_confirmation(qapp, tmp_path):
    from PySide6.QtCore import Qt

    dossier = tmp_path / "saved_prompts"
    sauvegarder_prompt(
        dossier,
        projet_valide(),
        ResultatGeneration(
            paroles="aaa",
            prompt_style="style a",
            theme="une nuit d'été",
            style_musical="Hardstyle",
        ),
        "Chanson A",
        datetime(2026, 10, 24, 12, 0, 0),
    )
    sauvegarder_prompt(
        dossier,
        projet_valide(theme="la mer", styles=["Pop"]),
        ResultatGeneration(
            paroles="bbb",
            prompt_style="style b",
            theme="la mer",
            style_musical="Pop",
        ),
        "Chanson B",
        datetime(2026, 10, 24, 13, 0, 0),
    )
    fenetre = _fenetre(qapp, tmp_path)
    page = fenetre.bibliotheque
    fenetre.onglets.setCurrentWidget(page)
    qapp.processEvents()
    noms = _noms(page)
    assert len(noms) == 2
    paroles_origine = charger_prompt(dossier, noms[0])["paroles"]
    _choisir(page, noms[0])
    page.bouton_modifier.click()
    page.edit_paroles.setPlainText("brouillon")
    _repondre_message("Continuer l'édition")
    _choisir(page, noms[1])
    qapp.processEvents()
    assert page.edition.isVisible()
    assert page.edit_paroles.toPlainText() == "brouillon"
    assert page.liste.currentItem().data(Qt.ItemDataRole.UserRole) == noms[0]
    _repondre_message("Abandonner")
    _choisir(page, noms[1])
    qapp.processEvents()
    assert page.liste.currentItem().data(Qt.ItemDataRole.UserRole) == noms[1]
    assert not page.edition.isVisible()
    assert charger_prompt(dossier, noms[0])["paroles"] == paroles_origine
    fenetre.close()
    qapp.processEvents()


def test_infobulle_double_clic_et_traduction(qapp, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel

    from suno_prompt.ui.bibliotheque import PageBibliotheque

    dossier = tmp_path / "saved_prompts"
    style_long = "hardstyle " + ("dawn " * 20)
    nom_long = sauvegarder_prompt(
        dossier,
        projet_valide(),
        ResultatGeneration(
            paroles="aaa",
            prompt_style="style a",
            theme="une nuit",
            style_musical=style_long,
            cout_usd=0.02,
        ),
        "Chanson longue",
        datetime(2026, 10, 24, 12, 0, 0),
    )
    nom_court = sauvegarder_prompt(
        dossier,
        projet_valide(theme="la mer", styles=["Pop"]),
        ResultatGeneration(
            paroles="bbb",
            prompt_style="style b",
            theme="la mer",
            style_musical="Pop",
            traduction="deja la",
        ),
        "Chanson courte",
        datetime(2026, 10, 24, 13, 0, 0),
    )
    page = PageBibliotheque(dossier, tmp_path / "saved_structures", tmp_path)
    page.show()
    qapp.processEvents()
    assert any(
        etiquette.text() == "Double-clic sur une chanson pour la charger."
        for etiquette in page.findChildren(QLabel)
    )
    assert any(etiquette.text() == "Traduction française" for etiquette in page.findChildren(QLabel))

    def item_nom(nom: str):
        for index in range(page.liste.count()):
            item = page.liste.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == nom:
                return item
        return None

    item_long = item_nom(nom_long)
    assert item_long is not None
    info = item_long.toolTip().splitlines()
    assert info[0] == "Chanson longue"
    assert info[1] != "date inconnue"
    assert info[2] == "Style : " + style_long
    assert info[3].startswith("Coût :")
    assert style_long not in item_long.text()

    recus = []
    page.charger_demande.connect(recus.append)
    page.liste.setCurrentItem(item_long)
    page.liste.itemDoubleClicked.emit(item_long)
    qapp.processEvents()
    assert recus == [nom_long]

    page.bouton_modifier.click()
    page.edit_traduction.setPlainText("texte traduit")
    _repondre_message("Continuer l'édition")
    page.liste.setCurrentItem(item_nom(nom_court))
    qapp.processEvents()
    assert page.edition.isVisible()
    assert page.edit_traduction.toPlainText() == "texte traduit"
    assert page.liste.currentItem().data(Qt.ItemDataRole.UserRole) == nom_long

    page.bouton_sauver_edit.click()
    qapp.processEvents()
    assert charger_prompt(dossier, nom_long)["traduction"] == "texte traduit"

    _choisir(page, nom_long)
    page.bouton_modifier.click()
    page.edit_traduction.setPlainText("brouillon de traduction")
    recus.clear()
    page.liste.itemDoubleClicked.emit(item_nom(nom_court))
    qapp.processEvents()
    assert recus == []
    assert page.edition.isVisible()
    assert page.edit_traduction.toPlainText() == "brouillon de traduction"
    assert charger_prompt(dossier, nom_long)["traduction"] == "texte traduit"

    _repondre_message("Abandonner")
    page.liste.setCurrentItem(item_nom(nom_court))
    qapp.processEvents()
    assert not page.edition.isVisible()
    assert charger_prompt(dossier, nom_long)["traduction"] == "texte traduit"
    page.close()
    qapp.processEvents()
