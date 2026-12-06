"""Ouvre la fenêtre. Le module s'appelle suno_prompt, avec un tiret bas."""

from __future__ import annotations


def main() -> int:
    try:
        from .ui.app import lancer
    except ImportError as exc:
        if "PySide6" in str(exc):
            print("Le composant graphique n'est pas installé.")
            print("Double-cliquez sur Lancer.bat, ou lancez :")
            print("python -m pip install -r requirements.txt")
            return 1
        raise
    return lancer()


if __name__ == "__main__":
    raise SystemExit(main())
