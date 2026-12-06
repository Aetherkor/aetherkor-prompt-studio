"""Point d'entrée du double-clic et de l'exécutable Windows.

PyInstaller lance ce fichier. En développement, le paquet est cherché dans src/.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _ajouter_sources() -> None:
    if getattr(sys, "frozen", False):
        return
    src = Path(__file__).resolve().parent / "src"
    if src.is_dir():
        chemin = str(src)
        if chemin not in sys.path:
            sys.path.insert(0, chemin)


def main() -> int:
    _ajouter_sources()
    from suno_prompt.__main__ import main as lancer

    return lancer()


if __name__ == "__main__":
    raise SystemExit(main())
