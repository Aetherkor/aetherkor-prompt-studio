"""Copie unique de l'ancien dossier de données vers le nouveau.

L'ancien dossier reste en place. Le dossier de travail
AetherkorPromptStudio.copie ne reçoit que la copie, puis il est renommé
ou, au lancement suivant, effacé pour recommencer.
"""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

from ..providers.secrets import (
    CoffreWindows,
    migrer_coffre_une_fois,
    noms_cles_coffre,
)
from .chemins import (
    NOM_ANCIEN_DOSSIER,
    NOM_APPLICATION,
    NOM_COPIE_TRAVAIL,
    NOM_MARQUEUR_COFFRE,
    dossier_appdata,
    dossier_programme,
    est_dossier_reel,
    est_lien,
)
from .erreurs import ErreurStockage

MESSAGE_COPIE = (
    "La copie des données n'a pas abouti. "
    "L'application continue avec l'ancien dossier. Rien n'a été supprimé."
)
MESSAGE_COFFRE = (
    "Les données sont copiées. Le coffre Windows n'a pas pu l'être cette fois. "
    "Ce sera réessayé au prochain lancement."
)


def migrer_donnees(
    racine: Path | None = None,
    appdata: Path | None = None,
    coffre=None,
    noms: list[str] | None = None,
) -> str | None:
    """Prépare le nouveau dossier. Retourne un message s'il faut prévenir."""
    if appdata is None and "PYTEST_CURRENT_TEST" in os.environ:
        return None
    if os.environ.get("SUNO_DATA_DIR"):
        return None
    if racine is None:
        racine = dossier_programme()
    if (Path(racine) / "portable.flag").is_file():
        return None

    nouveau = dossier_appdata(NOM_APPLICATION, appdata)
    ancien = dossier_appdata(NOM_ANCIEN_DOSSIER, appdata)
    copie = dossier_appdata(NOM_COPIE_TRAVAIL, appdata)
    marqueur = dossier_appdata(NOM_MARQUEUR_COFFRE, appdata)
    if not _sont_des_voisins_distincts(ancien, nouveau, copie, marqueur):
        return MESSAGE_COPIE

    final_existe = est_dossier_reel(nouveau)
    if _occupe(copie):
        try:
            supprimer_copie_de_travail(copie, ancien, nouveau)
        except Exception:
            return MESSAGE_COPIE

    if not final_existe:
        if not est_dossier_reel(ancien):
            return None
        try:
            copier_arbre(ancien, copie)
        except Exception:
            return MESSAGE_COPIE
        if not verifier_arbres(ancien, copie):
            return MESSAGE_COPIE
        if _occupe(nouveau) or est_lien(nouveau):
            try:
                supprimer_copie_de_travail(copie, ancien, nouveau)
            except Exception:
                return MESSAGE_COPIE
            return MESSAGE_COPIE
        try:
            copie.rename(nouveau)
        except OSError:
            return MESSAGE_COPIE

    if not est_dossier_reel(nouveau) or not est_dossier_reel(ancien):
        return None
    if marqueur.is_file():
        return None
    if coffre is None:
        coffre = CoffreWindows()
    if noms is None:
        noms = noms_cles_coffre()
    try:
        migrer_coffre_une_fois(marqueur, coffre, noms)
    except Exception:
        return MESSAGE_COFFRE
    return None


def copier_arbre(source: Path, destination: Path) -> None:
    """Copie le dossier entier, liens compris, sans interpréter les fichiers."""
    if destination.name != NOM_COPIE_TRAVAIL:
        raise ErreurStockage("La copie ne peut aller que dans le dossier de travail.")
    if _occupe(destination):
        raise ErreurStockage("La copie de travail existe déjà.")
    if _se_recouvrent(source, destination):
        raise ErreurStockage("La source et la copie de travail se recouvrent.")
    shutil.copytree(source, destination, symlinks=True)


