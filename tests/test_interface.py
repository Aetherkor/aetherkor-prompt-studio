"""Sélections, structure, molette et libellés français. Sans écran et sans réseau."""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QListWidget,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from suno_prompt.core.modeles import Section
from suno_prompt.core.structure import construire_ligne_structure
from suno_prompt.ui.apercu import formater_usage
from suno_prompt.ui.controles import ComboFixe, CurseurFixe, SpinFixe, proteger_defilement
from suno_prompt.ui.libelles import libelle_section, valeur_section
from suno_prompt.ui.selecteur import SelecteurCategories


@pytest.fixture
def qapp():
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _molette(widget, cran=-120):
    position = widget.rect().center()
    return QWheelEvent(
        QPointF(position),
        QPointF(widget.mapToGlobal(position)),
        QPoint(0, 0),
        QPoint(0, cran),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


def test_categorie_ne_coche_pas_toute_la_liste(qapp):
    selecteur = SelecteurCategories(
        {"Pop": ["Dance Pop", "Indie Pop"], "Rock": ["Hard Rock"]},
        "Ajouter des styles libres",
    )
    qapp.processEvents()
    pop = selecteur.arbre.topLevelItem(0)
    assert not (pop.flags() & Qt.ItemFlag.ItemIsUserCheckable)
    pop.child(0).setCheckState(0, Qt.CheckState.Checked)
    assert pop.child(1).checkState(0) == Qt.CheckState.Unchecked
    assert selecteur.valeurs() == ["Dance Pop"]
    assert pop.text(0) == "Pop (1)"
    selecteur.filtre.setText("rock")
    assert pop.isHidden()
    assert not selecteur.arbre.topLevelItem(1).isHidden()
    assert selecteur.valeurs() == ["Dance Pop"]
    selecteur.filtre.clear()
    selecteur.definir(["Indie Pop", "hors catalogue"])
    assert selecteur.valeurs() == ["Indie Pop", "hors catalogue"]
    assert pop.child(0).checkState(0) == Qt.CheckState.Unchecked
    assert "Pop (1)" == pop.text(0)


def test_structure_palette_ordre_et_balise_suno(qapp, tmp_path):
    from suno_prompt.ui.structure_editeur import EditeurStructure

    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    assert editeur.palette.count() >= 20
    assert editeur.palette.minimumHeight() >= 140
    assert editeur.liste.minimumHeight() >= 140
    assert editeur.palette.item(0).data(Qt.ItemDataRole.UserRole) == "Intro"

    for i in range(editeur.palette.count()):
        if editeur.palette.item(i).data(Qt.ItemDataRole.UserRole) == "Verse":
            editeur.palette.setCurrentRow(i)
            break
    editeur._ajouter_palette()
    editeur.nom_libre.setText("Couplet")
    editeur._ajouter_libre()
    editeur.nom_libre.setText("Mon pont")
    editeur._ajouter_libre()
    noms = [section.nom for section in editeur.sections()]
    assert noms == ["Verse", "Verse", "Mon pont"]
    assert "Couplet (Verse)" == editeur.liste.item(0).text()
    assert "Mon pont" == editeur.liste.item(2).text()
    assert "[Verse]" in construire_ligne_structure(editeur.sections())
    assert "Couplet" not in construire_ligne_structure(editeur.sections())
    assert editeur.sections()[0].intensite == "auto"
    assert editeur.intensite.currentText() == "automatique"

    editeur.definir(
        [
            Section(nom="Intro", lignes=1, ambiance="debut"),
            Section(nom="Verse", lignes=4, ambiance="couplet"),
            Section(nom="Chorus", lignes=8, ambiance="refrain"),
        ]
    )
    editeur.liste.setCurrentRow(1)
    qapp.processEvents()
    editeur._descendre()
    apres = editeur.sections()
    assert [section.nom for section in apres] == ["Intro", "Chorus", "Verse"]
    assert (apres[0].lignes, apres[0].ambiance) == (1, "debut")
    assert (apres[1].lignes, apres[1].ambiance) == (8, "refrain")
    assert (apres[2].lignes, apres[2].ambiance) == (4, "couplet")
    assert editeur.liste.item(1).text() == "Refrain (Chorus)"
    assert not editeur.monter.isEnabled() or editeur.liste.currentRow() != 0
    editeur._monter()
    retour = editeur.sections()
    assert [section.nom for section in retour] == ["Intro", "Verse", "Chorus"]
    assert (retour[1].lignes, retour[1].ambiance) == (4, "couplet")
    assert (retour[2].lignes, retour[2].ambiance) == (8, "refrain")
    editeur.liste.setCurrentRow(0)
    assert not editeur.monter.isEnabled()
    assert editeur.descendre.isEnabled()


def test_vider_la_structure(qapp, tmp_path):
    from suno_prompt.core.modeles import Section
    from suno_prompt.ui.structure_editeur import EditeurStructure

    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    assert editeur.vider_structure.text() == "Vider la structure"
    assert not editeur.vider_structure.isEnabled()
    editeur.definir([Section(nom="Verse", lignes=4), Section(nom="Chorus")])
    qapp.processEvents()
    assert editeur.vider_structure.isEnabled()
    editeur.vider_structure.click()
    qapp.processEvents()
    assert editeur.sections() == []
    assert not editeur.vider_structure.isEnabled()


def test_interpretation_dans_lediteur(qapp, tmp_path):
    from PySide6.QtWidgets import QLabel

    from suno_prompt.ui.structure_editeur import EditeurStructure

    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    assert "Interprétation (anglais)" in [
        label.text() for label in editeur.findChildren(QLabel)
    ]
    editeur.definir([Section(nom="Verse", lignes=4, interpretation="distant horn")])
    qapp.processEvents()
    assert editeur.interpretation.text() == "distant horn"
    editeur.interpretation.setText("war drums")
    qapp.processEvents()
    relu = editeur.sections()[0]
    assert relu.interpretation == "war drums"
    assert relu.nom == "Verse"
    assert relu.lignes == 4


def test_l_editeur_nomme_une_section_contradictoire(qapp, tmp_path):
    from suno_prompt.core.modeles import Section
    from suno_prompt.ui.structure_editeur import EditeurStructure

    editeur = EditeurStructure(tmp_path)
    editeur.show()
    qapp.processEvents()
    editeur.definir([Section(nom="Verse", voix=["Scream"], vocal="chuchoté")])
    qapp.processEvents()
    note = editeur.note_contradiction.text()
    assert "Verse" in note
    assert "Scream" in note
    assert "chuchoté" in note
    assert editeur.note_contradiction.isVisible()
    assert editeur.sections()[0].voix == ["Scream"]
    assert editeur.sections()[0].vocal == "chuchoté"

    editeur.definir([Section(nom="Chorus", voix=["Femme"], vocal="chanté")])
    qapp.processEvents()
    assert editeur.note_contradiction.text() == ""
    assert not editeur.note_contradiction.isVisible()


def test_molette_fait_defiler_sans_changer_la_valeur(qapp):
    page = QWidget()
    page.setMinimumHeight(2000)
    disposition = QVBoxLayout(page)
    brut = QComboBox()
    brut.addItems(["un", "deux", "trois"])
    fixe = ComboFixe()
    fixe.addItems(["un", "deux", "trois"])
    nombre = SpinFixe()
    nombre.setRange(0, 100)
    nombre.setValue(10)
    curseur = CurseurFixe(Qt.Orientation.Horizontal)
    curseur.setRange(0, 100)
    curseur.setValue(10)
    for widget in (brut, fixe, nombre, curseur):
        disposition.addWidget(widget)
    disposition.addWidget(QLabel("bas de page"))
    zone = QScrollArea()
    zone.setWidgetResizable(True)
    zone.setWidget(page)
    zone.resize(320, 180)
    zone.show()
    qapp.processEvents()

    qapp.sendEvent(brut, _molette(brut))
    qapp.processEvents()
    assert brut.currentIndex() != 0

    qapp.sendEvent(fixe, _molette(fixe))
    qapp.sendEvent(nombre.lineEdit(), _molette(nombre))
    qapp.sendEvent(curseur, _molette(curseur))
    qapp.processEvents()
    assert fixe.currentIndex() == 0
    assert nombre.value() == 10
    assert curseur.value() == 10
    assert zone.verticalScrollBar().value() > 0

    courte = QListWidget()
    courte.setMinimumHeight(140)
    courte.addItems(["Intro", "Couplet", "Refrain"])
    courte.setCurrentRow(0)
    proteger_defilement(courte)
    disposition.addWidget(courte)
    longue = QListWidget()
    longue.setMaximumHeight(70)
    longue.addItems([f"ligne {i}" for i in range(40)])
    proteger_defilement(longue)
    disposition.addWidget(longue)
    qapp.processEvents()
    page_avant = zone.verticalScrollBar().value()
    qapp.sendEvent(courte.viewport(), _molette(courte))
    qapp.processEvents()
    assert courte.currentRow() == 0
    assert zone.verticalScrollBar().value() > page_avant
    page_apres_courte = zone.verticalScrollBar().value()
    qapp.sendEvent(longue.viewport(), _molette(longue))
    qapp.processEvents()
    assert longue.verticalScrollBar().value() > 0
    assert zone.verticalScrollBar().value() == page_apres_courte
    zone.close()


def test_textes_francais_et_valeurs_conservees(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    assert compositeur.bouton_prefill.text() == "Proposer les réglages"
    assert compositeur.choix_apercu.itemText(0) == "Prompt de style"
    assert compositeur.choix_apercu.currentData() == "style"
    assert compositeur.tonalite.currentText() == "Automatique"
    assert compositeur.lire_projet().tonalite == "Auto"
    assert compositeur.lire_projet().mode_musical == "Auto"
    assert compositeur.lire_projet().signature_rythmique == "Auto"
    assert "Composants disponibles" in compositeur.structure.findChildren(QLabel)[0].text() or any(
        label.text() == "Composants disponibles" for label in compositeur.structure.findChildren(QLabel)
    )
    textes = [label.text() for label in compositeur.resultats.findChildren(QLabel)]
    assert "Paroles" in textes
    assert "C'est le titre copié dans Suno." in textes
    assert "C'est le nom de cette chanson dans la bibliothèque." in textes
    from PySide6.QtWidgets import QScrollArea

    parent = compositeur.resultats.parentWidget()
    dans_un_defilement = False
    while parent is not None:
        if isinstance(parent, QScrollArea):
            dans_un_defilement = True
            break
        parent = parent.parentWidget()
    assert dans_un_defilement
    compositeur.pages.setCurrentIndex(1)
    compositeur.montrer_resultats()
    assert compositeur.pages.currentIndex() == 0
    assert [compositeur.onglets_forme.tabText(i) for i in range(compositeur.onglets_forme.count())] == [
        "Assistant",
        "Thème",
        "Style",
        "Instruments",
        "Voix",
        "Musique",
        "Structure",
        "Bilan",
    ]
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QGroupBox, QPushButton

    from suno_prompt.core.modeles import Projet
    from suno_prompt.ui.theme import appliquer_theme

    appliquer_theme(qapp, "sombre")
    compositeur.resize(700, 640)
    compositeur.show()
    qapp.processEvents()
    titre_styles = next(
        label
        for label in compositeur.findChildren(QLabel)
        if label.objectName() == "titre_section" and label.text() == "Styles"
    )
    assert titre_styles.font().weight() >= QFont.Weight.DemiBold
    assert compositeur.generer_titre.font().weight() < QFont.Weight.DemiBold
    assert compositeur.styles.arbre.font().weight() < QFont.Weight.DemiBold
    compositeur.onglets_forme.setCurrentIndex(5)
    compositeur.montrer_saisie_a_corriger(
        Projet(theme="la pluie", styles=["Pop"], langue_personnalisee=True, langue="  ")
    )
    assert compositeur.onglets_forme.tabText(compositeur.onglets_forme.currentIndex()) == "Thème"
    compositeur.onglets_forme.setCurrentIndex(5)
    compositeur.montrer_saisie_a_corriger(Projet(theme="la pluie"))
    assert compositeur.onglets_forme.tabText(compositeur.onglets_forme.currentIndex()) == "Style"
    for index in range(compositeur.onglets_forme.count()):
        compositeur.onglets_forme.setCurrentIndex(index)
        qapp.processEvents()
        contenu = compositeur.onglets_forme.widget(index).widget()
        for groupe in contenu.findChildren(QGroupBox):
            if groupe.property("section") is not True:
                continue
            libelles = [
                label
                for label in groupe.findChildren(QLabel)
                if label.objectName() == "titre_section" and label.text() == groupe.title()
            ]
            boutons = [
                bouton
                for bouton in groupe.findChildren(QPushButton)
                if bouton.text() == "Réinitialiser"
            ]
            assert libelles and boutons
            assert libelles[0].height() > 0 and boutons[0].height() > 0
            assert abs(libelles[0].geometry().center().y() - boutons[0].geometry().center().y()) <= 6
    compositeur.close()
    qapp.processEvents()
    for index in range(compositeur.onglets_forme.count()):
        assert isinstance(compositeur.onglets_forme.widget(index), QScrollArea)
    textes_forme = [label.text() for label in compositeur.findChildren(QLabel)]
    assert any("0,70 est un bon départ" in texte for texte in textes_forme)
    assert any("compte des jetons" in texte for texte in textes_forme)
    assert not compositeur.groupe_voix.isHidden()
    assert compositeur.note_instrumental.isHidden()
    compositeur.instrumental.setChecked(True)
    assert compositeur.groupe_voix.isHidden()
    assert not compositeur.note_instrumental.isHidden()
    assert "instrumental" in compositeur.note_instrumental.text()
    compositeur.instrumental.setChecked(False)
    assert not compositeur.groupe_voix.isHidden()
    assert "doublé" in compositeur.note_prix.text()
    assert "doublé" in compositeur.cout_estime.toolTip()
    assert any(groupe.title() == "Styles" for groupe in compositeur.findChildren(QGroupBox))

    for groupe in compositeur.findChildren(QGroupBox):
        if groupe.title() != "Instruments":
            continue
        for bouton in groupe.findChildren(QPushButton):
            if bouton.text() == "Réinitialiser":
                bouton.click()
    assert compositeur.instruments.valeurs() == []
    assert formater_usage(None, None).startswith("Jetons")
    usage = formater_usage(
        {"total_tokens": 3, "prompt_tokens": 1, "completion_tokens": 2},
        0.1,
    )
    assert usage.startswith("Jetons : 3")
    assert "raisonnement" not in usage
    assert "Tokens" not in usage
    avec_raisonnement = formater_usage(
        {
            "total_tokens": 151,
            "prompt_tokens": 32,
            "completion_tokens": 9,
            "reasoning_tokens": 110,
        },
        0.01,
    )
    assert "raisonnement 110" in avec_raisonnement
    assert valeur_section("Couplet") == "Verse"
    assert valeur_section("Refrain final") == "Final Chorus"
    assert libelle_section("Build-up") == "Montée (Build-up)"
    assert libelle_section("Intro") == "Intro"


def _relacher(etiquette) -> None:
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent

    evenement = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        QPointF(2, 2),
        QPointF(2, 2),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    etiquette.mouseReleaseEvent(evenement)


def test_bilan_recapitule_les_choix_sans_ecrire_la_structure(qapp, tmp_path):
    from suno_prompt.core.modeles import Projet
    from suno_prompt.ui.bilan import LienBilan
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    assert compositeur.pages.tabText(1) == "Aperçu des prompts"
    compositeur.onglets_forme.setCurrentIndex(7)
    qapp.processEvents()
    assert compositeur.onglets_forme.tabText(7) == "Bilan"
    texte = compositeur.bilan.texte()
    assert "Renseignez le thème de la chanson." in texte
    assert "Sélectionnez au moins un style musical." in texte
    assert (
        "Vide : l'IA proposera une forme adaptée au genre. "
        "Elle sera inscrite ici après la génération."
    ) in texte
    assert "Vide : la structure standard sera inscrite au moment de générer." not in texte
    assert "Couplet (Verse)" not in texte
    assert "Pré-refrain (Pre-chorus)" not in texte
    assert "Température : 0.70" in texte
    assert "Tonalité : Automatique" in texte
    assert "Instruments : non précisé" in texte
    assert "Clé absente" in texte
    assert "secret" not in texte
    assert compositeur.structure.sections() == []

    entete = next(
        lien for lien in compositeur.bilan.findChildren(LienBilan) if lien.text() == "Prêt à générer"
    )
    _relacher(entete)
    assert compositeur.onglets_forme.tabText(compositeur.onglets_forme.currentIndex()) == "Thème"

    compositeur.champ_theme.setPlainText("une nuit d'été")
    compositeur.styles.definir(["Pop"])
    compositeur.instruments.definir(["Piano"])
    compositeur.editeur_voix.ajouter_voix(qui="Femme")
    compositeur.instrumental.setChecked(True)
    compositeur.bpm.setValue(120)
    compositeur.fourchette.setChecked(True)
    compositeur.tempo_min.setValue(100)
    compositeur.tempo_max.setValue(90)
    compositeur.structure.definir([Section(nom="Verse", lignes=4, rimes="ABAB")])
    compositeur.definir_cle(True)
    compositeur.onglets_forme.setCurrentIndex(7)
    qapp.processEvents()
    texte = compositeur.bilan.texte()
    assert "La composition peut être générée." in texte
    assert "Thème : une nuit d'été" in texte
    assert "Consigne :" not in texte
    assert "Styles : Pop" in texte
    assert "Instruments : Piano" in texte
    assert "La voix n'est pas utilisée." in texte
    assert "Femme" not in texte
    assert "120 BPM, entre 100 et 90" in texte
    assert "Le minimum est plus grand que le maximum." in texte
    assert "1. Couplet (Verse) — 4 lignes, rimes ABAB" in texte
    assert "Clé présente" in texte
    assert [section.nom for section in compositeur.structure.sections()] == ["Verse"]
    assert not any(
        lien.text() == "Prêt à générer" for lien in compositeur.bilan.findChildren(LienBilan)
    )

    lien_styles = next(
        lien for lien in compositeur.bilan.findChildren(LienBilan) if lien.text() == "Styles"
    )
    _relacher(lien_styles)
    assert compositeur.onglets_forme.tabText(compositeur.onglets_forme.currentIndex()) == "Style"

    compositeur.onglets_forme.setCurrentIndex(7)
    compositeur.afficher_projet(Projet(theme="la mer", styles=["Jazz"], fournisseur="OpenAI"))
    texte = compositeur.bilan.texte()
    assert "Thème : la mer" in texte
    assert "Styles : Jazz" in texte
    assert "Fournisseur : OpenAI" in texte
    assert "La composition peut être générée." in texte
    assert compositeur.structure.sections() == []
    assert (
        "Vide : l'IA proposera une forme adaptée au genre. "
        "Elle sera inscrite ici après la génération."
    ) in texte
    compositeur.close()
    qapp.processEvents()


def test_liste_audace_et_libelle_instrumental(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    assert compositeur.audace.count() == 3
    assert [compositeur.audace.itemText(i) for i in range(3)] == [
        "Sobre",
        "Équilibrée",
        "Inventive",
    ]
    assert compositeur.audace.currentText() == "Équilibrée"
    assert "initiatives" in compositeur.audace.toolTip()
    assert compositeur.lire_projet().audace == "équilibrée"
    compositeur.audace.setCurrentText("Inventive")
    assert compositeur.lire_projet().audace == "inventive"
    compositeur.afficher_projet(compositeur.lire_projet())
    assert compositeur.audace.currentText() == "Inventive"
    compositeur.vider()
    assert compositeur.audace.currentText() == "Inventive"
    assert compositeur.bouton_paroles.text() == "Régénérer les paroles"
    assert compositeur.resultats.label_paroles.text() == "Paroles"
    compositeur.instrumental.setChecked(True)
    assert compositeur.bouton_paroles.text() == "Régénérer la structure"
    assert compositeur.resultats.label_paroles.text() == "Structure instrumentale"
    assert compositeur.choix_apercu.itemText(1) == "Structure instrumentale"
    compositeur.instrumental.setChecked(False)
    assert compositeur.bouton_paroles.text() == "Régénérer les paroles"
    assert compositeur.resultats.label_paroles.text() == "Paroles"
    compositeur.close()
    qapp.processEvents()


def test_aide_memoire_des_images_sans_remplir_la_liste(qapp, tmp_path):
    import os

    from PySide6.QtWidgets import QGroupBox, QLabel

    from suno_prompt.core.images import CONSEIL_MOTS_USES
    from suno_prompt.core.prompts import messages_paroles, messages_style, messages_titre
    from suno_prompt.providers.secrets import CoffreMemoire
    from suno_prompt.storage.prompts import ecrire_prompt
    from suno_prompt.storage.reglages import Reglages
    from suno_prompt.ui.parametres import PageParametres
    from tests.fakes import projet_valide

    dossier = tmp_path / "saved_prompts"
    base = 1_700_000_000
    for index in range(22):
        if index < 2:
            paroles = "le néon brille"
        elif index >= 20:
            paroles = "le phare luit"
        else:
            paroles = f"zzzz{index}"
        nom = f"202601{index:02d}_120000_000000.json"
        ecrire_prompt(dossier, nom, {"paroles": paroles, "titre": nom})
        os.utime(dossier / nom, (base + (100 - index), base + (100 - index)))

    page = PageParametres(Reglages(tmp_path), CoffreMemoire(), tmp_path)
    qapp.processEvents()
    assert any(groupe.title() == "Mots usés" for groupe in page.findChildren(QGroupBox))
    assert page.mots_saisis() == ""
    assert "mots_uses" not in page.reglages.donnees
    assert "néon" not in page.mots_uses.placeholderText().lower()
    assert "neon" not in page.mots_uses.placeholderText().lower()
    aides = [
        etiquette.text()
        for etiquette in page.findChildren(QLabel)
        if CONSEIL_MOTS_USES in etiquette.text()
    ]
    assert len(aides) == 1
    assert "néon" in aides[0]
    assert "2 morceaux" in aides[0]
    assert "phare" not in aides[0]
    assert "pluie" not in aides[0]
    for etiquette in page.findChildren(QLabel):
        if CONSEIL_MOTS_USES in etiquette.text():
            continue
        assert "néon" not in etiquette.text().lower()
        assert "neon" not in etiquette.text().lower()
    for messages in (messages_paroles, messages_style, messages_titre):
        texte = messages(projet_valide())[0]["content"].lower()
        assert "néon" not in texte
        assert "neon" not in texte

    page.mots_uses.setPlainText("néon")
    qapp.processEvents()
    assert page.reglages.mots_uses() == "néon"
    assert "neon" not in messages_titre(projet_valide())[0]["content"].lower()
    page.close()
    qapp.processEvents()


def test_mots_uses_suivent_le_compositeur_sans_quitter_la_chanson(qapp, tmp_path):
    from suno_prompt.providers.secrets import CoffreMemoire
    from suno_prompt.storage.reglages import Reglages
    from suno_prompt.ui.fenetre import FenetrePrincipale
    from tests.fakes import projet_valide

    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=CoffreMemoire())
    qapp.processEvents()
    assert fenetre.compositeur.lire_projet().mots_uses == ""
    fenetre.parametres.mots_uses.setPlainText("néon, pluie acide")
    qapp.processEvents()
    assert fenetre.compositeur.lire_projet().mots_uses == "néon, pluie acide"
    fenetre.compositeur.vider()
    assert fenetre.compositeur.lire_projet().mots_uses == "néon, pluie acide"
    fenetre.compositeur.afficher_projet(projet_valide())
    assert fenetre.compositeur.lire_projet().mots_uses == "néon, pluie acide"
    assert fenetre.compositeur.exclude.text() == ""
    fenetre.onglets.setCurrentWidget(fenetre.parametres)
    qapp.processEvents()
    relu = Reglages(tmp_path)
    assert relu.mots_uses() == "néon, pluie acide"
    assert "mots_uses" not in (relu.donnees.get("projet") or {})
    fenetre.close()
    qapp.processEvents()


def test_une_valeur_hors_liste_ne_s_accumule_pas(qapp):
    from suno_prompt.ui.controles import choisir_combo, lire_combo

    combo = QComboBox()
    origine = ["Auto", "Do", "Ré"]
    for valeur in origine:
        combo.addItem(valeur, valeur)
    vus = []
    combo.currentIndexChanged.connect(
        lambda _index: vus.append(lire_combo(combo) if combo.currentIndex() >= 0 else "")
    )

    choisir_combo(combo, "Sol")
    assert [combo.itemText(i) for i in range(combo.count())] == origine + ["Sol"]
    assert combo.currentText() == "Sol"
    assert lire_combo(combo) == "Sol"

    choisir_combo(combo, "Fa")
    assert [combo.itemText(i) for i in range(combo.count())] == origine + ["Fa"]
    assert "Sol" not in [combo.itemText(i) for i in range(combo.count())]

    avant = len(vus)
    choisir_combo(combo, "Do")
    assert [combo.itemText(i) for i in range(combo.count())] == origine
    assert combo.currentText() == "Do"
    assert vus[avant:] == ["Do"]

    choisir_combo(combo, "La")
    choisir_combo(combo, "La")
    assert [combo.itemText(i) for i in range(combo.count())] == origine + ["La"]

    choisir_combo(combo, "Auto")
    assert [combo.itemText(i) for i in range(combo.count())] == origine
    assert lire_combo(combo) == "Auto"

    choisir_combo(combo, "Si")
    choisir_combo(combo, "")
    assert combo.currentIndex() == -1
    assert [combo.itemText(i) for i in range(combo.count())] == origine + ["Si"]

    def libelle(valeur: str) -> str:
        if valeur == "Auto":
            return "Automatique"
        return valeur

    traduit = QComboBox()
    traduit.addItem("Automatique", "Auto")
    traduit.addItem("Do", "Do")
    choisir_combo(traduit, "Sol", libelle)
    choisir_combo(traduit, "Sol", libelle)
    assert [traduit.itemText(i) for i in range(traduit.count())] == ["Automatique", "Do", "Sol"]
    assert traduit.itemData(2) == "Sol"
    choisir_combo(traduit, "Auto", libelle)
    assert [traduit.itemText(i) for i in range(traduit.count())] == ["Automatique", "Do"]
    assert traduit.currentData() == "Auto"


def test_passer_au_dernier_element_emet_encore_les_signaux(qapp, tmp_path):
    from suno_prompt.core.catalogues import musique
    from suno_prompt.ui.compositeur import Compositeur
    from suno_prompt.ui.controles import choisir_combo, lire_combo
    from suno_prompt.ui.libelles import libelle_reglage

    combo = QComboBox()
    origine = ["Auto", "Do", "Ré"]
    for valeur in origine:
        combo.addItem(valeur, valeur)
    textes = []
    index = []
    combo.currentTextChanged.connect(textes.append)
    combo.currentIndexChanged.connect(
        lambda _numero: index.append(combo.currentText() if combo.currentIndex() >= 0 else "")
    )
    choisir_combo(combo, "Sol")
    textes.clear()
    index.clear()
    choisir_combo(combo, "Ré")
    assert textes == ["Ré"]
    assert index == ["Ré"]
    assert "Sol" not in [combo.itemText(i) for i in range(combo.count())]
    assert [combo.itemText(i) for i in range(combo.count())] == origine

    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    donnees = musique()
    choisir_combo(compositeur.tonalite, "Zzzton", libelle_reglage)
    assert compositeur.tonalite_libre.isHidden()
    textes_mode = []
    textes_signature = []
    compositeur.mode.currentTextChanged.connect(textes_mode.append)
    compositeur.signature.currentTextChanged.connect(textes_signature.append)
    choisir_combo(compositeur.mode, "Dorien", libelle_reglage)
    choisir_combo(compositeur.signature, "7/8", libelle_reglage)
    textes_mode.clear()
    textes_signature.clear()
    projet = compositeur.lire_projet()
    projet.tonalite = donnees["tonalite_autre"]
    projet.mode_musical = donnees["modes"][-1]
    projet.signature_rythmique = donnees["signatures"][-1]
    compositeur.afficher_projet(projet)
    qapp.processEvents()
    assert compositeur.tonalite_libre.isHidden() is False
    assert lire_combo(compositeur.tonalite) == donnees["tonalite_autre"]
    assert textes_mode == [libelle_reglage(donnees["modes"][-1])]
    assert textes_signature == [libelle_reglage(donnees["signatures"][-1])]
    compositeur.close()
    qapp.processEvents()


def _compte_couleur(image, couleur: int) -> int:
    return sum(
        1
        for y in range(image.height())
        for x in range(image.width())
        if image.pixel(x, y) == couleur
    )


def test_les_cases_des_listes_et_arbres_sont_visibles_sur_le_theme_sombre(qapp):
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QListWidgetItem, QTreeWidget, QTreeWidgetItem

    from suno_prompt.ui.theme import appliquer_theme

    avant = qapp.styleSheet()
    appliquer_theme(qapp, "sombre")
    try:
        feuille = qapp.styleSheet()
        for selecteur in (
            "QTreeWidget::indicator",
            "QListWidget::indicator",
            "QAbstractItemView::indicator",
            "QTreeWidget::indicator:checked",
            "QListWidget::indicator:checked",
            "QAbstractItemView::indicator:checked",
        ):
            assert selecteur in feuille

        accent = QColor("#7c6af7").rgb()
        bord = QColor("#3c3948").rgb()
        liste = QListWidget()
        ligne = QListWidgetItem("Voix de cette section")
        ligne.setFlags(ligne.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        ligne.setCheckState(Qt.CheckState.Unchecked)
        liste.addItem(ligne)
        arbre = QTreeWidget()
        arbre.setHeaderHidden(True)
        option = QTreeWidgetItem(["Pop"])
        option.setFlags(option.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        option.setCheckState(0, Qt.CheckState.Unchecked)
        arbre.addTopLevelItem(option)

        fenetre = QWidget()
        disposition = QVBoxLayout(fenetre)
        disposition.addWidget(liste)
        disposition.addWidget(arbre)
        fenetre.resize(280, 180)
        fenetre.show()
        qapp.processEvents()

        def apercu(widget, rect):
            widget.repaint()
            qapp.processEvents()
            return widget.grab(rect).toImage()

        zone_liste = liste.visualItemRect(ligne)
        zone_arbre = arbre.visualItemRect(option)
        assert zone_liste.width() > 16 and zone_arbre.width() > 16
        vide_liste = apercu(liste, zone_liste)
        vide_arbre = apercu(arbre, zone_arbre)
        assert _compte_couleur(vide_liste, accent) == 0
        assert _compte_couleur(vide_arbre, accent) == 0
        assert _compte_couleur(vide_liste, bord) >= 4
        assert _compte_couleur(vide_arbre, bord) >= 4

        ligne.setCheckState(Qt.CheckState.Checked)
        option.setCheckState(0, Qt.CheckState.Checked)
        assert _compte_couleur(apercu(liste, zone_liste), accent) >= 20
        assert _compte_couleur(apercu(arbre, zone_arbre), accent) >= 20
        fenetre.close()
        qapp.processEvents()
    finally:
        qapp.setStyleSheet(avant)
