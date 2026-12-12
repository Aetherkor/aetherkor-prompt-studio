"""Bibliothèque des cinq champs de voix, hauteur Style/Instruments, Contrebasse et Kick."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QScrollArea

from suno_prompt.core.catalogues import (
    aplatir,
    effets,
    instruments,
    nom_anglais_instrument,
    recherches_catalogue,
    remplacer_libelle,
    techniques,
)
from suno_prompt.core.modeles import Section, VoixNommee
from suno_prompt.core.sortie import synonymes_a_citer
from suno_prompt.core.structure import sections_qui_citent
from suno_prompt.core.voix import traits_anglais
from suno_prompt.ui.editeur_voix import CarteVoix
from suno_prompt.ui.selecteur import SelecteurCategories


@pytest.fixture
def qapp():
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _bouton(widget, texte: str) -> QPushButton:
    for bouton in widget.findChildren(QPushButton):
        if bouton.text() == texte:
            return bouton
    raise AssertionError(texte)


def _choisir(liste, nom: str, qapp) -> None:
    from PySide6.QtCore import QTimer

    def agir():
        dialogue = QApplication.activeModalWidget()
        assert isinstance(dialogue, QDialog)
        selecteur = dialogue.findChild(SelecteurCategories)
        assert selecteur is not None
        assert selecteur.arbre.maximumHeight() == 260
        trouve = False
        for i in range(selecteur.arbre.topLevelItemCount()):
            parent = selecteur.arbre.topLevelItem(i)
            for j in range(parent.childCount()):
                enfant = parent.child(j)
                if enfant.text(0) == nom:
                    enfant.setCheckState(0, Qt.CheckState.Checked)
                    trouve = True
        assert trouve, nom
        _bouton(dialogue, "Choisir").click()

    QTimer.singleShot(0, agir)
    _bouton(liste, "Choisir").click()
    qapp.processEvents()


def _ajouter_libre(liste, texte: str) -> None:
    liste.autre.setText(texte)
    _bouton(liste, "Ajouter").click()


def _enfant_visible(selecteur: SelecteurCategories, nom: str) -> bool:
    for i in range(selecteur.arbre.topLevelItemCount()):
        parent = selecteur.arbre.topLevelItem(i)
        for j in range(parent.childCount()):
            enfant = parent.child(j)
            if enfant.text(0) == nom:
                return not enfant.isHidden() and not parent.isHidden()
    return False


def test_chaque_champ_propose_une_valeur_et_une_saisie_libre(qapp):
    assert "Legato" in aplatir(techniques())
    assert "Reverb" in aplatir(effets())
    carte = CarteVoix()
    qapp.processEvents()
    for liste in (carte.qui, carte.facon, carte.timbres, carte.techniques, carte.effets):
        assert _bouton(liste, "Choisir")
        assert liste.autre.placeholderText()

    _choisir(carte.qui, "Femme", qapp)
    assert carte.qui_texte() == "Femme"
    _ajouter_libre(carte.qui, "Conteuse")
    assert carte.qui_texte() == "Conteuse"
    assert carte.qui.valeurs() == ["Conteuse"]

    _choisir(carte.facon, "Rap", qapp)
    _ajouter_libre(carte.facon, "hors façon")
    assert carte.facon.valeurs() == ["Rap", "hors façon"]

    _choisir(carte.timbres, "Soulful", qapp)
    _ajouter_libre(carte.timbres, "hors timbre")
    assert "Soulful" in carte.timbres.valeurs()
    assert "hors timbre" in carte.timbres.valeurs()

    _choisir(carte.techniques, "Legato", qapp)
    _ajouter_libre(carte.techniques, "hors technique")
    assert carte.techniques.valeurs() == ["Legato", "hors technique"]

    _choisir(carte.effets, "Reverb", qapp)
    _ajouter_libre(carte.effets, "hors effet")
    assert carte.effets.valeurs() == ["Reverb", "hors effet"]

    traits = [forme.casefold() for forme in traits_anglais(carte.vers_voix())]
    assert "legato" in traits
    assert "reverb" in traits
    assert traits_anglais(VoixNommee(qui="Femme")) == ["Female Vocal"]


def test_qui_ne_garde_qu_un_choix(qapp):
    selecteur = SelecteurCategories(
        {"Genres": ["Femme", "Homme"]},
        "libre",
        exclusif=True,
        avec_libre=False,
    )
    qapp.processEvents()
    parent = selecteur.arbre.topLevelItem(0)
    parent.child(0).setCheckState(0, Qt.CheckState.Checked)
    parent.child(1).setCheckState(0, Qt.CheckState.Checked)
    assert selecteur.valeurs() == ["Homme"]
    assert not selecteur.libre_coche.isVisible()


def test_arbre_style_et_instruments_remplit_la_hauteur(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    court = SelecteurCategories({"Pop": ["Dance Pop"]}, "libre")
    assert court.arbre.maximumHeight() == 260

    compositeur = Compositeur(tmp_path)
    compositeur.resize(860, 920)
    compositeur.show()
    for _ in range(4):
        qapp.processEvents()

    def mesurer(titre: str, selecteur: SelecteurCategories) -> None:
        for index in range(compositeur.onglets_forme.count()):
            if compositeur.onglets_forme.tabText(index) == titre:
                compositeur.onglets_forme.setCurrentIndex(index)
                break
        for _ in range(4):
            qapp.processEvents()
        zone = compositeur.onglets_forme.currentWidget()
        assert isinstance(zone, QScrollArea)
        vue = zone.viewport().height()
        arbre = selecteur.arbre
        assert arbre.maximumHeight() > 2000
        assert arbre.height() > 260, (titre, arbre.height(), vue)
        assert arbre.height() > vue * 0.35, (titre, arbre.height(), vue)

    mesurer("Style", compositeur.styles)
    mesurer("Instruments", compositeur.instruments)
    compositeur.close()
    qapp.processEvents()


def test_double_bass_retrouve_la_contrebasse():
    assert nom_anglais_instrument("Contrebasse") == "upright bass"
    assert remplacer_libelle("Double bass", "instruments") == "Contrebasse"
    assert remplacer_libelle("double bass", "instruments") == "Contrebasse"
    assert remplacer_libelle("Upright bass", "instruments") == "Contrebasse"

    formes = [forme.casefold() for forme in synonymes_a_citer("Contrebasse")]
    assert "double bass" in formes
    assert "upright bass" in formes
    depuis_alias = [forme.casefold() for forme in synonymes_a_citer("double bass")]
    assert "contrebasse" in depuis_alias
    assert "upright bass" in depuis_alias

    assert sections_qui_citent(
        [Section(nom="Solo", interpretation="soft double bass")],
        "Contrebasse",
    ) == ["Solo"]

    selecteur = SelecteurCategories(
        instruments(),
        "Ajouter des instruments libres",
        recherches=recherches_catalogue("instruments"),
    )
    selecteur.filtre.setText("double bass")
    assert _enfant_visible(selecteur, "Contrebasse")
    assert not _enfant_visible(selecteur, "Piano")


def test_kick_et_impact_sont_separes_et_traduits():
    percussions = instruments()["Batterie / Percussions"]
    electronique = instruments()["Électronique"]
    assert "Kick" in percussions
    assert "Kick" not in electronique
    assert "Impact" in electronique
    assert nom_anglais_instrument("Kick") == "kick drum"
    assert nom_anglais_instrument("Impact") == "impact hit"
    assert "kick drum" in [forme.casefold() for forme in synonymes_a_citer("Kick")]
    assert "impact hit" in [forme.casefold() for forme in synonymes_a_citer("Impact")]

    selecteur = SelecteurCategories(
        instruments(),
        "Ajouter des instruments libres",
        recherches=recherches_catalogue("instruments"),
    )
    selecteur.filtre.setText("kick drum")
    assert _enfant_visible(selecteur, "Kick")
    assert not _enfant_visible(selecteur, "Impact")
    selecteur.filtre.setText("impact hit")
    assert _enfant_visible(selecteur, "Impact")
    assert not _enfant_visible(selecteur, "Kick")
