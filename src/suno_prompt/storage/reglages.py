"""Réglages de la fenêtre : thème, taille, dernier formulaire, modèles et prix."""

from __future__ import annotations

import json
from pathlib import Path

from ..core.catalogues import fournisseurs, remplacer_libelle
from ..core.modeles import Projet, Section, niveau_audace
from ..core.voix import assurer_modele, charger_bloc_voix, migrer_depuis_champs


def lire_plafond(valeur) -> float | None:
    """Nombre positif ou nul. Vide, ou illisible, veut dire « pas de plafond »."""
    if valeur is None or valeur is False or valeur == "":
        return None
    if isinstance(valeur, bool):
        return None
    if isinstance(valeur, (int, float)):
        nombre = float(valeur)
    else:
        texte = str(valeur).strip().replace(",", ".")
        if not texte:
            return None
        try:
            nombre = float(texte)
        except ValueError:
            return None
    if nombre < 0:
        return None
    return nombre


def projet_vers_donnees(projet: Projet, brief: str = "") -> dict:
    assurer_modele(projet)
    return {
        "theme": projet.theme,
        "brief": brief or "",
        "langue": projet.langue,
        "langue_personnalisee": bool(projet.langue_personnalisee),
        "instrumental": bool(projet.instrumental),
        "voix_sans_paroles": bool(getattr(projet, "voix_sans_paroles", False)),
        "longueur": projet.longueur,
        "temperature": float(projet.temperature),
        "generer_titre": bool(projet.generer_titre),
        "enrichir_paroles_style": bool(projet.enrichir_paroles_style),
        "styles": list(projet.styles),
        "exclude": projet.exclude or "",
        "references_artistes": bool(projet.references_artistes),
        "instruments": list(projet.instruments),
        "voix_types": list(projet.voix_types),
        "voix_timbres": list(projet.voix_timbres),
        "tempo_bpm": int(projet.tempo_bpm or 0),
        "tempo_min": int(projet.tempo_min or 0),
        "tempo_max": int(projet.tempo_max or 0),
        "utiliser_fourchette_tempo": bool(projet.utiliser_fourchette_tempo),
        "tonalite": projet.tonalite,
        "tonalite_libre": projet.tonalite_libre or "",
        "mode_musical": projet.mode_musical,
        "signature_rythmique": projet.signature_rythmique,
        "structure": [section.vers_dict() for section in projet.structure],
        "fournisseur": projet.fournisseur or "DeepSeek",
        "audace": niveau_audace(projet.audace),
        "voix": [voix.vers_dict() for voix in projet.voix],
        "ensemble": list(projet.ensemble),
        "voix_hors": list(projet.voix_hors),
    }


def projet_depuis_donnees(data: dict | None) -> tuple[Projet, str]:
    if not isinstance(data, dict):
        return Projet(), ""
    sections = []
    for item in data.get("structure") or []:
        if isinstance(item, (dict, str)):
            section = Section.depuis(item)
            if section.nom:
                sections.append(section)
    try:
        temperature = float(data.get("temperature", 0.7))
    except (TypeError, ValueError):
        temperature = 0.7

    def entier(cle: str) -> int:
        try:
            return int(data.get(cle) or 0)
        except (TypeError, ValueError):
            return 0

    def liste(cle: str) -> list[str]:
        valeurs = data.get(cle) or []
        if not isinstance(valeurs, list):
            return []
        return [str(valeur) for valeur in valeurs if str(valeur).strip()]

    projet = Projet(
        theme=str(data.get("theme") or ""),
        langue=str(data.get("langue") or "Français"),
        langue_personnalisee=bool(data.get("langue_personnalisee")),
        instrumental=bool(data.get("instrumental")),
        voix_sans_paroles=bool(data.get("voix_sans_paroles")),
        longueur=str(data.get("longueur") or "Moyenne"),
        temperature=temperature,
        generer_titre=bool(data.get("generer_titre")),
        enrichir_paroles_style=bool(data.get("enrichir_paroles_style", True)),
        styles=[remplacer_libelle(nom, "styles") for nom in liste("styles")],
        exclude=str(data.get("exclude") or ""),
        references_artistes=bool(data.get("references_artistes")),
        instruments=[remplacer_libelle(nom, "instruments") for nom in liste("instruments")],
        voix_types=[remplacer_libelle(nom, "voix") for nom in liste("voix_types")],
        voix_timbres=liste("voix_timbres"),
        tempo_bpm=entier("tempo_bpm"),
        tempo_min=entier("tempo_min"),
        tempo_max=entier("tempo_max"),
        utiliser_fourchette_tempo=bool(data.get("utiliser_fourchette_tempo")),
        tonalite=str(data.get("tonalite") or "Auto"),
        tonalite_libre=str(data.get("tonalite_libre") or ""),
        mode_musical=str(data.get("mode_musical") or "Auto"),
        signature_rythmique=str(data.get("signature_rythmique") or "Auto"),
        structure=sections,
        fournisseur=str(data.get("fournisseur") or "DeepSeek"),
        audace=niveau_audace(data.get("audace")),
    )
    if "voix" in data:
        charger_bloc_voix(projet, data)
    else:
        migrer_depuis_champs(projet)
    return projet, str(data.get("brief") or "")


