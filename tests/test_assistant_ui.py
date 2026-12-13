"""Onglet Assistant. Faux transport, aucun appel réseau."""

import json

import pytest

from suno_prompt.core.catalogues import fournisseurs, obtenir_fournisseur
from suno_prompt.core.cout import calculer_cout
from suno_prompt.providers.erreurs import ErreurTransport
from suno_prompt.storage.reglages import Reglages, lire_plafond
from suno_prompt.ui.apercu import formater_cout

from .test_fenetre import TransportMemoire, _attendre, _fenetre, _relacher, _repondre_message


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application

FOURNISSEURS = ("DeepSeek", "OpenAI", "Groq", "OpenRouter", "xAI")


def _proposition():
    return {
        "message": "Voilà une piste.",
        "questions": ["La langue ?", "La durée ?", "La voix ?", "Encore une ?"],
        "proposition": {
            "theme": "brume sur le quai",
            "styles": ["Techno"],
            "tempo_bpm": 132,
            "audace": "inventive",
            "langue": "Français",
        },
    }


def _textes(panneau):
    from PySide6.QtWidgets import QLabel

    return [label.text() for label in panneau.findChildren(QLabel)]


def test_plafond_vide_et_ancienne_session(tmp_path):
    assert lire_plafond("") is None
    assert lire_plafond("  ") is None
    assert lire_plafond("abc") is None
    assert lire_plafond("-1") is None
    assert lire_plafond("0,02") == pytest.approx(0.02)
    reglages = Reglages(tmp_path)
    assert reglages.fournisseur_assistant() == "DeepSeek"
    assert reglages.plafond_morceau() is None
    assert reglages.masquer_avertissement_cout() is False
    reglages.definir_fournisseur_assistant("OpenAI")
    reglages.definir_plafond_morceau("0,5")
    reglages.definir_masquer_avertissement_cout(True)
    reglages.enregistrer()
    relu = Reglages(tmp_path)
    assert relu.fournisseur_assistant() == "OpenAI"
    assert relu.plafond_morceau() == pytest.approx(0.5)
    assert relu.masquer_avertissement_cout() is True
    ancienne = Reglages(tmp_path)
    del ancienne.donnees["fournisseur_assistant"]
    del ancienne.donnees["plafond_morceau"]
    del ancienne.donnees["masquer_avertissement_cout"]
    assert ancienne.fournisseur_assistant() == "DeepSeek"
    assert ancienne.plafond_morceau() is None
    assert ancienne.masquer_avertissement_cout() is False


def test_onglet_fournisseurs_et_choix_memorise(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    onglets = fenetre.compositeur.onglets_forme
    assert onglets.tabText(0) == "Assistant"
    combo = fenetre.compositeur.assistant.combo
    assert [combo.itemText(i) for i in range(combo.count())] == list(FOURNISSEURS)
    assert combo.currentText() == "DeepSeek"
    assert list(fournisseurs()) == list(FOURNISSEURS)
    combo.setCurrentText("OpenAI")
    fenetre.compositeur.combo_fournisseur.setCurrentText("Groq")
    qapp.processEvents()
    assert fenetre.compositeur.assistant.fournisseur() == "OpenAI"
    assert fenetre.compositeur.fournisseur() == "Groq"
    fenetre.close()
    qapp.processEvents()

    suivante = _fenetre(qapp, tmp_path, TransportMemoire())
    assert suivante.compositeur.assistant.fournisseur() == "OpenAI"
    assert suivante.compositeur.fournisseur() == "Groq"
    suivante.close()
    qapp.processEvents()


def test_carte_cout_questions_et_pas_de_generation(qapp, tmp_path):
    transport = TransportMemoire().preparer(json.dumps(_proposition(), ensure_ascii=False))
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("fais au mieux")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: panneau.carte() is not None)
    textes = "\n".join(_textes(panneau))
    assert "Voilà une piste." in textes
    assert "Encore une ?" in textes
    assert textes.count("La langue ?") == 1
    assert "La durée ?" in textes and "La voix ?" in textes
    cout = formater_cout(
        calculer_cout(
            obtenir_fournisseur("DeepSeek"),
            {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
        )
    )
    assert cout in textes
    assert cout in panneau.total.text()
    assert len(transport.requetes) == 1
    assert transport.requetes[0].json_mode is True

    carte = panneau.carte()
    from PySide6.QtWidgets import QCheckBox, QPushButton

    for case in carte.findChildren(QCheckBox):
        if not case.text().startswith("Tempo"):
            case.setChecked(False)
    next(bouton for bouton in carte.findChildren(QPushButton) if bouton.text() == "Appliquer").click()
    qapp.processEvents()
    projet = fenetre.compositeur.lire_projet()
    assert projet.tempo_bpm == 132
    assert projet.theme == "une nuit d'été"
    assert projet.styles == ["Hardstyle"]
    assert projet.audace == "équilibrée"
    assert len(transport.requetes) == 1
    assert "Réglages appliqués" in fenetre.compositeur.banniere.text()
    assert "Générer les prompts" in fenetre.compositeur.banniere.text()
    fenetre.close()
    qapp.processEvents()


def test_ignorer_ne_change_rien(qapp, tmp_path):
    transport = TransportMemoire().preparer(json.dumps(_proposition(), ensure_ascii=False))
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: panneau.carte() is not None)
    from PySide6.QtWidgets import QPushButton

    next(bouton for bouton in panneau.carte().findChildren(QPushButton) if bouton.text() == "Ignorer").click()
    qapp.processEvents()
    assert fenetre.compositeur.lire_projet().theme == "une nuit d'été"
    assert fenetre.compositeur.lire_projet().tempo_bpm == 0
    assert "ignorée" in fenetre.compositeur.banniere.text()
    assert len(transport.requetes) == 1
    fenetre.close()
    qapp.processEvents()


