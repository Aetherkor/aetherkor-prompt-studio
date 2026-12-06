"""Clés API : coffre Windows d'abord, fichier .env ensuite."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

SERVICE = "AetherkorPromptStudio"
SERVICE_ANCIEN = "SunoPromptGenerator"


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


class CoffreWindows:
    """Lit ou écrit un service du coffre Windows. La valeur n'est pas affichée."""

    def lire(self, service: str, nom: str) -> str | None:
        import keyring

        return keyring.get_password(service, nom)

    def ecrire(self, service: str, nom: str, valeur: str) -> None:
        import keyring

        keyring.set_password(service, nom, valeur)


def noms_cles_coffre() -> list[str]:
    """Noms des variables de clé, tels que le catalogue les donne. Pas les valeurs."""
    from ..core.catalogues import fournisseurs

    noms: list[str] = []
    table = fournisseurs()
    if not isinstance(table, dict):
        return noms
    for fiche in table.values():
        if not isinstance(fiche, dict):
            continue
        env = fiche.get("env")
        if isinstance(env, str) and env.strip():
            noms.append(env.strip())
    return noms


def migrer_coffre_une_fois(marqueur: Path, coffre, noms: list[str]) -> None:
    """Recopie les clés vers le nouveau service, une seule fois.

    Si le fichier témoin existe déjà, l'ancien service n'est pas consulté.
    Le témoin n'est écrit qu'après la copie, sans aucune clé dedans.
    Une clé déjà présente sur le nouveau service n'est pas remplacée.
    """
    if marqueur.is_file():
        return
    for nom in noms:
        presente = coffre.lire(SERVICE, nom)
        if isinstance(presente, str) and presente.strip():
            continue
        ancienne = coffre.lire(SERVICE_ANCIEN, nom)
        if isinstance(ancienne, str) and ancienne.strip():
            coffre.ecrire(SERVICE, nom, ancienne)
    marqueur.parent.mkdir(parents=True, exist_ok=True)
    marqueur.write_text("", encoding="utf-8")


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
