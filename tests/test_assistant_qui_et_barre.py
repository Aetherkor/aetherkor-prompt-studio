"""Consigne assistant : qui et façon séparés. Barre du bas sur une ligne."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from suno_prompt.core.catalogues import aplatir
from suno_prompt.core.modeles import VoixNommee
from suno_prompt.core.prompts import PRINCIPE_NATURE_QUI, messages_assistant, messages_parametres
from suno_prompt.core.voix import categories_facon, categories_qui, tag_anglais, traits_anglais
from suno_prompt.ui.assistant import PanneauAssistant
from suno_prompt.ui.editeur_voix import CarteVoix
from suno_prompt.ui.selecteur import SelecteurCategories
from tests.fakes import projet_valide


@pytest.fixture
def qapp():
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def test_la_consigne_assistant_separe_qui_et_facon():
    systeme = messages_assistant([], projet_valide(), "une idée")[0]["content"]
    qui = ", ".join(aplatir(categories_qui()))
    facon = ", ".join(aplatir(categories_facon()))
    assert f"Choix conseillés — qui : {qui}" in systeme
    assert f"Choix conseillés — façon : {facon}" in systeme
    assert "Choix conseillés — types de voix" not in systeme
    assert "Femme" in qui
    assert "Homme" in qui
    assert "Choeur / Chorale" not in qui
    assert "Rap" in facon
    assert "Chanté" in facon
    assert "Chanté" not in qui
    assert PRINCIPE_NATURE_QUI in systeme
    assert "cartes de voix" in systeme
    assert "La liste instruments décrit les instruments." in systeme

    parametres = messages_parametres("une idée", "un thème")[0]["content"]
    assert "Choix conseillés — types de voix :" in parametres
    assert "Chanté" in parametres


def test_chante_est_une_facon_traduite_sung():
    assert "Chanté" in aplatir(categories_facon())
    assert tag_anglais("Chanté") == "Sung"
    assert "Sung" in traits_anglais(VoixNommee(qui="Femme", facon=["Chanté"]))


def test_le_bouton_choisir_de_facon_propose_chante(qapp):
    from PySide6.QtCore import QTimer

    carte = CarteVoix()
    qapp.processEvents()

    def agir():
        dialogue = QApplication.activeModalWidget()
        assert isinstance(dialogue, QDialog)
        selecteur = dialogue.findChild(SelecteurCategories)
        assert selecteur is not None
        trouve = False
        for i in range(selecteur.arbre.topLevelItemCount()):
            parent = selecteur.arbre.topLevelItem(i)
            for j in range(parent.childCount()):
                enfant = parent.child(j)
                if enfant.text(0) == "Chanté":
                    enfant.setCheckState(0, Qt.CheckState.Checked)
                    trouve = True
        assert trouve
        for bouton in dialogue.findChildren(QPushButton):
            if bouton.text() == "Choisir":
                bouton.click()
                return
        raise AssertionError("Choisir")

    QTimer.singleShot(0, agir)
    for bouton in carte.facon.findChildren(QPushButton):
        if bouton.text() == "Choisir":
            bouton.click()
            break
    else:
        raise AssertionError("Choisir")
    qapp.processEvents()
    assert carte.facon.valeurs() == ["Chanté"]
    carte.close()
    qapp.processEvents()


def _coin(widget, repere, bas: bool = False):
    rect = widget.rect()
    point = rect.bottomLeft() if bas else rect.topLeft()
    return widget.mapTo(repere, point)


def test_la_barre_aligne_les_boutons_et_la_case(qapp):
    panneau = PanneauAssistant()
    panneau.resize(720, 640)
    panneau.show()
    qapp.processEvents()
    envoyer = panneau.zone_saisie.bouton
    autres = panneau.zone_saisie.bouton_autres
    case = panneau.case_questions
    libelle = panneau.libelle_questions
    assert envoyer.text() == "Envoyer"
    assert autres.text() == "Autres questions"
    assert libelle.text() == "Questions avant d'écrire"
    assert case.text() == "Me poser des questions avant d'écrire"

    widgets = (envoyer, autres, case, libelle)
    hauteurs = [widget.height() for widget in widgets]
    assert max(hauteurs) == min(hauteurs)
    assert hauteurs[0] >= 36
    ys = [_coin(widget, panneau).y() for widget in widgets]
    assert max(ys) - min(ys) <= 2
    xs = [_coin(widget, panneau).x() for widget in widgets]
    assert xs[0] < xs[1] < xs[2] < xs[3]

    hauteur_large = autres.height()
    panneau.resize(420, 640)
    qapp.processEvents()
    assert autres.height() == hauteur_large
    assert envoyer.height() == hauteur_large
    assert case.height() == hauteur_large
    assert libelle.height() == hauteur_large
    ecart = panneau.zone_saisie.y() - (panneau.zone.y() + panneau.zone.height())
    assert 0 <= ecart <= 16
    assert _coin(case, panneau).y() >= _coin(panneau.zone_saisie.saisie, panneau, bas=True).y()
    panneau.close()
    qapp.processEvents()
