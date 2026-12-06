"""À propos, icône et dossier du programme. La boîte de dialogue n'est pas ouverte."""

import pytest

from suno_prompt import __version__
from suno_prompt.providers.secrets import CoffreMemoire
from suno_prompt.storage.chemins import dossier_programme
from suno_prompt.ui.a_propos import texte_a_propos
from suno_prompt.ui.icone import chemin_icone


def test_version_reste_0_1_0():
    assert __version__ == "0.1.0"


def test_texte_a_propos_donne_la_version_et_le_dossier(tmp_path):
    texte = texte_a_propos(tmp_path)
    assert "Aetherkor Prompt Studio" in texte
    assert __version__ in texte
    assert str(tmp_path) in texte
    assert "coffre Windows" in texte
    assert "sk-" not in texte
    assert "API_KEY=" not in texte


def test_dossier_programme_trouve_les_catalogues():
    racine = dossier_programme()
    assert (racine / "data" / "styles.json").is_file()
    assert (racine / "assets" / "icone.png").is_file()


def test_icone_png_est_carree():
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    chemin = chemin_icone()
    assert chemin is not None
    assert chemin.suffix == ".png"
    image = QImage(str(chemin))
    assert not image.isNull()
    assert image.width() == 256
    assert image.height() == 256


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def test_le_menu_a_propos_existe_sans_ouvrir_la_boite(qapp, tmp_path):
    from suno_prompt.ui.fenetre import FenetrePrincipale

    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=CoffreMemoire())
    titres = []
    for entree in fenetre.menuBar().actions():
        menu = entree.menu()
        if menu is not None and menu.title() == "Aide":
            titres.extend(action.text() for action in menu.actions())
    assert titres == ["À propos"]
    assert fenetre.action_a_propos.text() == "À propos"
    assert not fenetre.windowIcon().isNull()
    fenetre.close()
    qapp.processEvents()