def test_plafond_et_cout_du_morceau(qapp, tmp_path):
    transport = TransportMemoire().preparer("hardstyle").preparer("[Verse]\nbonjour")
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Hardstyle"])
    fenetre.compositeur.plafond.setText("0")
    vus = []
    _repondre_message("Annuler", vus)
    fenetre.generer()
    qapp.processEvents()
    assert vus == ["Annuler"]
    assert transport.requetes == []
    assert "plafond" in fenetre.compositeur.banniere.text().lower() or vus == ["Annuler"]

    vus.clear()
    _repondre_message("Continuer", vus)
    fenetre.generer()
    assert _attendre(qapp, lambda: "Enregistré automatiquement" in fenetre.compositeur.banniere.text())
    assert vus == ["Continuer"]
    assert len(transport.requetes) == 2
    assert "Coût réel" in fenetre.compositeur.cout_morceau.text()
    assert "DeepSeek" in fenetre.compositeur.cout_morceau.text()
    assert fenetre.compositeur.cout_morceau.isVisible()
    fenetre.close()
    qapp.processEvents()


def test_annuler_la_reponse(qapp, tmp_path):
    import threading

    class TransportBloquant:
        def __init__(self):
            self.requetes = []
            self._ferme = threading.Event()

        def fermer(self):
            self._ferme.set()

        def envoyer(self, requete):
            self.requetes.append(requete)
            self._ferme.wait(5)
            raise ErreurTransport(status=None, temporaire=False)

    transport = TransportBloquant()
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: bool(transport.requetes))
    fenetre.annuler()
    assert _attendre(qapp, lambda: any("Réponse annulée" in texte for texte in _textes(panneau)))
    assert fenetre.compositeur.lire_projet().theme == "une nuit d'été"
    assert panneau.carte() is None
    fenetre.close()
    qapp.processEvents()


def test_discussion_rouverte(qapp, tmp_path):
    transport = TransportMemoire().preparer(json.dumps(_proposition(), ensure_ascii=False))
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une ballade")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: "Voilà une piste." in "\n".join(_textes(panneau)))
    fenetre.close()
    qapp.processEvents()

    suivante = _fenetre(qapp, tmp_path, TransportMemoire())
    textes = "\n".join(_textes(suivante.compositeur.assistant))
    assert "une ballade" in textes
    assert "Voilà une piste." in textes
    suivante.close()
    qapp.processEvents()


def test_cle_manquante(qapp, tmp_path):
    transport = TransportMemoire().preparer("ne doit pas partir")
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.assistant.combo.setCurrentText("Groq")
    qapp.processEvents()
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    qapp.processEvents()
    textes = "\n".join(_textes(panneau))
    assert "Clé API introuvable" in textes
    assert "Groq" in textes
    assert transport.requetes == []
    lien = next(label for label in panneau.findChildren(type(panneau.total)) if label.objectName() == "lien_parametres")
    _relacher(lien)
    qapp.processEvents()
    assert fenetre.onglets.currentWidget() is fenetre.parametres
    assert fenetre.parametres.choix_fournisseur.currentText() == "Groq"
    fenetre.close()
    qapp.processEvents()


