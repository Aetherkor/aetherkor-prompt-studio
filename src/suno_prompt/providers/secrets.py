"""Clés API : coffre Windows d'abord, fichier .env ensuite."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

SERVICE = "SunoPromptGenerator"


class CoffreMemoire:
    """Coffre de remplacement pour les tests. Rien n'est écrit sur le disque."""

    def __init__(self):
        self._donnees: dict[str, str] = {}

    def lire(self, nom: str) -> str | None:
        return self._donnees.get(nom)

    def ecrire(self, nom: str, valeur: str) -> None:
        self._donnees[nom] = valeur

    def effacer(self, nom: str) -> None:
        self._donnees.pop(nom, None)


class CoffreSysteme:
    """Gestionnaire d'identifiants Windows, via la librairie keyring."""

    def lire(self, nom: str) -> str | None:
        import keyring

        return keyring.get_password(SERVICE, nom)

    def ecrire(self, nom: str, valeur: str) -> None:
        import keyring

        keyring.set_password(SERVICE, nom, valeur)

    def effacer(self, nom: str) -> None:
        import keyring

        try:
            keyring.delete_password(SERVICE, nom)
        except keyring.errors.PasswordDeleteError:
            pass


def lire_fichier_env(chemin: Path) -> dict[str, str]:
    if not Path(chemin).is_file():
        return {}
    valeurs = {}
    for cle, valeur in dotenv_values(chemin).items():
        if cle and valeur:
            valeurs[cle] = valeur
    return valeurs


def appliquer_env(valeurs: dict[str, str], environ: dict | None = None) -> None:
    """Complète l'environnement sans écraser une variable déjà définie."""
    cible = os.environ if environ is None else environ
    for cle, valeur in valeurs.items():
        if cle not in cible and valeur:
            cible[cle] = valeur


def resoudre_cle(nom: str, *, coffre=None, environ: dict | None = None) -> str | None:
    """Le coffre gagne. Sinon la variable d'environnement (souvent remplie par .env)."""
    if coffre is not None:
        try:
            valeur = coffre.lire(nom)
        except Exception:
            valeur = None
        if isinstance(valeur, str) and valeur.strip():
            return valeur.strip()
    source = os.environ if environ is None else environ
    valeur = source.get(nom)
    if isinstance(valeur, str) and valeur.strip():
        return valeur.strip()
    return None