class Reglages:
    """Fichier reglages.json dans le dossier de données. Aucune clé API dedans."""

    def __init__(self, dossier: Path):
        self.dossier = Path(dossier)
        self.chemin = self.dossier / "reglages.json"
        self.donnees = self._charger()

    def _charger(self) -> dict:
        if not self.chemin.is_file():
            return {}
        try:
            data = json.loads(self.chemin.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            secours = self.chemin.with_name("reglages.illisible.json")
            try:
                if secours.exists():
                    secours.unlink()
                self.chemin.replace(secours)
            except OSError:
                return {}
            return {}
        if not isinstance(data, dict):
            return {}
        return data

    def enregistrer(self) -> None:
        self.dossier.mkdir(parents=True, exist_ok=True)
        with self.chemin.open("w", encoding="utf-8") as fichier:
            json.dump(self.donnees, fichier, ensure_ascii=False, indent=2)
            fichier.write("\n")

    def theme_visuel(self) -> str:
        theme = self.donnees.get("theme_visuel")
        return theme if theme in ("sombre", "clair") else "sombre"

    def definir_theme(self, nom: str) -> None:
        self.donnees["theme_visuel"] = "clair" if nom == "clair" else "sombre"

    def geometrie(self) -> dict:
        geo = self.donnees.get("fenetre")
        return geo if isinstance(geo, dict) else {}

    def definir_geometrie(self, x: int, y: int, largeur: int, hauteur: int) -> None:
        self.donnees["fenetre"] = {
            "x": int(x),
            "y": int(y),
            "largeur": int(largeur),
            "hauteur": int(hauteur),
        }

    def ratio_gauche(self) -> float | None:
        """Part du formulaire (0,40 par défaut à l'écran). None si rien n'est mémorisé."""
        valeur = self.donnees.get("ratio_gauche")
        try:
            nombre = float(valeur)
        except (TypeError, ValueError):
            return None
        if not 0.15 <= nombre <= 0.8:
            return None
        return nombre

    def definir_ratio_gauche(self, ratio: float) -> None:
        try:
            nombre = float(ratio)
        except (TypeError, ValueError):
            return
        if not 0.15 <= nombre <= 0.8:
            return
        self.donnees["ratio_gauche"] = round(nombre, 4)

    def surcharge(self, nom: str) -> dict:
        tous = self.donnees.get("fournisseurs")
        if not isinstance(tous, dict):
            return {}
        bloc = tous.get(nom)
        return dict(bloc) if isinstance(bloc, dict) else {}

    def definir_surcharge(self, nom: str, modele: str, prix_prompt, prix_completion) -> None:
        tous = self.donnees.get("fournisseurs")
        if not isinstance(tous, dict):
            tous = {}
            self.donnees["fournisseurs"] = tous
        tous[nom] = {
            "modele": (modele or "").strip(),
            "prix_prompt": float(prix_prompt),
            "prix_completion": float(prix_completion),
        }

    def effacer_surcharge(self, nom: str) -> None:
        tous = self.donnees.get("fournisseurs")
        if isinstance(tous, dict):
            tous.pop(nom, None)

    def mots_uses(self) -> str:
        valeur = self.donnees.get("mots_uses")
        return valeur if isinstance(valeur, str) else ""

    def definir_mots_uses(self, texte: str) -> None:
        self.donnees["mots_uses"] = "" if texte is None else str(texte)

    def fournisseur_assistant(self) -> str:
        nom = self.donnees.get("fournisseur_assistant")
        if isinstance(nom, str) and nom in fournisseurs():
            return nom
        return "DeepSeek"

    def definir_fournisseur_assistant(self, nom: str) -> None:
        self.donnees["fournisseur_assistant"] = nom if nom in fournisseurs() else "DeepSeek"

    def plafond_morceau(self) -> float | None:
        return lire_plafond(self.donnees.get("plafond_morceau"))

    def definir_plafond_morceau(self, valeur) -> None:
        nombre = lire_plafond(valeur)
        self.donnees["plafond_morceau"] = "" if nombre is None else nombre

    def masquer_avertissement_cout(self) -> bool:
        return bool(self.donnees.get("masquer_avertissement_cout"))

    def definir_masquer_avertissement_cout(self, actif: bool) -> None:
        self.donnees["masquer_avertissement_cout"] = bool(actif)

    def questions_avant_ecrire(self) -> bool:
        """Vrai si la clé est absente : le mode questions est actif par défaut."""
        if "questions_avant_ecrire" not in self.donnees:
            return True
        return bool(self.donnees.get("questions_avant_ecrire"))

    def definir_questions_avant_ecrire(self, actif: bool) -> None:
        self.donnees["questions_avant_ecrire"] = bool(actif)

    def definir_projet(self, projet: Projet, brief: str) -> None:
        """Enregistre le formulaire. Une consigne déjà écrite reste si la nouvelle est vide."""
        texte = str(brief or "")
        if not texte.strip():
            bloc = self.donnees.get("projet")
            if isinstance(bloc, dict):
                texte = str(bloc.get("brief") or "")
        self.donnees["projet"] = projet_vers_donnees(projet, texte)

    def charger_projet(self) -> tuple[Projet, str] | None:
        if "projet" not in self.donnees:
            return None
        return projet_depuis_donnees(self.donnees.get("projet"))
