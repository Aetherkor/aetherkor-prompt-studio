"""Bilan en lecture seule des choix, avant la génération."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..core.catalogues import auto, tonalite_autre
from ..core.validation import erreurs_saisie
from ..core.voix import libelle_voix
from .libelles import libelle_reglage, libelle_section

NON_PRECISE = "non précisé"


@dataclass(frozen=True)
class LigneBilan:
    texte: str
    note: bool = False


@dataclass(frozen=True)
class BlocBilan:
    titre: str
    onglet: str
    lignes: tuple[LigneBilan, ...]
    attention: bool = False


def _ligne(texte: str, note: bool = False) -> LigneBilan:
    return LigneBilan(texte, note)


class LienBilan(QLabel):
    """Titre cliquable qui ramène à l'onglet d'origine."""

    clique = Signal()

    def __init__(self, texte: str):
        super().__init__(texte)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("text-decoration: underline; background: transparent;")

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clique.emit()
        super().mouseReleaseEvent(event)


def _texte(valeur) -> str:
    return " ".join(str(valeur or "").split())


def _choix(valeurs) -> str:
    texte = ", ".join(_texte(valeur) for valeur in valeurs or [] if _texte(valeur))
    return texte or NON_PRECISE


def _oui(valeur: bool) -> str:
    return "oui" if valeur else "non"


def _automatique(valeur: str) -> str:
    if not (valeur or "").strip() or valeur == auto():
        return "Automatique"
    return valeur


def _tonalite(projet) -> str:
    if projet.tonalite == tonalite_autre():
        return _texte(projet.tonalite_libre) or NON_PRECISE
    return _automatique(projet.tonalite)


def _tempo(projet) -> tuple[str, str]:
    """Tempo affiché, et l'avertissement déjà connu du formulaire."""
    if not projet.utiliser_fourchette_tempo:
        if projet.tempo_bpm:
            return f"{int(projet.tempo_bpm)} BPM", ""
        return NON_PRECISE, ""
    if int(projet.tempo_bpm or 0) <= 0:
        return NON_PRECISE, "Indiquez un BPM. Sans tempo, la fourchette n'est pas utilisée."
    mini = int(projet.tempo_min or 0)
    maxi = int(projet.tempo_max or 0)
    if mini <= 0 or maxi <= 0:
        return (
            f"{int(projet.tempo_bpm)} BPM",
            "Indiquez le tempo minimum et le tempo maximum.",
        )
    if mini > maxi:
        return (
            f"{int(projet.tempo_bpm)} BPM, entre {mini} et {maxi}",
            "Le minimum est plus grand que le maximum.",
        )
    return f"{int(projet.tempo_bpm)} BPM, entre {mini} et {maxi}", ""


def _libelle_bilan(voix) -> str:
    if voix.effectif == "plusieurs" and (voix.nom or voix.qui):
        return f"{libelle_voix(voix, int(getattr(voix, 'numero_affiche', 0) or 0))} (voix de groupe)"
    return libelle_voix(voix, int(getattr(voix, "numero_affiche", 0) or 0))


def _texte_voix_section(section, projet) -> str:
    parties = []
    par_cle = {voix.cle: voix for voix in projet.voix}
    couverts = set()
    for cle in section.voix_citees or []:
        voix = par_cle.get(cle)
        if voix is None:
            if cle not in parties:
                parties.append(cle)
            continue
        libelle = _libelle_bilan(voix)
        if libelle not in parties:
            parties.append(libelle)
        if voix.qui:
            couverts.add(voix.qui.casefold())
        for facon in voix.facon:
            couverts.add(_texte(facon).casefold())
        if voix.effectif == "plusieurs":
            couverts.add("choeur / chorale")
    for label in section.voix or []:
        texte = _texte(label)
        if texte and texte.casefold() not in couverts and texte not in parties:
            parties.append(texte)
    if _texte(section.voix_libre):
        parties.append(_texte(section.voix_libre))
    return ", ".join(parties)


def _libelle_cle(cle: str, projet) -> str:
    for voix in projet.voix:
        if voix.cle == cle:
            return _libelle_bilan(voix)
    return cle


