"""Vérifications avant tout appel à l'IA."""

from __future__ import annotations

from .modeles import Projet


class ErreurSaisie(Exception):
    def __init__(self, messages: list[str]):
        self.messages = list(messages)
        super().__init__(" ".join(self.messages))


def erreurs_saisie(projet: Projet) -> list[str]:
    erreurs = []
    if not (projet.theme or "").strip():
        erreurs.append("Renseignez le thème de la chanson.")
    if not projet.style_musical().strip():
        erreurs.append("Sélectionnez au moins un style musical.")
    if projet.langue_personnalisee and not (projet.langue or "").strip():
        erreurs.append("Renseignez la langue personnalisée des paroles.")
    elif not (projet.langue or "").strip():
        erreurs.append("Cochez au moins une langue des paroles.")
    return erreurs


def exiger_saisie(projet: Projet) -> None:
    erreurs = erreurs_saisie(projet)
    if erreurs:
        raise ErreurSaisie(erreurs)