def verifier_arbres(source: Path, copie: Path) -> bool:
    """Même chemins, mêmes tailles. Le contenu des fichiers n'est pas ouvert."""
    try:
        return _inventaire(source) == _inventaire(copie)
    except OSError:
        return False


def supprimer_copie_de_travail(copie: Path, ancien: Path, nouveau: Path) -> None:
    """Efface seulement le dossier de travail, pour pouvoir le refaire."""
    if copie.name != NOM_COPIE_TRAVAIL:
        raise ErreurStockage(
            "Refus de supprimer un dossier qui n'est pas la copie de travail."
        )
    if not _occupe(copie):
        return
    if est_lien(copie):
        _retirer_lien(copie)
        return
    resolu = copie.resolve()
    reserves = {ancien.resolve(), nouveau.resolve()}
    if resolu in reserves:
        raise ErreurStockage(
            "La copie de travail ne peut pas être l'ancien dossier ni le dossier final."
        )
    if _est_dedans(ancien, copie) or _est_dedans(nouveau, copie):
        raise ErreurStockage("La copie de travail contient un dossier à garder.")
    if copie.is_file():
        _supprimer_fichier(copie)
        return
    _supprimer_arbre(copie)


def _sont_des_voisins_distincts(*chemins: Path) -> bool:
    if chemins[0].name != NOM_ANCIEN_DOSSIER:
        return False
    if chemins[1].name != NOM_APPLICATION:
        return False
    if chemins[2].name != NOM_COPIE_TRAVAIL:
        return False
    if chemins[3].name != NOM_MARQUEUR_COFFRE:
        return False
    resolus = [chemin.resolve() for chemin in chemins]
    if len(set(resolus)) != len(resolus):
        return False
    return len({chemin.parent.resolve() for chemin in chemins}) == 1


def _occupe(chemin: Path) -> bool:
    return chemin.exists() or chemin.is_symlink()


def _se_recouvrent(gauche: Path, droite: Path) -> bool:
    source = gauche.resolve()
    destination = droite.resolve()
    if source == destination:
        return True
    return source in destination.parents or destination in source.parents


def _est_dedans(enfant: Path, parent: Path) -> bool:
    try:
        enfant.resolve().relative_to(parent.resolve())
    except (ValueError, OSError):
        return False
    return enfant.resolve() != parent.resolve()


def _retirer_lien(chemin: Path) -> None:
    if chemin.is_symlink():
        chemin.unlink()
        return
    os.rmdir(chemin)


def _supprimer_fichier(chemin: Path) -> None:
    if est_lien(chemin):
        _retirer_lien(chemin)
        return
    try:
        chemin.chmod(stat.S_IWRITE)
    except OSError:
        pass
    chemin.unlink()


def _supprimer_arbre(racine: Path) -> None:
    for courant, dossiers, fichiers in os.walk(racine, topdown=False, followlinks=False):
        base = Path(courant)
        for nom in fichiers:
            _supprimer_fichier(base / nom)
        for nom in dossiers:
            chemin = base / nom
            if est_lien(chemin):
                _retirer_lien(chemin)
            else:
                chemin.rmdir()
    racine.rmdir()


def _inventaire(racine: Path) -> dict[str, tuple]:
    elements: dict[str, tuple] = {}
    for courant, dossiers, fichiers in os.walk(racine, followlinks=False):
        base = Path(courant)
        relatif = base.relative_to(racine)
        if relatif.parts:
            elements[relatif.as_posix()] = ("dossier",)
        liens = []
        for nom in dossiers:
            chemin = base / nom
            if est_lien(chemin):
                elements[(relatif / nom).as_posix()] = ("lien", os.readlink(chemin))
                liens.append(nom)
        for nom in liens:
            dossiers.remove(nom)
        for nom in fichiers:
            chemin = base / nom
            cle = (relatif / nom).as_posix()
            if est_lien(chemin):
                elements[cle] = ("lien", os.readlink(chemin))
            else:
                elements[cle] = ("fichier", chemin.lstat().st_size)
    return elements