def _nombre_lignes(valeur, defaut: int = 2) -> int:
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return defaut


def _suffixe_repliques(section, projet) -> str:
    """Le mode, seulement quand ce n'est pas « une voix »."""
    repliques = section.repliques
    if repliques == "ensemble":
        return "ensemble"
    if isinstance(repliques, dict) and repliques.get("mode") == "alterner" and set(repliques) <= {"mode", "lignes"}:
        nombre = _nombre_lignes(repliques.get("lignes", 2))
        mot = "ligne" if nombre == 1 else "lignes"
        return f"alternance toutes les {nombre} {mot}"
    if isinstance(repliques, list) and repliques:
        morceaux = []
        for item in repliques:
            if not isinstance(item, dict):
                continue
            cle = " ".join(str(item.get("voix") or "").split())
            if not cle:
                continue
            morceaux.append(f"{_libelle_cle(cle, projet)} ({_nombre_lignes(item.get('lignes', 2))})")
        if morceaux:
            return "répliques : " + ", ".join(morceaux)
    return ""


def _details_section(section, projet) -> str:
    details = []
    if section.lignes:
        details.append(f"{int(section.lignes)} lignes")
    if _texte(section.rimes):
        details.append(f"rimes {_texte(section.rimes)}")
    if _texte(section.ambiance):
        details.append(f"ambiance : {_texte(section.ambiance)}")
    if section.intensite and section.intensite != "auto":
        details.append(f"intensité {libelle_reglage(section.intensite)}")
    if section.vocal and section.vocal != "auto":
        details.append(f"débit {libelle_reglage(section.vocal)}")
    if section.paroles == "vocalises":
        details.append("voix sans paroles")
    elif section.paroles == "instrumental":
        details.append("instrumental (sans paroles)")
    elif section.paroles == "paroles":
        details.append(libelle_reglage(section.paroles))
    voix = _texte_voix_section(section, projet)
    repliques = _suffixe_repliques(section, projet)
    if voix and repliques:
        details.append("chanté par : " + voix + ", " + repliques)
    elif voix:
        details.append("chanté par : " + voix)
    elif repliques:
        details.append("chanté par : " + repliques)
    nom = libelle_section(section.nom)
    if details:
        return f"{nom} — " + ", ".join(details)
    return nom


def _lignes_structure(projet) -> tuple[LigneBilan, ...]:
    if projet.structure:
        return tuple(
            _ligne(f"{numero}. {_details_section(section, projet)}")
            for numero, section in enumerate(projet.structure, start=1)
        )
    return (
        _ligne(
            "Vide : l'IA proposera une forme adaptée au genre. "
            "Elle sera inscrite ici après la génération.",
            note=True,
        ),
    )


def _onglet_a_corriger(projet) -> str:
    if not (projet.theme or "").strip() or (
        projet.langue_personnalisee and not (projet.langue or "").strip()
    ):
        return "Thème"
    if not projet.style_musical().strip():
        return "Style"
    return ""


