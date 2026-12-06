"""Génération dans un fil, pour que la fenêtre reste cliquable."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..core.validation import ErreurSaisie
from ..providers.erreurs import Annulation, ErreurIA


class TacheGeneration(QThread):
    progression = Signal(str)
    terminee = Signal(object)
    echouee = Signal(str)
    annulee = Signal()

    def __init__(self, action):
        super().__init__()
        self._action = action
        self._stop = False

    def demander_arret(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            resultat = self._action(self.progression.emit, lambda: self._stop)
            # L'arrêt peut arriver pendant le dernier appel, déjà terminé et déjà payé.
            self.terminee.emit(resultat)
        except Annulation:
            self.annulee.emit()
        except ErreurSaisie as erreur:
            self.echouee.emit("\n".join(erreur.messages))
        except ErreurIA as erreur:
            self.echouee.emit(erreur.message)
        except Exception as exc:
            if self._stop:
                self.annulee.emit()
            else:
                self.echouee.emit(
                    "Une erreur inattendue est survenue "
                    f"({type(exc).__name__}). Réessayez."
                )