def test_avertissement_xai_une_fois(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    vus = []
    _repondre_message("Annuler", vus)
    fenetre.compositeur.assistant.combo.setCurrentText("xAI")
    qapp.processEvents()
    assert vus == ["Annuler"]
    assert fenetre.compositeur.assistant.fournisseur() == "DeepSeek"
    assert fenetre.compositeur.fournisseur() == "DeepSeek"

    vus.clear()
    _repondre_message("Continuer", vus)
    fenetre.compositeur.assistant.combo.setCurrentText("xAI")
    qapp.processEvents()
    assert vus == ["Continuer"]
    assert fenetre.compositeur.assistant.fournisseur() == "xAI"
    assert fenetre.compositeur.fournisseur() == "DeepSeek"

    vus.clear()
    _repondre_message("Annuler", vus)
    fenetre.compositeur.assistant.combo.setCurrentText("OpenAI")
    qapp.processEvents()
    fenetre.compositeur.assistant.combo.setCurrentText("xAI")
    qapp.processEvents()
    assert vus == []
    assert fenetre.compositeur.assistant.fournisseur() == "xAI"
    fenetre.close()
    qapp.processEvents()


def test_ne_plus_demander_est_memorise(qapp, tmp_path):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    def accepter():
        def agir():
            boite = QApplication.activeModalWidget()
            if isinstance(boite, QMessageBox) and boite.checkBox() is not None:
                boite.checkBox().setChecked(True)
                for bouton in boite.buttons():
                    if bouton.text() == "Continuer":
                        bouton.click()
                        return

        QTimer.singleShot(0, agir)

    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    accepter()
    fenetre.compositeur.combo_fournisseur.setCurrentText("xAI")
    qapp.processEvents()
    assert fenetre.compositeur.fournisseur() == "xAI"
    assert fenetre.compositeur.assistant.fournisseur() == "DeepSeek"
    assert Reglages(tmp_path).masquer_avertissement_cout() is True
    fenetre.close()
    qapp.processEvents()

    suivante = _fenetre(qapp, tmp_path, TransportMemoire())
    vus = []
    _repondre_message("Annuler", vus)
    suivante.compositeur.assistant.combo.setCurrentText("xAI")
    qapp.processEvents()
    assert vus == []
    assert suivante.compositeur.assistant.fournisseur() == "xAI"
    suivante.close()
    qapp.processEvents()


def test_page_assistant_tient_dans_960(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path, TransportMemoire())
    fenetre.resize(960, 640)
    fenetre.compositeur.onglets_forme.setCurrentIndex(0)
    qapp.processEvents()
    bouton = fenetre.compositeur.assistant.zone_saisie.bouton
    saisie = fenetre.compositeur.assistant.zone_saisie.saisie
    assert bouton.isVisible()
    assert saisie.isVisible()
    bas = bouton.mapTo(fenetre, bouton.rect().bottomLeft())
    coin = saisie.mapTo(fenetre, saisie.rect().bottomRight())
    assert 0 <= bas.y() < fenetre.height()
    assert 0 <= coin.x() <= fenetre.width()
    assert 0 <= coin.y() < fenetre.height()
    fenetre.close()
    qapp.processEvents()


def test_ctrl_entree_envoie_sans_generer(qapp, tmp_path):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    transport = TransportMemoire().preparer('{"message": "ok", "questions": [], "proposition": null}')
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.champ_theme.setPlainText("une nuit d'été")
    fenetre.compositeur.styles.definir(["Pop"])
    saisie = fenetre.compositeur.assistant.zone_saisie.saisie
    saisie.setPlainText("bonjour")
    saisie.setFocus()
    qapp.processEvents()
    evenement = QKeyEvent(
        QEvent.Type.KeyPress,
        Qt.Key.Key_Return,
        Qt.KeyboardModifier.ControlModifier,
    )
    qapp.notify(qapp.focusWidget() or saisie, evenement)
    assert _attendre(qapp, lambda: bool(transport.requetes))
    assert len(transport.requetes) == 1
    assert transport.requetes[0].json_mode is True
    assert fenetre.compositeur.lire_projet().theme == "une nuit d'été"
    fenetre.close()
    qapp.processEvents()


def test_le_fil_revient_a_la_ligne_dans_un_panneau_de_450(qapp):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QLabel, QWidget

    from suno_prompt.core.assistant import Changement
    from suno_prompt.ui.assistant import PanneauAssistant

    panneau = PanneauAssistant()
    panneau.resize(700, 640)
    panneau.show()
    qapp.processEvents()
    message = (
        "Le reste reste identique, tempo compris. "
        + "Les indications suivantes restent en place. " * 6
    )
    assert "\n" not in message
    panneau.ajouter_reponse(
        SimpleNamespace(
            reponse=SimpleNamespace(
                message=message,
                questions=[],
                proposition=None,
                retouche=None,
            ),
            avertissements=[],
            cout_usd=None,
            fournisseur="",
            modele="",
            usage=None,
        )
    )
    longue = "n" * 300
    assert "\n" not in longue
    panneau.montrer_carte(
        [Changement("theme", "court", longue, "Thème : court → " + longue)]
    )
    panneau.resize(450, 640)
    qapp.processEvents()
    qapp.processEvents()

    def verifier() -> None:
        vue = panneau.zone.viewport()
        assert vue.width() > 0
        assert panneau.zone.horizontalScrollBar().maximum() == 0
        assert not panneau.zone.horizontalScrollBar().isVisible()
        fil = panneau.zone.widget()
        for widget in fil.findChildren(QWidget):
            if widget.isHidden() or widget.width() <= 0:
                continue
            droite = widget.mapTo(vue, widget.rect().topRight())
            assert droite.x() <= vue.width() + 2
        trouves = []
        for label in fil.findChildren(QLabel):
            if longue not in label.text() and "tempo compris" not in label.text():
                continue
            trouves.append(label)
            assert label.wordWrap()
            assert label.width() <= vue.width()
            assert label.height() + 4 >= label.heightForWidth(max(label.width(), 1))
        assert len(trouves) >= 2

    verifier()
    panneau.close()
    qapp.processEvents()


def _carte(qapp, libelle: str):
    from suno_prompt.core.assistant import Changement
    from suno_prompt.ui.assistant import PanneauAssistant

    panneau = PanneauAssistant()
    panneau.resize(480, 320)
    panneau.show()
    qapp.processEvents()
    panneau.montrer_carte([Changement("theme", "court", "long", libelle)])
    qapp.processEvents()
    return panneau


def test_la_coche_de_la_carte_reste_visible(qapp):
    from PySide6.QtWidgets import QCheckBox

    libelle = "Thème : court → long"
    panneau = _carte(qapp, libelle)
    case = panneau.carte().findChild(QCheckBox)
    assert case is not None
    assert case.text() == libelle
    assert case.isChecked()
    assert "transparent" not in case.styleSheet()
    assert case.width() > 0 and case.height() > 0
    case.repaint()
    qapp.processEvents()
    cochee = case.grab().toImage()
    case.setChecked(False)
    case.repaint()
    qapp.processEvents()
    vide = case.grab().toImage()
    assert cochee.width() > 0 and cochee.height() > 0
    assert any(
        cochee.pixel(x, y) != vide.pixel(x, y)
        for y in range(cochee.height())
        for x in range(cochee.width())
    )
    panneau.close()
    qapp.processEvents()


def test_un_clic_sur_le_texte_de_la_ligne_inverse_la_case(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox, QLabel

    libelle = "Thème : court → long"
    panneau = _carte(qapp, libelle)
    case = panneau.carte().findChild(QCheckBox)
    ligne = next(
        label
        for label in panneau.carte().findChildren(QLabel)
        if label.objectName() == "ligne_changement"
    )
    assert case.isChecked()
    assert libelle in ligne.text()
    QTest.mouseClick(ligne, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert case.isChecked() is False
    panneau.close()
    qapp.processEvents()


def test_le_champ_theme_revient_a_sa_hauteur_de_depart(qapp):
    from suno_prompt.ui.compositeur import ChampTheme

    champ = ChampTheme()
    champ.resize(480, 80)
    champ.show()
    qapp.processEvents()
    qapp.processEvents()
    assert champ.height() == 80
    champ.setPlainText(("ligne de theme assez longue " * 8 + "\n") * 12)
    qapp.processEvents()
    assert 80 < champ.height() <= 200
    champ.setPlainText("court")
    qapp.processEvents()
    assert champ.height() == 80
    champ.close()
    qapp.processEvents()


def _question(ident, texte, choix, plusieurs=False):
    return {
        "id": ident,
        "sujet": ident,
        "question": texte,
        "choix": list(choix),
        "plusieurs": plusieurs,
        "champ": "",
    }


def _resultat_questions(questions, message="Je résume.", etape="questions"):
    from types import SimpleNamespace

    from suno_prompt.core.assistant import lire_reponse_assistant

    charge = {
        "message": message,
        "etape": etape,
        "questions": questions,
        "proposition": None,
    }
    return SimpleNamespace(
        reponse=lire_reponse_assistant(json.dumps(charge, ensure_ascii=False)),
        avertissements=[],
        cout_usd=None,
        fournisseur="",
        modele="",
        usage=None,
    )


def _panneau_questions(qapp, questions):
    from suno_prompt.ui.assistant import PanneauAssistant

    panneau = PanneauAssistant()
    panneau.resize(700, 640)
    panneau.show()
    qapp.processEvents()
    panneau.ajouter_reponse(_resultat_questions(questions))
    qapp.processEvents()
    return panneau


def _carte_questions(panneau):
    from PySide6.QtWidgets import QFrame

    return panneau.findChild(QFrame, "carte_questions")


def test_les_cinq_questions_sont_affichees_avec_leurs_choix(qapp):
    from PySide6.QtWidgets import QAbstractButton, QLabel

    from suno_prompt.ui.assistant import BlocQuestion

    choix = [f"Choix {index} assez net" for index in range(5)]
    questions = [
        _question(f"q{index}", f"Question {index} ?", choix, index == 4)
        for index in range(1, 6)
    ]
    panneau = _panneau_questions(qapp, questions)
    blocs = panneau.findChildren(BlocQuestion)
    assert len(blocs) == 5
    textes = "\n".join(_textes(panneau))
    assert "Questions :" not in textes
    for index, bloc in enumerate(blocs, start=1):
        titre = bloc.findChild(QLabel, "texte_question")
        assert titre.text().startswith(f"{index}. Question {index} ?")
        boutons = [bouton.text() for bouton in bloc.findChildren(QAbstractButton)]
        assert boutons[-2:] == ["Autre", "L'assistant décide"] or {
            "Autre",
            "L'assistant décide",
        }.issubset(boutons)
        for option in choix:
            assert option in boutons
    assert panneau.carte() is None
    panneau.close()
    qapp.processEvents()


def test_les_choix_uniques_multiples_et_le_texte_libre(qapp):
    from PySide6.QtWidgets import QLineEdit, QPushButton, QRadioButton

    from suno_prompt.core.assistant import formater_reponses
    from suno_prompt.ui.assistant import BlocQuestion

    questions = [
        _question("energie", "Quelle énergie ?", ["Calme", "Vif"]),
        _question("voix", "Qui entre ?", ["Alto", "Basse", "Tenor"], True),
        _question("detail", "Un détail ?", []),
    ]
    panneau = _panneau_questions(qapp, questions)
    carte = _carte_questions(panneau)
    blocs = carte.findChildren(BlocQuestion)
    unique, multiple, libre = blocs

    calme = next(bouton for bouton in unique.findChildren(QRadioButton) if bouton.text() == "Calme")
    vif = next(bouton for bouton in unique.findChildren(QRadioButton) if bouton.text() == "Vif")
    calme.setChecked(True)
    vif.setChecked(True)
    qapp.processEvents()
    assert vif.isChecked()
    assert calme.isChecked() is False

    cases = {
        bouton.text(): bouton
        for bouton in multiple.findChildren(type(panneau.case_questions))
        if bouton.text()
    }
    cases["Alto"].setChecked(True)
    cases["Basse"].setChecked(True)
    qapp.processEvents()
    assert cases["Alto"].isChecked() and cases["Basse"].isChecked()
    cases["L'assistant décide"].setChecked(True)
    qapp.processEvents()
    assert cases["L'assistant décide"].isChecked()
    assert cases["Alto"].isChecked() is False
    assert cases["Basse"].isChecked() is False
    cases["Tenor"].setChecked(True)
    qapp.processEvents()
    assert cases["Tenor"].isChecked()
    assert cases["L'assistant décide"].isChecked() is False

    autre = next(bouton for bouton in unique.findChildren(QRadioButton) if bouton.text() == "Autre")
    champ = unique.findChild(QLineEdit, "champ_libre")
    assert champ.isVisible() is False
    autre.setChecked(True)
    qapp.processEvents()
    assert champ.isVisible()
    champ.setText("« note brute »")
    assert not any(
        bouton.text() == "Autre" for bouton in libre.findChildren(QRadioButton)
    )
    champ_libre = libre.findChild(QLineEdit, "champ_libre")
    assert champ_libre.isVisible()
    champ_libre.setText("  tel quel  ")

    vus = []
    panneau.envoyer.connect(vus.append)
    carte.findChild(QPushButton, "bouton_envoyer_reponses").click()
    qapp.processEvents()
    assert vus == [
        formater_reponses(
            carte._questions,
            ["« note brute »", ["Tenor"], "  tel quel  "],
        )
    ]
    assert "« note brute »" in vus[0]
    assert "  tel quel  " in vus[0]
    assert carte.findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is False
    assert vif.isEnabled() is False
    panneau.close()
    qapp.processEvents()


def test_envoyer_sans_reponse_laisse_decider(qapp):
    from PySide6.QtWidgets import QPushButton

    from suno_prompt.core.assistant import CHOIX_DECIDE, formater_reponses

    questions = [
        _question("energie", "Quelle énergie ?", ["Calme", "Vif"]),
        _question("detail", "Un détail ?", []),
    ]
    panneau = _panneau_questions(qapp, questions)
    carte = _carte_questions(panneau)
    vus = []
    panneau.envoyer.connect(vus.append)
    carte.findChild(QPushButton, "bouton_envoyer_reponses").click()
    qapp.processEvents()
    assert vus == [formater_reponses(carte._questions, ["", ""])]
    assert vus[0].count(CHOIX_DECIDE) == 2
    panneau.close()
    qapp.processEvents()


def test_ecrire_maintenant_envoie_le_message_et_coupe_les_questions(qapp, tmp_path):
    from suno_prompt.core.assistant import message_ecrire_maintenant

    charge = {
        "message": "Je résume.",
        "etape": "questions",
        "questions": [_question("energie", "Quelle énergie ?", ["Calme", "Vif"])],
        "proposition": None,
    }
    suite = {"message": "Voilà.", "questions": [], "proposition": {"theme": "brume"}}
    transport = TransportMemoire().preparer(json.dumps(charge, ensure_ascii=False)).preparer(
        json.dumps(suite, ensure_ascii=False)
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    assert panneau.questions_avant_ecrire() is True
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: _carte_questions(panneau) is not None)
    from PySide6.QtWidgets import QPushButton

    _carte_questions(panneau).findChild(QPushButton, "bouton_ecrire_maintenant").click()
    assert _attendre(qapp, lambda: len(transport.requetes) == 2)
    systeme = transport.requetes[1].messages[0]["content"]
    assert transport.requetes[1].messages[-1]["content"] == message_ecrire_maintenant()
    assert "Propose directement : décide toi-même" in systeme
    assert "Avant d'écrire, assure-toi de comprendre" not in systeme
    assert panneau.questions_avant_ecrire() is True
    assert _carte_questions(panneau).findChild(QPushButton, "bouton_ecrire_maintenant").isEnabled() is False
    fenetre.close()
    qapp.processEvents()


def test_la_carte_se_fige_apres_un_message_libre(qapp):
    from PySide6.QtWidgets import QPushButton

    panneau = _panneau_questions(
        qapp, [_question("energie", "Quelle énergie ?", ["Calme", "Vif"])]
    )
    carte = _carte_questions(panneau)
    panneau.zone_saisie.saisie.setPlainText("je précise autrement")
    panneau.zone_saisie.bouton.click()
    qapp.processEvents()
    assert carte.findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is False
    assert carte.findChild(QPushButton, "bouton_ecrire_maintenant").isEnabled() is False
    panneau.close()
    qapp.processEvents()


def test_la_carte_est_inactive_pendant_l_attente(qapp):
    from PySide6.QtWidgets import QPushButton

    panneau = _panneau_questions(
        qapp, [_question("energie", "Quelle énergie ?", ["Calme", "Vif"])]
    )
    carte = _carte_questions(panneau)
    panneau.definir_occupe(True)
    qapp.processEvents()
    assert carte.findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is False
    assert panneau.zone_saisie.bouton_autres.isEnabled() is False
    panneau.definir_occupe(False)
    qapp.processEvents()
    assert carte.findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is True
    assert panneau.zone_saisie.bouton_autres.isEnabled() is True
    panneau.close()
    qapp.processEvents()


def test_json_brut_et_reouverture_des_cartes(qapp):
    from PySide6.QtWidgets import QLineEdit, QPushButton, QRadioButton

    from suno_prompt.ui.assistant import PanneauAssistant

    questions = [_question("energie", "Quelle énergie ?", ["Calme", "Vif"])]
    panneau = PanneauAssistant()
    panneau.ajouter_reponse(_resultat_questions(questions))
    brut = json.loads(panneau.historique()[-1]["json_brut"])
    assert brut["etape"] == "questions"
    assert brut["questions"] == [
        {
            "id": "energie",
            "sujet": "energie",
            "question": "Quelle énergie ?",
            "choix": ["Calme", "Vif"],
            "plusieurs": False,
            "champ": "",
        }
    ]
    suite = {
        "message": "Encore un point.",
        "etape": "questions",
        "questions": [_question("tempo", "Quel tempo ?", ["Lent", "Vif"])],
        "proposition": None,
    }
    discussion = {
        "messages": [
            {"role": "user", "texte": "une idée"},
            {
                "role": "assistant",
                "texte": "Je résume.",
                "json_brut": json.dumps(brut, ensure_ascii=False),
            },
            {"role": "user", "texte": "Calme"},
            {
                "role": "assistant",
                "texte": "Encore un point.",
                "json_brut": json.dumps(suite, ensure_ascii=False),
            },
        ]
    }
    panneau.afficher_discussion(discussion)
    qapp.processEvents()
    cartes = panneau.findChildren(type(_carte_questions(panneau)), "carte_questions")
    assert len(cartes) == 2
    assert any(bouton.text() == "Calme" for bouton in cartes[0].findChildren(QRadioButton))
    assert any(bouton.text() == "Vif" for bouton in cartes[1].findChildren(QRadioButton))
    assert cartes[0].findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is False
    assert cartes[1].findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is True

    ancienne = {
        "messages": [
            {
                "role": "assistant",
                "texte": "Je demande.",
                "json_brut": json.dumps(
                    {
                        "message": "Je demande.",
                        "questions": ["Quelle énergie ?"],
                        "proposition": None,
                    },
                    ensure_ascii=False,
                ),
            }
        ]
    }
    panneau.afficher_discussion(ancienne)
    qapp.processEvents()
    carte = _carte_questions(panneau)
    assert carte is not None
    assert carte.findChild(QLineEdit, "champ_libre") is not None
    assert any(bouton.text() == "L'assistant décide" for bouton in carte.findChildren(QRadioButton))
    assert not any(bouton.text() == "Autre" for bouton in carte.findChildren(QRadioButton))
    assert carte.findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is True
    panneau.close()
    qapp.processEvents()


def test_la_case_questions_est_memorisee_et_transmise(qapp, tmp_path):
    transport = TransportMemoire().preparer(
        json.dumps({"message": "ok", "questions": [], "proposition": None}, ensure_ascii=False)
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    case = panneau.case_questions
    assert case.text() == "Me poser des questions avant d'écrire"
    assert case.isChecked()
    panneau.ajouter_utilisateur("une idée déjà là")
    panneau.bouton_nouvelle.click()
    qapp.processEvents()
    assert case.isChecked()
    assert panneau.a_des_messages() is False
    case.setChecked(False)
    qapp.processEvents()
    assert Reglages(tmp_path).questions_avant_ecrire() is False
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: bool(transport.requetes))
    systeme = transport.requetes[0].messages[0]["content"]
    assert "Propose directement : décide toi-même" in systeme
    assert "Avant d'écrire, assure-toi de comprendre" not in systeme
    fenetre.close()
    qapp.processEvents()

    suivante = _fenetre(qapp, tmp_path, TransportMemoire())
    assert suivante.compositeur.assistant.questions_avant_ecrire() is False
    suivante.close()
    qapp.processEvents()


def test_le_bouton_demande_un_tour_de_questions_en_plus(qapp, tmp_path):
    from suno_prompt.core.assistant import message_autres_questions

    charge = {"message": "Je résume.", "questions": [], "proposition": {"theme": "brume"}}
    suite = {"message": "Deux points.", "questions": ["Le tempo ?"], "proposition": None}
    transport = TransportMemoire().preparer(json.dumps(charge, ensure_ascii=False)).preparer(
        json.dumps(suite, ensure_ascii=False)
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    assert panneau.zone_saisie.bouton_autres.text() == "Autres questions"
    assert panneau.zone_saisie.bouton_autres.isEnabled() is False
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: panneau.zone_saisie.bouton_autres.isEnabled())
    panneau.case_questions.setChecked(False)
    qapp.processEvents()
    panneau.zone_saisie.bouton_autres.click()
    assert _attendre(qapp, lambda: len(transport.requetes) == 2)
    systeme = transport.requetes[1].messages[0]["content"]
    assert transport.requetes[1].messages[-1]["content"] == message_autres_questions()
    assert "tour de questions supplémentaire" in systeme
    assert "Avant d'écrire, assure-toi de comprendre" in systeme
    assert "Propose directement : décide toi-même" not in systeme
    assert panneau.questions_avant_ecrire() is False
    fenetre.close()
    qapp.processEvents()


def test_la_carte_revient_a_la_ligne_a_450_et_a_700(qapp):
    from PySide6.QtWidgets import QLabel, QWidget

    choix = [f"Option {index} assez longue pour la ligne" for index in range(5)]
    questions = [
        _question(f"q{index}", f"Question {index} sur un point précis ?", choix)
        for index in range(1, 6)
    ]
    panneau = _panneau_questions(qapp, questions)

    def verifier(largeur: int) -> None:
        panneau.resize(largeur, 640)
        qapp.processEvents()
        qapp.processEvents()
        vue = panneau.zone.viewport()
        assert vue.width() > 0
        assert panneau.zone.horizontalScrollBar().maximum() == 0
        assert not panneau.zone.horizontalScrollBar().isVisible()
        for widget in panneau.zone.widget().findChildren(QWidget):
            if widget.isHidden() or widget.width() <= 0:
                continue
            droite = widget.mapTo(vue, widget.rect().topRight())
            assert droite.x() <= vue.width() + 2
        titres = [
            label
            for label in panneau.findChildren(QLabel, "texte_question")
            if label.isVisible()
        ]
        assert len(titres) == 5
        for label in titres:
            assert label.wordWrap()
            assert label.width() <= vue.width()

    verifier(700)
    verifier(450)
    panneau.close()
    qapp.processEvents()


def test_la_page_assistant_avec_la_carte_tient_sans_defilement_horizontal(qapp, tmp_path):
    from PySide6.QtWidgets import QScrollArea

    choix = ["Calme", "Vif", "Large", "Court", "Médian"]
    charge = {
        "message": "Je résume l'idée.",
        "etape": "questions",
        "questions": [
            _question(f"q{index}", f"Question {index} ?", choix, index == 2)
            for index in range(1, 4)
        ],
        "proposition": None,
    }
    transport = TransportMemoire().preparer(json.dumps(charge, ensure_ascii=False))
    fenetre = _fenetre(qapp, tmp_path, transport)
    fenetre.compositeur.onglets_forme.setCurrentIndex(0)
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: _carte_questions(panneau) is not None)

    def verifier(largeur: int, hauteur: int) -> None:
        fenetre.resize(largeur, hauteur)
        qapp.processEvents()
        qapp.processEvents()
        zone_page = panneau.parentWidget()
        while zone_page is not None and not isinstance(zone_page, QScrollArea):
            zone_page = zone_page.parentWidget()
        assert zone_page is not None
        assert zone_page.horizontalScrollBar().maximum() == 0
        assert panneau.zone.horizontalScrollBar().maximum() == 0
        for widget in (
            panneau.case_questions,
            panneau.zone_saisie.bouton,
            panneau.zone_saisie.bouton_autres,
            panneau.zone_saisie.saisie,
        ):
            assert widget.isVisible()
            coin = widget.mapTo(fenetre, widget.rect().bottomRight())
            assert 0 <= coin.x() <= fenetre.width()
            assert 0 <= coin.y() < fenetre.height()

    verifier(960, 640)
    verifier(1280, 720)
    fenetre.close()
    qapp.processEvents()


def test_le_tour_en_plus_propose_encore_apres_reouverture(qapp, tmp_path):
    from suno_prompt.core.prompts import messages_assistant
    from suno_prompt.storage.conversations import derniere_conversation

    proposition = {"message": "Je résume.", "questions": [], "proposition": {"theme": "brume"}}
    suite = {"message": "Deux points.", "questions": ["Le tempo ?"], "proposition": None}
    transport = TransportMemoire().preparer(json.dumps(proposition, ensure_ascii=False)).preparer(
        json.dumps(suite, ensure_ascii=False)
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: panneau.zone_saisie.bouton_autres.isEnabled())
    panneau.zone_saisie.bouton_autres.click()
    assert _attendre(qapp, lambda: "Deux points." in "\n".join(_textes(panneau)))
    assert panneau.historique()[-1]["tour_supplementaire"] is True
    avant = messages_assistant(
        panneau.historique(), fenetre.compositeur.lire_projet(), "la suite"
    )[0]["content"]
    assert "Propose directement : décide toi-même" in avant
    _nom, data = derniere_conversation(tmp_path / "conversations")
    assert "tour_supplementaire" not in data["messages"][1]
    assert data["messages"][3]["tour_supplementaire"] is True
    fenetre.close()
    qapp.processEvents()

    suivi = TransportMemoire().preparer(
        json.dumps(
            {"message": "Voilà.", "questions": [], "proposition": {"theme": "brume"}},
            ensure_ascii=False,
        )
    )
    suivante = _fenetre(qapp, tmp_path, suivi)
    panneau = suivante.compositeur.assistant
    assert panneau.historique()[-1].get("tour_supplementaire") is True
    panneau.afficher_discussion(
        {
            "messages": [
                {"role": "user", "texte": "ancienne"},
                {
                    "role": "assistant",
                    "texte": "piste ancienne",
                    "json_brut": json.dumps(
                        {
                            "message": "piste ancienne",
                            "questions": ["Quoi ?"],
                            "proposition": None,
                        },
                        ensure_ascii=False,
                    ),
                },
            ]
        }
    )
    qapp.processEvents()
    textes = "\n".join(_textes(panneau))
    assert "ancienne" in textes
    assert "piste ancienne" in textes
    assert "tour_supplementaire" not in panneau.historique()[-1]
    suivante.close()
    qapp.processEvents()

    suivante = _fenetre(qapp, tmp_path, suivi)
    panneau = suivante.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("la suite")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: len(suivi.requetes) == 1)
    systeme = suivi.requetes[0].messages[0]["content"]
    assert "Propose directement : décide toi-même" in systeme
    assert "Avant d'écrire, assure-toi de comprendre" not in systeme
    suivante.close()
    qapp.processEvents()


def test_un_echec_ou_une_annulation_oublie_le_tour_en_plus(qapp, tmp_path):
    import threading

    from suno_prompt.providers.erreurs import ErreurIA, ErreurTransport
    from suno_prompt.providers.transport import ReponseBrute
    from tests.fakes import FauxTransport

    proposition = json.dumps(
        {"message": "Je résume.", "questions": [], "proposition": {"theme": "brume"}},
        ensure_ascii=False,
    )
    suite = json.dumps(
        {"message": "Deux points.", "questions": ["Le tempo ?"], "proposition": None},
        ensure_ascii=False,
    )
    transport = FauxTransport().preparer(proposition).preparer(suite)
    transport.erreurs = [None, ErreurIA("panne de test"), None]
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: panneau.zone_saisie.bouton_autres.isEnabled())
    panneau.zone_saisie.bouton_autres.click()
    assert _attendre(qapp, lambda: any("panne de test" in texte for texte in _textes(panneau)))
    assert fenetre._autres_en_cours is False
    panneau.zone_saisie.saisie.setPlainText("une suite")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: len(transport.requetes) == 3)
    systeme = transport.requetes[2].messages[0]["content"]
    assert "C'est le premier tour" in systeme
    assert "tour de questions supplémentaire" not in systeme
    assert "Propose directement : décide toi-même" not in systeme
    assert _attendre(qapp, lambda: panneau.historique()[-1].get("role") == "assistant" and "Deux points." in panneau.historique()[-1].get("texte", ""))
    assert "tour_supplementaire" not in panneau.historique()[-1]
    fenetre.close()
    qapp.processEvents()

    class TransportAnnulable:
        def __init__(self):
            self.requetes = []
            self._textes = []
            self._bloquer = False
            self._ferme = threading.Event()

        def preparer(self, texte):
            self._textes.append(texte)
            return self

        def bloquer_ensuite(self):
            self._bloquer = True

        def fermer(self):
            self._ferme.set()

        def envoyer(self, requete):
            self.requetes.append(requete)
            if self._bloquer:
                self._bloquer = False
                self._ferme.wait(5)
                raise ErreurTransport(status=None, temporaire=False)
            texte = self._textes.pop(0) if self._textes else "reponse"
            return ReponseBrute(
                texte=texte,
                prompt_tokens=10,
                completion_tokens=5,
                total_tokens=15,
                finish_reason="stop",
                usage_present=True,
            )

    transport = TransportAnnulable().preparer(proposition).preparer(suite)
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: panneau.zone_saisie.bouton_autres.isEnabled())
    transport.bloquer_ensuite()
    panneau.zone_saisie.bouton_autres.click()
    assert _attendre(qapp, lambda: len(transport.requetes) == 2)
    fenetre.annuler()
    assert _attendre(qapp, lambda: any("Réponse annulée" in texte for texte in _textes(panneau)))
    assert _attendre(qapp, lambda: panneau.zone_saisie.bouton.isEnabled())
    assert fenetre._autres_en_cours is False
    panneau.zone_saisie.saisie.setPlainText("une suite")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: len(transport.requetes) == 3)
    systeme = transport.requetes[2].messages[0]["content"]
    assert "C'est le premier tour" in systeme
    assert "Propose directement : décide toi-même" not in systeme
    assert _attendre(
        qapp,
        lambda: panneau.historique()[-1].get("role") == "assistant"
        and "Deux points." in panneau.historique()[-1].get("texte", ""),
    )
    assert "tour_supplementaire" not in panneau.historique()[-1]
    fenetre.close()
    qapp.processEvents()