def blocs_bilan(projet, *, cle_presente: bool) -> tuple[BlocBilan, ...]:
    """Blocs du bilan. Une structure vide n'est pas recopiée dans le projet."""
    erreurs = erreurs_saisie(projet)
    theme = [_ligne(f"Thème : {_texte(projet.theme) or NON_PRECISE}")]
    if _texte(projet.brief):
        theme.append(_ligne(f"Consigne : {_texte(projet.brief)}"))
    tempo, alerte_tempo = _tempo(projet)
    musique = [
        _ligne(f"Tempo : {tempo}"),
        _ligne(f"Tonalité : {_tonalite(projet)}"),
        _ligne(f"Mode : {_automatique(projet.mode_musical)}"),
        _ligne(f"Mesure : {_automatique(projet.signature_rythmique)}"),
    ]
    if alerte_tempo:
        musique.append(_ligne(alerte_tempo, note=True))
    if projet.instrumental:
        voix = (_ligne("La voix n'est pas utilisée."),)
    else:
        libelles = [_libelle_bilan(personne) for personne in projet.voix]
        solistes = [personne for personne in projet.voix if personne.effectif != "plusieurs"]
        voix = [_ligne(f"Voix : {_choix(libelles)}")]
        if len(solistes) >= 2:
            voix.append(_ligne("Plusieurs voix"))
        voix.append(_ligne(f"Timbre : {_choix(projet.voix_timbres)}"))
        if projet.voix_hors:
            voix.append(_ligne(f"Hors catalogue : {_choix(projet.voix_hors)}"))
        voix = tuple(voix)
    return (
        BlocBilan(
            "Prêt à générer",
            _onglet_a_corriger(projet) if erreurs else "",
            (_ligne("\n".join(erreurs)),) if erreurs else (_ligne("La composition peut être générée."),),
            attention=bool(erreurs),
        ),
        BlocBilan("Thème", "Thème", tuple(theme)),
        BlocBilan(
            "Langue et format",
            "Thème",
            (
                _ligne(f"Langue : {_texte(projet.langue) or NON_PRECISE}"),
                _ligne(f"Instrumentale : {_oui(projet.instrumental)}"),
                _ligne(
                    "Voix sans paroles : "
                    + _oui(getattr(projet, "voix_sans_paroles", False) and not projet.instrumental)
                ),
                _ligne(f"Longueur : {_texte(projet.longueur) or NON_PRECISE}"),
                _ligne(f"Température : {float(projet.temperature):.2f}"),
                _ligne(f"Générer un titre : {_oui(projet.generer_titre)}"),
                _ligne(f"Enrichir les paroles avec le style : {_oui(projet.enrichir_paroles_style)}"),
            ),
        ),
        BlocBilan(
            "Styles",
            "Style",
            (
                _ligne(f"Styles : {_choix(projet.styles)}"),
                _ligne(f"À éviter : {_texte(projet.exclude) or NON_PRECISE}"),
                _ligne(f"Références d'artistes : {_oui(projet.references_artistes)}"),
            ),
        ),
        BlocBilan("Instruments", "Instruments", (_ligne(f"Instruments : {_choix(projet.instruments)}"),)),
        BlocBilan("Voix", "Voix", voix),
        BlocBilan("Musique", "Musique", tuple(musique)),
        BlocBilan("Structure", "Structure", _lignes_structure(projet)),
        BlocBilan(
            "Fournisseur",
            "",
            (
                _ligne(f"Fournisseur : {_texte(projet.fournisseur) or NON_PRECISE}"),
                _ligne("Clé présente" if cle_presente else "Clé absente"),
            ),
        ),
    )


class PanneauBilan(QWidget):
    ouvrir_onglet = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("bilan")
        self._disposition = QVBoxLayout(self)
        self._disposition.setContentsMargins(8, 12, 8, 8)
        self._disposition.setSpacing(10)

    def afficher(self, projet, cle_presente: bool) -> None:
        while self._disposition.count():
            element = self._disposition.takeAt(0)
            widget = element.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for bloc in blocs_bilan(projet, cle_presente=cle_presente):
            self._disposition.addWidget(self._titre(bloc))
            for ligne in bloc.lignes:
                self._disposition.addWidget(self._etiquette(bloc, ligne))
        self._disposition.addStretch(1)

    def texte(self) -> str:
        return "\n".join(
            etiquette.text()
            for etiquette in self.findChildren(QLabel)
            if etiquette.text()
        )

    def _titre(self, bloc: BlocBilan) -> QLabel:
        if bloc.onglet:
            lien = LienBilan(bloc.titre)
            lien.setObjectName("titre_section")
            lien.clique.connect(lambda nom=bloc.onglet: self.ouvrir_onglet.emit(nom))
            return lien
        titre = QLabel(bloc.titre)
        titre.setObjectName("titre_section")
        return titre

    def _etiquette(self, bloc: BlocBilan, ligne: LigneBilan) -> QLabel:
        etiquette = QLabel(ligne.texte)
        etiquette.setWordWrap(True)
        if bloc.titre == "Prêt à générer":
            etiquette.setObjectName("banniere")
            etiquette.setProperty("genre", "attention" if bloc.attention else "ok")
            etiquette.style().unpolish(etiquette)
            etiquette.style().polish(etiquette)
            return etiquette
        if ligne.note:
            etiquette.setObjectName("discret")
        return etiquette
