"""Place des résultats, libellés et barre du bas. Sans écran et sans appel réseau."""

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea


@pytest.fixture
def qapp():
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


class _TransportMuet:
    def envoyer(self, requete):
        raise AssertionError("aucun appel pendant ce test d'interface")


def _fenetre(qapp, tmp_path, largeur=1280, hauteur=720):
    from suno_prompt.providers.secrets import CoffreMemoire
    from suno_prompt.ui.fenetre import FenetrePrincipale

    fenetre = FenetrePrincipale(
        dossier=tmp_path,
        coffre=CoffreMemoire(),
        transport=_TransportMuet(),
    )
    fenetre.resize(largeur, hauteur)
    fenetre.show()
    qapp.processEvents()
    qapp.processEvents()
    return fenetre


def _milieu_y(widget, repere) -> int:
    return widget.mapTo(repere, widget.rect().center()).y()


def _dans_la_vue(bouton, vue) -> bool:
    if not bouton.isVisible():
        return False
    haut = bouton.mapTo(vue, bouton.rect().topLeft())
    bas = bouton.mapTo(vue, bouton.rect().bottomRight())
    return vue.rect().contains(haut) and vue.rect().contains(bas)


def test_les_resultats_prennent_environ_soixante_pour_cent(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path)
    tailles = fenetre.compositeur.separateur.sizes()
    total = sum(tailles)
    assert total > 0
    assert 0.55 <= tailles[1] / total <= 0.70
    assert "#7c6af7" in qapp.styleSheet()
    fenetre.close()
    qapp.processEvents()


def test_le_separateur_est_retrouve_a_la_session_suivante(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path)
    separateur = fenetre.compositeur.separateur
    largeur = separateur.width()
    separateur.setSizes([int(largeur * 0.55), max(1, largeur - int(largeur * 0.55))])
    qapp.processEvents()
    ratio = fenetre.compositeur.ratio_gauche()
    assert 0.50 <= ratio <= 0.62
    fenetre.close()
    qapp.processEvents()

    suivante = _fenetre(qapp, tmp_path)
    assert abs(suivante.compositeur.ratio_gauche() - ratio) <= 0.04
    suivante.close()
    qapp.processEvents()


def test_les_boutons_copier_restent_visibles_en_1280_par_720(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path)
    resultats = fenetre.compositeur.resultats
    vue = fenetre.compositeur.findChild(QScrollArea, "scroll_resultats").viewport()
    for bouton in (resultats.copier_titre, resultats.copier_paroles, resultats.copier_style):
        assert _dans_la_vue(bouton, vue)
    assert vue.parentWidget().verticalScrollBar().maximum() == 0
    resultats.bloc_traduction.setVisible(True)
    qapp.processEvents()
    for bouton in (resultats.copier_titre, resultats.copier_paroles, resultats.copier_style):
        assert _dans_la_vue(bouton, vue)
    fenetre.close()
    qapp.processEvents()


def test_paroles_et_style_grandissent_avec_la_fenetre(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path)
    resultats = fenetre.compositeur.resultats
    hauteur_paroles = resultats.paroles.height()
    hauteur_style = resultats.style.height()
    fenetre.resize(1280, 980)
    qapp.processEvents()
    qapp.processEvents()
    assert resultats.paroles.height() >= hauteur_paroles + 40
    assert resultats.style.height() >= hauteur_style + 20
    fenetre.close()
    qapp.processEvents()


def test_le_theme_suit_l_ordre_du_parcours(qapp, tmp_path):
    from PySide6.QtWidgets import QGroupBox

    fenetre = _fenetre(qapp, tmp_path)
    compositeur = fenetre.compositeur
    compositeur.onglets_forme.setCurrentIndex(1)
    qapp.processEvents()
    page = compositeur.onglets_forme.widget(1).widget()
    libelle_theme = next(
        label for label in page.findChildren(QLabel) if label.text() == "Thème de la chanson"
    )
    groupe_langue = next(
        groupe for groupe in page.findChildren(QGroupBox) if groupe.title() == "Langue et format"
    )
    libelle_plafond = next(
        label
        for label in page.findChildren(QLabel)
        if "Plafond de coût" in label.text()
    )
    y_theme = libelle_theme.mapTo(page, QPoint(0, 0)).y()
    y_langue = groupe_langue.mapTo(page, QPoint(0, 0)).y()
    y_consigne = compositeur.zone_consigne.mapTo(page, QPoint(0, 0)).y()
    y_plafond = libelle_plafond.mapTo(page, QPoint(0, 0)).y()
    assert y_theme < y_langue < y_consigne < y_plafond
    assert not compositeur.zone_consigne.bascule.isChecked()
    assert not compositeur.bouton_prefill.isVisible()
    assert compositeur.bouton_prefill.text() == "Proposer les réglages"
    compositeur.zone_consigne.bascule.click()
    qapp.processEvents()
    assert compositeur.bouton_prefill.isVisible()
    assert compositeur.brief.isVisible()
    fenetre.close()
    qapp.processEvents()


def test_la_barre_du_bas_tient_sur_une_ligne(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path)
    compositeur = fenetre.compositeur
    repere = compositeur
    ys = [
        _milieu_y(compositeur.combo_fournisseur, repere),
        _milieu_y(compositeur.cle, repere),
        _milieu_y(compositeur.cout_estime, repere),
    ]
    assert max(ys) - min(ys) <= 12
    assert compositeur.cout_estime.text().startswith("Prévision : $")
    assert compositeur.note_prix.isHidden()
    assert "doublé" in compositeur.cout_estime.toolTip()
    assert "Ctrl+Entrée" in compositeur.bouton_generer.toolTip()
    assert "Ctrl+S" in compositeur.bouton_enregistrer.toolTip()
    assert not any(
        "Ctrl+Entrée" in label.text() and not label.isHidden()
        for label in compositeur.findChildren(QLabel)
    )
    fenetre.close()
    qapp.processEvents()


def test_les_boutons_disent_ce_qu_ils_font(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path)
    compositeur = fenetre.compositeur
    assert compositeur.bouton_annuler.text() == "Arrêter la génération"
    assert compositeur.resultats.bouton_annuler_version.text() == "Version précédente"
    assert compositeur.resultats.bouton_retablir_version.text() == "Rétablir la version"
    assert compositeur.bouton_annuler.objectName() != "bouton_annuler_version"
    assert compositeur.bouton_generer.objectName() == "principal"
    assert compositeur.resultats.bouton_tout.objectName() != "principal"
    assert compositeur.bouton_nouveau.objectName() != "principal"
    assert compositeur.bouton_enregistrer.objectName() != "principal"
    fenetre.close()
    qapp.processEvents()


def test_la_cle_se_regle_sans_changer_le_fournisseur_du_morceau(qapp, tmp_path):
    fenetre = _fenetre(qapp, tmp_path)
    textes = [label.text() for label in fenetre.parametres.findChildren(QLabel)]
    assert "Clé et modèle" in textes
    assert "Fournisseur" not in textes
    assert "barre du bas" in fenetre.parametres.choix_fournisseur.toolTip()
    assert fenetre.compositeur.assistant.combo.objectName() == "fournisseur_assistant"
    assert "discussion" in fenetre.compositeur.assistant.combo.toolTip()
    assert fenetre.compositeur.fournisseur() == "DeepSeek"
    fenetre.close()
    qapp.processEvents()