def test_la_carte_revit_si_l_envoi_n_a_pas_lieu(qapp, tmp_path):
    from PySide6.QtWidgets import QFrame, QLineEdit, QPushButton, QRadioButton, QWidget

    premiere = {
        "message": "Je résume.",
        "etape": "questions",
        "questions": [_question("energie", "Quelle énergie ?", ["Calme", "Vif"])],
        "proposition": None,
    }
    seconde = {
        "message": "Encore un point.",
        "etape": "questions",
        "questions": [
            _question("tempo", "Quel tempo ?", ["Lent", "Vif"]),
            _question("detail", "Un détail ?", []),
        ],
        "proposition": None,
    }
    transport = TransportMemoire().preparer(json.dumps(premiere, ensure_ascii=False)).preparer(
        json.dumps(seconde, ensure_ascii=False)
    )
    fenetre = _fenetre(qapp, tmp_path, transport)
    panneau = fenetre.compositeur.assistant
    panneau.zone_saisie.saisie.setPlainText("une idée")
    panneau.zone_saisie.bouton.click()
    assert _attendre(qapp, lambda: _carte_questions(panneau) is not None)
    _carte_questions(panneau).findChild(QPushButton, "bouton_envoyer_reponses").click()
    assert _attendre(qapp, lambda: len(panneau.findChildren(QFrame, "carte_questions")) == 2)
    cartes = panneau.findChildren(QFrame, "carte_questions")
    lent = next(bouton for bouton in cartes[1].findChildren(QRadioButton) if bouton.text() == "Lent")
    lent.setChecked(True)
    blocs = cartes[1].findChildren(QWidget, "bloc_question")
    champ = blocs[1].findChild(QLineEdit, "champ_libre")
    champ.setText("« note brute »")
    panneau.combo.setCurrentText("Groq")
    qapp.processEvents()

    def carte_prete() -> bool:
        return (
            lent.isChecked()
            and champ.text() == "« note brute »"
            and cartes[1].findChild(QPushButton, "bouton_envoyer_reponses").isEnabled()
            and cartes[0].findChild(QPushButton, "bouton_envoyer_reponses").isEnabled() is False
        )

    cartes[1].findChild(QPushButton, "bouton_envoyer_reponses").click()
    qapp.processEvents()
    assert len(transport.requetes) == 2
    assert carte_prete()
    assert "Clé API introuvable" in "\n".join(_textes(panneau))

    cartes[1].findChild(QPushButton, "bouton_ecrire_maintenant").click()
    qapp.processEvents()
    assert len(transport.requetes) == 2
    assert carte_prete()

    panneau.zone_saisie.saisie.setPlainText("je précise autrement")
    panneau.zone_saisie.bouton.click()
    qapp.processEvents()
    assert len(transport.requetes) == 2
    assert panneau.zone_saisie.saisie.toPlainText() == "je précise autrement"
    assert carte_prete()
    fenetre.close()
    qapp.processEvents()


