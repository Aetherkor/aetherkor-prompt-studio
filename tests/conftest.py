"""La fenêtre de test s'ouvre sans écran."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
