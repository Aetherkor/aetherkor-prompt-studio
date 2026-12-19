"""Données d'un projet de chanson et d'un résultat de génération."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field


def _texte(valeur) -> str:
    if valeur is None:
        return ""
    return str(valeur)


def _entier(valeur) -> int:
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return 0


NIVEAUX_AUDACE = ("sobre", "équilibrée", "inventive")


def _repliques(valeur):
    """« une voix », « ensemble », une alternance, ou une liste de répliques."""
    if isinstance(valeur, (list, dict)):
        return copy.deepcopy(valeur)
    texte = " ".join(str(valeur or "").split())
    return texte or "une voix"


def _voix_citees(valeur) -> list[str]:
    if not isinstance(valeur, list):
        return []
    cites = []
    for item in valeur:
        texte = " ".join(str(item or "").split())
        if texte and texte not in cites:
            cites.append(texte)
    return cites


@dataclass
class VoixNommee:
    """Une voix déclarée. `cle` ne change plus une fois attribuée."""

    cle: str = ""
    nom: str = ""
    balise: str = ""
    qui: str = ""
    facon: list[str] = field(default_factory=list)
    timbres: list[str] = field(default_factory=list)
    libre: str = ""
    techniques: list[str] = field(default_factory=list)
    effets: list[str] = field(default_factory=list)
    effectif: str = ""
    langue: str = ""  # vide = la voix suit la langue de la section

    @classmethod
    def depuis(cls, brut) -> VoixNommee:
        if isinstance(brut, cls):
            return brut
        if not isinstance(brut, dict):
            return cls()

        def texte(cle: str) -> str:
            return " ".join(str(brut.get(cle) or "").split())

        def liste(cle: str) -> list[str]:
            valeur = brut.get(cle) or []
            if isinstance(valeur, str):
                valeur = [valeur]
            if not isinstance(valeur, list):
                return []
            return [" ".join(str(item).split()) for item in valeur if str(item).strip()]

        return cls(
            cle=texte("cle"),
            nom=texte("nom"),
            balise=texte("balise"),
            qui=texte("qui"),
            facon=liste("facon"),
            timbres=liste("timbres"),
            libre=texte("libre"),
            techniques=liste("techniques"),
            effets=liste("effets"),
            effectif=texte("effectif"),
            langue=texte("langue"),
        )

    def vers_dict(self) -> dict:
        return {
            "cle": self.cle,
            "nom": self.nom,
            "balise": self.balise,
            "qui": self.qui,
            "facon": list(self.facon),
            "timbres": list(self.timbres),
            "libre": self.libre,
            "techniques": list(self.techniques),
            "effets": list(self.effets),
            "effectif": self.effectif,
            "langue": self.langue,
        }


def niveau_audace(valeur) -> str:
    """Une valeur absente ou inconnue revient au niveau équilibré."""
    texte = str(valeur or "").strip().lower()
    if texte in NIVEAUX_AUDACE:
        return texte
    return "équilibrée"


@dataclass
class Section:
    """Une section de la structure (couplet, refrain, etc.)."""

    nom: str
    lignes: int = 0
    rimes: str = ""
    ambiance: str = ""
    intensite: str = "auto"
    vocal: str = "auto"
    paroles: str = "auto"
    voix: list[str] = field(default_factory=list)
    voix_citees: list[str] = field(default_factory=list)
    repliques: str | list | dict = "une voix"
    voix_libre: str = ""
    interpretation: str = ""  # indication libre en anglais
    langue: str = ""  # vide = langue principale du morceau

    @classmethod
    def depuis(cls, brut) -> Section:
        """Accepte un ancien nom seul (« Verse ») ou un dictionnaire complet."""
        if isinstance(brut, cls):
            return brut
        if isinstance(brut, str):
            return cls(nom=brut)
        if not isinstance(brut, dict):
            return cls(nom="")
        from .catalogues import remplacer_libelle

        voix = brut.get("voix") or []
        if not isinstance(voix, list):
            voix = []
        return cls(
            nom=_texte(brut.get("nom")),
            lignes=_entier(brut.get("lignes")),
            rimes=_texte(brut.get("rimes")),
            ambiance=_texte(brut.get("ambiance")),
            intensite=_texte(brut.get("intensite")) or "auto",
            vocal=_texte(brut.get("vocal")) or "auto",
            paroles=_texte(brut.get("paroles")) or "auto",
            voix=[remplacer_libelle(_texte(v), "voix") for v in voix if _texte(v)],
            voix_citees=_voix_citees(brut.get("voix_citees")),
            repliques=_repliques(brut.get("repliques", "une voix")),
            voix_libre=_texte(brut.get("voix_libre")),
            interpretation=_texte(brut.get("interpretation")),
            langue=_texte(brut.get("langue")),
        )

    def vers_dict(self) -> dict:
        return {
            "nom": self.nom,
            "lignes": self.lignes,
            "rimes": self.rimes,
            "ambiance": self.ambiance,
            "intensite": self.intensite,
            "vocal": self.vocal,
            "paroles": self.paroles,
            "voix": list(self.voix),
            "voix_citees": list(self.voix_citees),
            "repliques": _repliques(self.repliques),
            "voix_libre": self.voix_libre,
            "interpretation": self.interpretation,
            "langue": self.langue,
        }


# Clés de la proposition. Elles ne vont ni dans une section enregistrée, ni dans une conversation.
_CLES_PROPOSITION = frozenset({
    "cite",
    "cite_indique",
    "repliques_indique",
    "citations_non_reliees",
    "personnages",
    "langue_mode",
})


def section_vers_json(brut) -> dict:
    """Convertit une section en JSON en conservant les champs inconnus.

    Les clés internes de la proposition n'en font pas partie.
    """
    base = Section.depuis(brut).vers_dict()
    if isinstance(brut, dict):
        for cle, valeur in brut.items():
            if cle not in base and cle not in _CLES_PROPOSITION:
                base[cle] = valeur
    return base


@dataclass
class Projet:
    """Réglages saisis pour une chanson. Les listes vides signifient « non choisi »."""

    theme: str = ""
    brief: str = ""
    langue: str = "Français"
    langue_personnalisee: bool = False
    instrumental: bool = False
    voix_sans_paroles: bool = False  # la voix chante des sons, pas des mots
    longueur: str = "Moyenne"
    temperature: float = 0.7
    generer_titre: bool = False
    enrichir_paroles_style: bool = True
    styles: list[str] = field(default_factory=list)
    exclude: str = ""
    references_artistes: bool = False
    instruments: list[str] = field(default_factory=list)
    voix_types: list[str] = field(default_factory=list)
    voix_timbres: list[str] = field(default_factory=list)
    voix: list[VoixNommee] = field(default_factory=list)
    ensemble: list[str] = field(default_factory=list)
    voix_hors: list[str] = field(default_factory=list)
    tempo_bpm: int = 0
    tempo_min: int = 0
    tempo_max: int = 0
    utiliser_fourchette_tempo: bool = False
    tonalite: str = "Auto"
    tonalite_libre: str = ""
    mode_musical: str = "Auto"
    signature_rythmique: str = "Auto"
    structure: list[Section] = field(default_factory=list)
    fournisseur: str = "DeepSeek"
    audace: str = "équilibrée"
    mots_uses: str = ""  # copie des réglages globaux, pas enregistrée avec la chanson

    def style_musical(self) -> str:
        return ", ".join(
            part.strip() for part in self.styles if part and str(part).strip()
        )


@dataclass
class ReponseIA:
    texte: str
    usage: dict | None = None
    finish_reason: str | None = None
    temperature_reduite: bool = False

    @property
    def tronquee(self) -> bool:
        return self.finish_reason == "length"


@dataclass
class ResultatGeneration:
    paroles: str = ""
    prompt_style: str = ""
    traduction: str = ""
    titre_chanson: str = ""
    theme: str = ""
    style_musical: str = ""
    usage: dict | None = None
    cout_usd: float | None = None
    avertissements: list[str] = field(default_factory=list)
    etapes_tronquees: list[str] = field(default_factory=list)
    fournisseur: str = ""
    modele: str = ""
    fichier_auto: str = ""

    def signature(self) -> tuple:
        """Identifie le contenu généré. Sert à éviter un doublon de sauvegarde."""
        return (self.theme, self.style_musical, self.paroles, self.prompt_style)