def _images_differentes(gauche, droite) -> bool:
    if gauche.size() != droite.size():
        return True
    return any(
        gauche.pixel(x, y) != droite.pixel(x, y)
        for y in range(gauche.height())
        for x in range(gauche.width())
    )


def test_le_champ_et_la_case_questions_sont_separes(qapp):
    from PySide6.QtWidgets import QFrame, QWidget

    from suno_prompt.ui.assistant import PanneauAssistant

    panneau = PanneauAssistant()
    saisie = panneau.zone_saisie.saisie
    assert saisie.minimumHeight() >= 140
    assert saisie.maximumHeight() >= 220
    assert saisie.objectName() == "saisie_assistant"
    assert panneau.findChild(QFrame, "separateur_questions") is None
    assert panneau.findChild(QWidget, "bandeau_questions") is None
    assert panneau.case_questions.parentWidget() is panneau.zone_saisie
    panneau.resize(480, 640)
    panneau.show()
    qapp.processEvents()
    bas_champ = saisie.mapTo(panneau, saisie.rect().bottomLeft()).y()
    haut_case = panneau.case_questions.mapTo(panneau, panneau.case_questions.rect().topLeft()).y()
    assert panneau.zone.y() < panneau.zone_saisie.y()
    assert haut_case >= bas_champ
    panneau.close()
    qapp.processEvents()


