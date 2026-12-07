"""La fenêtre de test s'ouvre sans écran."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _detruire_les_fenetres():
    """Détruit les fenêtres encore ouvertes, une fois le test terminé."""
    yield
    import shiboken6
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance()
    if application is None:
        return
    for widget in list(application.topLevelWidgets()):
        if shiboken6.isValid(widget):
            shiboken6.delete(widget)
    application.processEvents()