def test_le_fil_s_ouvre_au_debut_de_la_derniere_reponse(qapp):
    from PySide6.QtWidgets import QLabel

    from suno_prompt.ui.assistant import PanneauAssistant

    panneau = PanneauAssistant()
    panneau.resize(420, 280)
    panneau.show()
    qapp.processEvents()
    panneau.ajouter_utilisateur("une idée déjà longue " * 12)
    qapp.processEvents()
    message = "\n".join(f"ligne {index} de la réponse" for index in range(30))
    panneau.ajouter_reponse(_resultat_questions([], message=message, etape=""))
    qapp.processEvents()
    qapp.processEvents()
    bulle = panneau.findChild(QLabel, "bulle_assistant")
    assert bulle is not None
    assert "ligne 0 de la réponse" in bulle.text()
    barre = panneau.zone.verticalScrollBar()
    assert barre.maximum() > bulle.y()
    assert barre.value() == bulle.y()
    panneau.close()
    qapp.processEvents()


def test_les_cases_et_les_choix_restent_lisibles_sur_le_theme_sombre(qapp):
    from PySide6.QtWidgets import QCheckBox, QLabel, QRadioButton

    from suno_prompt.ui.theme import appliquer_theme

    avant = qapp.styleSheet()
    appliquer_theme(qapp, "sombre")
    try:
        panneau = _carte(qapp, "Thème : court → long")
        case = panneau.carte().findChild(QCheckBox)
        case.repaint()
        qapp.processEvents()
        cochee = case.grab().toImage()
        case.setChecked(False)
        case.repaint()
        qapp.processEvents()
        vide = case.grab().toImage()
        assert _images_differentes(cochee, vide)
        panneau.close()
        qapp.processEvents()

        questions = [_question("energie", "Quelle énergie ?", ["Calme", "Vif"], True)]
        panneau = _panneau_questions(qapp, questions)
        cases = {
            bouton.text(): bouton
            for bouton in panneau.findChildren(QCheckBox)
            if bouton.text()
        }
        calme = cases["Calme"]
        calme.repaint()
        qapp.processEvents()
        vide = calme.grab().toImage()
        calme.setChecked(True)
        calme.repaint()
        qapp.processEvents()
        cochee = calme.grab().toImage()
        assert _images_differentes(cochee, vide)
        ligne = calme.parentWidget()
        assert ligne.objectName() == "ligne_choix"
        assert ligne.property("coche") is True
        autre = cases["Vif"].parentWidget()
        assert autre.property("coche") is False
        ligne.repaint()
        autre.repaint()
        qapp.processEvents()
        assert _images_differentes(ligne.grab().toImage(), autre.grab().toImage())

        unique = _panneau_questions(
            qapp, [_question("energie", "Quelle énergie ?", ["Calme", "Vif"])]
        )
        bouton = next(
            item for item in unique.findChildren(QRadioButton) if item.text() == "Calme"
        )
        bouton.repaint()
        qapp.processEvents()
        vide = bouton.grab().toImage()
        bouton.setChecked(True)
        bouton.repaint()
        qapp.processEvents()
        assert _images_differentes(vide, bouton.grab().toImage())
        assert bouton.parentWidget().property("coche") is True

        panneau.ajouter_utilisateur("bonjour")
        qapp.processEvents()
        moi = panneau.findChildren(QLabel, "bulle_utilisateur")
        assistant = panneau.findChildren(QLabel, "bulle_assistant")
        assert moi and assistant
        moi[-1].repaint()
        assistant[-1].repaint()
        qapp.processEvents()
        image_moi = moi[-1].grab().toImage()
        image_assistant = assistant[-1].grab().toImage()
        assert image_moi.width() > 4 and image_assistant.width() > 4
        milieu_moi = image_moi.height() // 2
        milieu_assistant = image_assistant.height() // 2
        assert image_moi.pixel(2, milieu_moi) != image_assistant.pixel(2, milieu_assistant)
        unique.close()
        panneau.close()
        qapp.processEvents()
    finally:
        qapp.setStyleSheet(avant)
