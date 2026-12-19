"""Constructeur de structure : modèles, composants, ordre, détails, structures perso."""

from __future__ import annotations

import copy
from contextlib import contextmanager

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.catalogues import langue_autre, langues, structure_catalogue, voix_types
from ..core.langues import (
    LANGUE_PRINCIPALE,
    est_langue_principale,
    langue_section_enregistree,
    parties_langues,
    texte_langues,
)
from ..core.modeles import Projet, Section, VoixNommee
from ..core.structure import (
    aligner_lignes_liste,
    avertissement_section,
    libelle_mode_repliques,
)
from ..core.voix import (
    cles_dans_repliques,
    nettoyer_repliques,
    orphelines_initiales,
    poser_cites,
    repliques_automatiques,
    voix_de_section,
)
from ..storage.erreurs import ErreurStockage
from ..storage.structures import charger_structures, enregistrer_structure, supprimer_structure
from .controles import (
    ComboFixe,
    SpinFixe,
    choisir_combo,
    confirmer,
    lire_combo,
    proteger_defilement,
    remplir_combo,
)
from .libelles import libelle_reglage, libelle_section, valeur_section
from .selecteur import SelecteurCategories


def _est_alterner(repliques) -> bool:
    """Une alternance connue. Un champ en plus n'en est pas une."""
    return isinstance(repliques, dict) and repliques.get("mode") == "alterner" and set(repliques) <= {"mode", "lignes"}


def _nombre_saisi(valeur, defaut: int = 2) -> int:
    try:
        nombre = int(valeur)
    except (TypeError, ValueError):
        return defaut
    if nombre < 1:
        return 1
    if nombre > 80:
        return 80
    return nombre


class _LigneReplique(QWidget):
    """Une ligne de la liste manuelle : voix affichée, clé enregistrée, nombre de lignes."""

    modifie = Signal()
    retiree = Signal()
    montee = Signal()
    descendue = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(0)
        self.combo = ComboFixe()
        self.combo.setMinimumWidth(0)
        self.spin = SpinFixe()
        self.spin.setRange(1, 80)
        self.spin.setValue(2)
        self.spin.setMinimumWidth(0)
        monter = QPushButton("Monter")
        descendre = QPushButton("Descendre")
        retirer = QPushButton("Retirer")
        for bouton in (monter, descendre, retirer):
            bouton.setMinimumWidth(0)
        haut = QHBoxLayout()
        haut.setContentsMargins(0, 0, 0, 0)
        haut.addWidget(self.combo, 1)
        haut.addWidget(self.spin)
        bas = QHBoxLayout()
        bas.setContentsMargins(0, 0, 0, 0)
        bas.addWidget(monter)
        bas.addWidget(descendre)
        bas.addWidget(retirer)
        bas.addStretch(1)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.setSpacing(2)
        disposition.addLayout(haut)
        disposition.addLayout(bas)
        self.combo.currentIndexChanged.connect(self._emettre)
        self.spin.valueChanged.connect(self._emettre)
        monter.clicked.connect(self.montee.emit)
        descendre.clicked.connect(self.descendue.emit)
        retirer.clicked.connect(self.retiree.emit)

    def _emettre(self, *_args) -> None:
        self.modifie.emit()

    def cle(self) -> str:
        data = self.combo.currentData()
        return "" if data is None else str(data)

    def lignes(self) -> int:
        return int(self.spin.value())

    def definir(self, cle: str, lignes: int, choix: list[tuple[str, str]]) -> None:
        self.combo.blockSignals(True)
        self.spin.blockSignals(True)
        self.combo.clear()
        cles = []
        for libelle, valeur in choix:
            self.combo.addItem(libelle, valeur)
            cles.append(valeur)
        if cle and cle not in cles:
            self.combo.addItem(f"Encore indiqué : {cle}", cle)
        index = self.combo.findData(cle)
        if index < 0 and self.combo.count():
            index = 0
        if index >= 0:
            self.combo.setCurrentIndex(index)
        self.spin.setValue(_nombre_saisi(lignes))
        self.combo.blockSignals(False)
        self.spin.blockSignals(False)


class EditeurStructure(QWidget):
    message = Signal(str, str)
    modifie = Signal()

    def __init__(self, dossier):
        super().__init__()
        self.dossier = dossier
        self._sections: list[Section] = []
        self._index: int | None = None
        self._garde = 0
        self._cartes_voix: list[dict] = []
        self._ensemble: list[str] = []
        self._orphelines: dict[int, list[str]] = {}
        self._souvenir: dict[int, dict] = {}
        self._repli_sale = False
        self._note_alignement = ""
        self._instrumental = False
        catalogue = structure_catalogue()

        self.modeles = ComboFixe()
        self.modeles.addItems(list(catalogue["templates"]))
        appliquer = QPushButton("Appliquer le modèle")
        appliquer.clicked.connect(self._appliquer_modele)

        self.palette = QListWidget()
        self.palette.setMinimumHeight(150)
        self.palette.setMaximumHeight(220)
        self.palette.setToolTip("Double-cliquez sur un composant pour l'ajouter à la composition.")
        for nom in catalogue["options"]:
            item = QListWidgetItem(libelle_section(nom))
            item.setData(Qt.ItemDataRole.UserRole, nom)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            item.setToolTip(libelle_section(nom))
            self.palette.addItem(item)
        if self.palette.count():
            self.palette.setCurrentRow(0)
        proteger_defilement(self.palette)
        self.palette.itemDoubleClicked.connect(lambda _item: self._ajouter_palette())
        self.bouton_ajouter = QPushButton("Ajouter à la composition")
        self.bouton_ajouter.clicked.connect(self._ajouter_palette)

        self.nom_libre = QLineEdit()
        self.nom_libre.setPlaceholderText("Autre composant, si besoin")
        self.nom_libre.setToolTip("Couplet, Refrain ou Fin sont enregistrés avec la balise Suno.")
        self.bouton_libre = QPushButton("Ajouter ce nom")
        self.bouton_libre.clicked.connect(self._ajouter_libre)
        self.nom_libre.returnPressed.connect(self._ajouter_libre)

        self.liste = QListWidget()
        self.liste.setMinimumHeight(140)
        self.liste.setMaximumHeight(220)
        self.liste.currentRowChanged.connect(self._selection)
        proteger_defilement(self.liste)
        self.monter = QPushButton("Monter")
        self.descendre = QPushButton("Descendre")
        self.retirer = QPushButton("Retirer")
        self.vider_structure = QPushButton("Vider la structure")
        self.monter.setToolTip("Déplace le composant vers le début.")
        self.descendre.setToolTip("Déplace le composant vers la fin.")
        self.vider_structure.setToolTip(
            "Remet la composition à vide. L'IA pourra proposer une nouvelle forme."
        )
        self.monter.clicked.connect(self._monter)
        self.descendre.clicked.connect(self._descendre)
        self.retirer.clicked.connect(self._supprimer)
        self.vider_structure.clicked.connect(self.vider)

        self.nom = ComboFixe()
        self.nom.setEditable(True)
        remplir_combo(self.nom, catalogue["options"], libelle_section)
        self.lignes = SpinFixe()
        self.lignes.setRange(0, 80)
        self.rimes = QLineEdit()
        self.ambiance = QLineEdit()
        self.intensite = ComboFixe()
        remplir_combo(self.intensite, catalogue["intensites"], libelle_reglage)
        self.vocal = ComboFixe()
        remplir_combo(self.vocal, catalogue["vocal_styles"], libelle_reglage)
        self.paroles = ComboFixe()
        remplir_combo(self.paroles, catalogue["section_paroles"], libelle_reglage)
        self.voix = QListWidget()
        self.voix.setMinimumHeight(36)
        self.voix.setMaximumHeight(140)
        self.voix.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        proteger_defilement(self.voix)
        self._zone_encore = QVBoxLayout()
        self._zone_encore.setContentsMargins(0, 0, 0, 0)
        self._zone_encore.setSpacing(4)
        self.note_repliques = QLabel("")
        self.note_repliques.setObjectName("discret")
        self.note_repliques.setWordWrap(True)
        self.note_repliques.setVisible(False)
        self._bloc_voix = QWidget()
        self._bloc_voix.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        bloc_voix = QVBoxLayout(self._bloc_voix)
        bloc_voix.setContentsMargins(0, 0, 0, 0)
        bloc_voix.setSpacing(4)
        bloc_voix.addWidget(self.voix)
        bloc_voix.addLayout(self._zone_encore)
        bloc_voix.addWidget(self.note_repliques)

        self._bloc_repliques = QWidget()
        self._bloc_repliques.setMinimumWidth(0)
        self._bloc_repliques.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        repliques = QVBoxLayout(self._bloc_repliques)
        repliques.setContentsMargins(0, 0, 0, 0)
        repliques.setSpacing(4)
        self._modes = QButtonGroup(self)
        self.mode_une = QRadioButton("Une voix")
        self.mode_ensemble = QRadioButton("Un ensemble")
        self.mode_alterner = QRadioButton("Une alternance")
        self.mode_liste = QRadioButton("Liste manuelle")
        for bouton in (self.mode_une, self.mode_ensemble, self.mode_alterner, self.mode_liste):
            bouton.setMinimumWidth(0)
            self._modes.addButton(bouton)
            repliques.addWidget(bouton)
            bouton.toggled.connect(self._sur_mode)
        self.note_seul = QLabel(
            "Une seule voix est citée. Vous pouvez passer à « Une voix », "
            "ou cocher une deuxième voix."
        )
        self.note_seul.setObjectName("discret")
        self.note_seul.setWordWrap(True)
        self.note_seul.setVisible(False)
        self.note_aucune = QLabel(
            "Cochez une voix pour utiliser l'ensemble, l'alternance ou une liste."
        )
        self.note_aucune.setObjectName("discret")
        self.note_aucune.setWordWrap(True)
        self.note_aucune.setVisible(False)
        self.note_inattendue = QLabel("Encore indiqué : réglage de répliques conservé.")
        self.note_inattendue.setObjectName("discret")
        self.note_inattendue.setWordWrap(True)
        self.note_inattendue.setVisible(False)
        repliques.addWidget(self.note_seul)
        repliques.addWidget(self.note_aucune)
        repliques.addWidget(self.note_inattendue)
        self._ligne_alterner = QWidget()
        ligne_alterner = QHBoxLayout(self._ligne_alterner)
        ligne_alterner.setContentsMargins(0, 0, 0, 0)
        ligne_alterner.addWidget(QLabel("Lignes avant de changer de voix"))
        self.spin_alterner = SpinFixe()
        self.spin_alterner.setRange(1, 80)
        self.spin_alterner.setValue(2)
        self.spin_alterner.setMinimumWidth(0)
        ligne_alterner.addWidget(self.spin_alterner)
        self.note_chaque_ligne = QLabel("à chaque ligne")
        self.note_chaque_ligne.setObjectName("discret")
        self.note_chaque_ligne.setVisible(False)
        ligne_alterner.addWidget(self.note_chaque_ligne)
        ligne_alterner.addStretch(1)
        self._ligne_alterner.setVisible(False)
        self.spin_alterner.valueChanged.connect(self._sur_spin_alterner)
        repliques.addWidget(self._ligne_alterner)
        self._zone_liste = QWidget()
        self._zone_liste.setMinimumWidth(0)
        liste_repliques = QVBoxLayout(self._zone_liste)
        liste_repliques.setContentsMargins(0, 0, 0, 0)
        liste_repliques.setSpacing(6)
        self._lignes_liste = QVBoxLayout()
        self._lignes_liste.setContentsMargins(0, 0, 0, 0)
        self._lignes_liste.setSpacing(6)
        self._widgets_lignes: list[_LigneReplique] = []
        liste_repliques.addLayout(self._lignes_liste)
        self.bouton_ajouter_ligne = QPushButton("Ajouter une ligne")
        self.bouton_ajouter_ligne.setMinimumWidth(0)
        self.bouton_ajouter_ligne.clicked.connect(lambda: self.ajouter_ligne_replique())
        liste_repliques.addWidget(self.bouton_ajouter_ligne, 0, Qt.AlignmentFlag.AlignLeft)
        self._zone_liste.setVisible(False)
        repliques.addWidget(self._zone_liste)

        self.note_instrumental_structure = QLabel("Les voix sont ignorées pour un instrumental.")
        self.note_instrumental_structure.setObjectName("discret")
        self.note_instrumental_structure.setWordWrap(True)
        self.note_instrumental_structure.setVisible(False)
        self.voix_libre = QLineEdit()
        self.voix_libre.setPlaceholderText("Voix libre, si besoin")
        self.interpretation = QLineEdit()
        self.interpretation.setPlaceholderText("Optionnel")
        self._bloc_langue = QWidget()
        bloc_langue = QVBoxLayout(self._bloc_langue)
        bloc_langue.setContentsMargins(0, 0, 0, 0)
        bloc_langue.setSpacing(4)
        self.langue_principale = QCheckBox(LANGUE_PRINCIPALE)
        self.langue_principale.setChecked(True)
        self.langues_section = SelecteurCategories(
            langues(),
            langue_autre(),
            etirer=False,
        )
        self.langue_libre = self.langues_section.libre
        bloc_langue.addWidget(self.langue_principale)
        bloc_langue.addWidget(self.langues_section)
        self.nom.currentTextChanged.connect(self._ecrire_details)
        self.lignes.valueChanged.connect(self._ecrire_details)
        self.rimes.textChanged.connect(self._ecrire_details)
        self.ambiance.textChanged.connect(self._ecrire_details)
        self.intensite.currentTextChanged.connect(self._ecrire_details)
        self.vocal.currentTextChanged.connect(self._ecrire_details)
        self.paroles.currentTextChanged.connect(self._ecrire_details)
        self.voix_libre.textChanged.connect(self._ecrire_details)
        self.interpretation.textChanged.connect(self._ecrire_details)
        self.langue_principale.toggled.connect(self._sur_langue_principale)
        self.langues_section.modifie.connect(self._sur_langues_section)
        self.voix.itemChanged.connect(lambda *_: self._ecrire_details())

        self.nom_perso = QLineEdit()
        self.nom_perso.setPlaceholderText("Nom de la structure")
        self.combo_perso = ComboFixe()
        enregistrer = QPushButton("Enregistrer")
        charger = QPushButton("Charger")
        effacer = QPushButton("Supprimer la sauvegarde")
        enregistrer.clicked.connect(self._enregistrer_perso)
        charger.clicked.connect(self._charger_perso)
        effacer.clicked.connect(self._supprimer_perso)

        details = QWidget()
        formulaire = QFormLayout(details)
        formulaire.addRow("Composant", self.nom)
        formulaire.addRow("Nombre de lignes (0 = au choix)", self.lignes)
        self.note_total_lignes = QLabel("")
        self.note_total_lignes.setObjectName("discret")
        self.note_total_lignes.setWordWrap(True)
        self.note_total_lignes.setVisible(False)
        formulaire.addRow(self.note_total_lignes)
        formulaire.addRow("Rimes", self.rimes)
        formulaire.addRow("Ambiance", self.ambiance)
        formulaire.addRow("Intensité", self.intensite)
        formulaire.addRow("Façon de chanter", self.vocal)
        formulaire.addRow("Contenu de la section", self.paroles)
        formulaire.addRow("Voix de cette section", self._bloc_voix)
        formulaire.addRow("Répliques", self._bloc_repliques)
        formulaire.addRow(self.note_instrumental_structure)
        formulaire.addRow("Voix libre", self.voix_libre)
        self._label_voix = formulaire.labelForField(self._bloc_voix)
        self._label_repliques = formulaire.labelForField(self._bloc_repliques)
        formulaire.addRow("Interprétation (anglais)", self.interpretation)
        formulaire.addRow("Langue", self._bloc_langue)
        self._details = details
        self._details.setEnabled(False)
        self.note_contradiction = QLabel("")
        self.note_contradiction.setObjectName("discret")
        self.note_contradiction.setWordWrap(True)
        self.note_contradiction.setVisible(False)

        ligne_modele = QHBoxLayout()
        ligne_modele.addWidget(self.modeles, 1)
        ligne_modele.addWidget(appliquer)
        ligne_libre = QHBoxLayout()
        ligne_libre.addWidget(self.nom_libre, 1)
        ligne_libre.addWidget(self.bouton_libre)
        ligne_ordre = QHBoxLayout()
        ligne_ordre.addWidget(self.monter)
        ligne_ordre.addWidget(self.descendre)
        ligne_ordre.addWidget(self.retirer)
        ligne_ordre.addWidget(self.vider_structure)
        ligne_perso = QHBoxLayout()
        ligne_perso.addWidget(self.nom_perso, 1)
        ligne_perso.addWidget(enregistrer)
        ligne_charge = QHBoxLayout()
        ligne_charge.addWidget(self.combo_perso, 1)
        ligne_charge.addWidget(charger)
        ligne_charge.addWidget(effacer)

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(QLabel("Modèle"))
        disposition.addLayout(ligne_modele)
        disposition.addWidget(QLabel("Composants disponibles"))
        disposition.addWidget(self.palette)
        disposition.addWidget(self.bouton_ajouter)
        disposition.addLayout(ligne_libre)
        disposition.addWidget(QLabel("Votre composition"))
        disposition.addWidget(self.liste)
        disposition.addLayout(ligne_ordre)
        note_balise = QLabel(
            "Le mot entre parenthèses est la balise comprise par Suno. Elle reste en anglais."
        )
        note_balise.setObjectName("discret")
        note_balise.setWordWrap(True)
        note_vide = QLabel(
            "Composition vide : l'IA proposera une forme adaptée au genre. Elle sera inscrite ici après la génération."
        )
        note_vide.setObjectName("discret")
        note_vide.setWordWrap(True)
        disposition.addWidget(note_balise)
        disposition.addWidget(note_vide)
        disposition.addWidget(QLabel("Détails du composant sélectionné"))
        disposition.addWidget(self._details)
        disposition.addWidget(self.note_contradiction)
        disposition.addWidget(QLabel("Structures personnelles"))
        disposition.addLayout(ligne_perso)
        disposition.addLayout(ligne_charge)
        self._maj_boutons()
        self._rafraichir_noms()

    @contextmanager
    def _geler(self):
        self._garde += 1
        try:
            yield
        finally:
            self._garde -= 1

    def sections(self) -> list[Section]:
        self._ecrire_details()
        return [Section.depuis(section.vers_dict()) for section in self._sections]

    def definir(self, sections, *, raccorder_souvenir: bool = False) -> None:
        anciens = list(self._sections)
        memoire = {}
        if raccorder_souvenir:
            memoire = {
                id(section): copy.deepcopy(self._souvenir.get(id(section)))
                for section in anciens
                if id(section) in self._souvenir
            }
        self._souvenir.clear()
        self._note_alignement = ""
        self._sections = [Section.depuis(section) for section in sections or []]
        if raccorder_souvenir and memoire:
            self._raccorder_souvenir(anciens, memoire)
        self._orphelines = {
            id(section): orphelines_initiales(section, self._voix_declarees(), self._ensemble)
            for section in self._sections
        }
        self._index = None
        self._remplir_liste(0 if self._sections else None)
        self.modifie.emit()

    def _raccorder_souvenir(self, anciens, memoire) -> None:
        """Raccroche le souvenir des lignes décochées quand la section n'a pas changé de voix."""
        from ..core.voix_proposition import apparier, repliques_identiques

        paires = apparier(anciens, self._sections)
        for index_nouveau, index_ancien in paires.items():
            ancien = anciens[index_ancien]
            nouveau = self._sections[index_nouveau]
            if list(ancien.voix_citees) != list(nouveau.voix_citees):
                continue
            if not repliques_identiques(ancien.repliques, nouveau.repliques):
                continue
            garde = memoire.get(id(ancien))
            if garde:
                self._souvenir[id(nouveau)] = garde

    def definir_voix(self, cartes: list[dict], ensemble: list[str]) -> None:
        """Met à jour les cases de la section sans perdre les clés encore là."""
        self._cartes_voix = [dict(carte) for carte in cartes or []]
        self._ensemble = list(ensemble or [])
        voix = self._voix_declarees()
        for section in self._sections:
            citees = list(section.voix_citees)
            section.voix = voix_de_section(
                voix,
                citees,
                self._ensemble,
                self._orphelines.get(id(section), []),
            )
            self._ecrire_repliques(section, citees, citees)
        citees = set()
        if self._index is not None and self._index < len(self._sections):
            citees = set(self._sections[self._index].voix_citees)
        with self._geler():
            self.voix.clear()
            for carte in self._cartes_voix:
                item = QListWidgetItem(carte.get("libelle") or carte.get("cle") or "Voix")
                item.setData(Qt.ItemDataRole.UserRole, carte.get("cle") or "")
                item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
                item.setCheckState(
                    Qt.CheckState.Checked
                    if carte.get("cle") in citees
                    else Qt.CheckState.Unchecked
                )
                self.voix.addItem(item)
            self._ajuster_hauteur_voix()
            self._peindre_encore()
        self._ecrire_details()

    def oublier_cles_absentes(self, presentes: set[str]) -> None:
        """Retire les clés des voix déclarées qui viennent de quitter le morceau.

        Une clé inconnue, encore indiquée dans une liste, reste.
        """
        voix = self._voix_declarees()
        declarees = {str(carte.get("cle")) for carte in self._cartes_voix if carte.get("cle")}
        retirees = {cle for cle in declarees if cle not in presentes}
        for section in self._sections:
            anciennes = list(section.voix_citees)
            if retirees:
                section.repliques = nettoyer_repliques(section.repliques, retirees)
                self._oublier_du_souvenir(section, retirees)
            section.voix_citees = [cle for cle in section.voix_citees if cle in presentes]
            section.voix = voix_de_section(
                voix,
                section.voix_citees,
                self._ensemble,
                self._orphelines.get(id(section), []),
            )
            self._ecrire_repliques(section, list(section.voix_citees), anciennes)
        if self._index is not None and self._index < len(self._sections):
            self._afficher_details(self._sections[self._index])

    def cocher_voix(self, cle: str, coche: bool = True) -> None:
        """Coche ou décoche une voix déclarée dans la section affichée."""
        for i in range(self.voix.count()):
            item = self.voix.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == cle:
                item.setCheckState(
                    Qt.CheckState.Checked if coche else Qt.CheckState.Unchecked
                )
                return

    def cles_citees(self) -> set[str]:
        cles: set[str] = set()
        for section in self._sections:
            cles.update(cle for cle in section.voix_citees if cle)
            cles.update(cles_dans_repliques(section.repliques))
        return cles

    def _voix_declarees(self) -> list[VoixNommee]:
        voix = []
        for carte in self._cartes_voix:
            personne = VoixNommee(
                cle=carte.get("cle") or "",
                nom=carte.get("nom") or "",
                qui=carte.get("qui") or "",
                facon=list(carte.get("facon") or []),
                effectif=carte.get("effectif") or "",
            )
            personne.numero_affiche = int(carte.get("numero") or 0)
            voix.append(personne)
        return voix

    def _ajuster_hauteur_voix(self) -> None:
        mesure = self.voix.fontMetrics().height()
        ligne = max(22, mesure + 8)
        nombre = max(1, self.voix.count())
        hauteur = min(140, 8 + ligne * nombre)
        self.voix.setFixedHeight(hauteur)

    def vider(self) -> None:
        self.definir([])

    def _remplir_liste(self, index) -> None:
        with self._geler():
            self.liste.clear()
            for section in self._sections:
                texte = self._texte_ligne_section(section)
                item = QListWidgetItem(texte)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                item.setToolTip(texte)
                self.liste.addItem(item)
            if index is None or not self._sections:
                self._index = None
                self.liste.setCurrentRow(-1)
                self._details.setEnabled(False)
            else:
                index = max(0, min(int(index), len(self._sections) - 1))
                self._index = index
                self.liste.setCurrentRow(index)
                self._details.setEnabled(True)
                self._afficher_details(self._sections[index])
            self._maj_boutons()
            self._maj_contradiction()

    def _selection(self, ligne: int) -> None:
        if self._garde:
            return
        self._ecrire_details()
        if ligne < 0 or ligne >= len(self._sections):
            self._index = None
            self._details.setEnabled(False)
            self._maj_boutons()
            self._maj_contradiction()
            return
        self._index = ligne
        self._details.setEnabled(True)
        self._afficher_details(self._sections[ligne])
        self._maj_boutons()
        self._maj_contradiction()

    def _afficher_details(self, section: Section) -> None:
        with self._geler():
            choisir_combo(self.nom, section.nom, libelle_section)
            self.lignes.setValue(int(section.lignes or 0))
            self.rimes.setText(section.rimes or "")
            self.ambiance.setText(section.ambiance or "")
            choisir_combo(self.intensite, section.intensite or "auto", libelle_reglage)
            choisir_combo(self.vocal, section.vocal or "auto", libelle_reglage)
            choisir_combo(self.paroles, section.paroles or "auto", libelle_reglage)
            citees = set(section.voix_citees or [])
            for i in range(self.voix.count()):
                item = self.voix.item(i)
                cle = item.data(Qt.ItemDataRole.UserRole) or ""
                item.setCheckState(
                    Qt.CheckState.Checked if cle in citees else Qt.CheckState.Unchecked
                )
            self._peindre_encore()
            self.voix_libre.setText(section.voix_libre or "")
            self.interpretation.setText(section.interpretation or "")
            self._montrer_langue(section.langue or "")
            self._afficher_repliques(section)
            self._note_alignement = ""
            self.note_total_lignes.clear()
            self.note_total_lignes.setVisible(False)

    def _ecrire_details(self, *_args) -> None:
        if self._garde or self._index is None or self._index >= len(self._sections):
            return
        section = self._sections[self._index]
        avant = section.vers_dict()
        section.nom = valeur_section(lire_combo(self.nom))
        section.lignes = int(self.lignes.value())
        section.rimes = self.rimes.text().strip()
        section.ambiance = self.ambiance.text().strip()
        section.intensite = lire_combo(self.intensite) or "auto"
        section.vocal = lire_combo(self.vocal) or "auto"
        section.paroles = lire_combo(self.paroles) or "auto"
        citees = [
            self.voix.item(i).data(Qt.ItemDataRole.UserRole) or ""
            for i in range(self.voix.count())
            if self.voix.item(i).checkState() == Qt.CheckState.Checked
        ]
        citees = [cle for cle in citees if cle]
        anciennes = list(section.voix_citees)
        avant_repliques = copy.deepcopy(section.repliques)
        section.voix_citees = citees
        if self._repli_sale:
            self._appliquer_repliques_saisies(section, citees)
            self._repli_sale = False
            if int(section.lignes or 0) != int(self.lignes.value()):
                with self._geler():
                    self.lignes.setValue(int(section.lignes or 0))
            self.note_total_lignes.setText(self._note_alignement)
            self.note_total_lignes.setVisible(bool(self._note_alignement))
        else:
            self._ecrire_repliques(section, citees, anciennes)
        if not self._affichage_repliques_a_jour(section):
            with self._geler():
                self._afficher_repliques(section)
        else:
            self._maj_champs_repliques(self._mode_widget())
            self._maj_disponibilite(section)
            self._maj_notes_repliques(section)
        section.voix = voix_de_section(
            self._voix_declarees(),
            citees,
            self._ensemble,
            self._orphelines.get(id(section), []),
        )
        section.voix_libre = self.voix_libre.text().strip()
        section.interpretation = self.interpretation.text().strip()
        section.langue = self._langue_choisie()
        if section.vers_dict() != avant:
            self.modifie.emit()
        item = self.liste.item(self._index)
        if item is not None:
            texte = self._texte_ligne_section(section)
            if item.text() != texte:
                item.setText(texte)
                item.setToolTip(texte)
        self._maj_contradiction()
        self._peindre_encore()

    def _sur_langue_principale(self, cochee: bool) -> None:
        if self._garde:
            return
        if cochee:
            self.langues_section.vider()
        self._ecrire_details()

    def _sur_langues_section(self) -> None:
        if self._garde:
            return
        if self.langues_section.valeurs():
            self.langue_principale.blockSignals(True)
            self.langue_principale.setChecked(False)
            self.langue_principale.blockSignals(False)
        elif not self.langue_principale.isChecked():
            self.langue_principale.blockSignals(True)
            self.langue_principale.setChecked(True)
            self.langue_principale.blockSignals(False)
        self._ecrire_details()

    def _montrer_langue(self, valeur: str) -> None:
        texte = str(valeur or "").strip()
        self.langue_principale.blockSignals(True)
        if not texte or est_langue_principale(texte):
            self.langue_principale.setChecked(True)
            self.langues_section.vider()
        else:
            self.langue_principale.setChecked(False)
            self.langues_section.definir(parties_langues(texte) or [texte])
        self.langue_principale.blockSignals(False)

    def _langue_choisie(self) -> str:
        if self.langue_principale.isChecked():
            return ""
        return langue_section_enregistree(texte_langues(self.langues_section.valeurs()))

    def _ecrire_repliques(self, section: Section, citees: list[str], anciennes: list[str]) -> None:
        """Laisse une liste, une alternance, ou un choix dont les cases n'ont pas bougé.

        Si les cases changent, « une voix » et « ensemble » sont recalculés.
        Une liste retire alors les lignes des voix décochées, sans changer de mode.
        """
        if list(anciennes) == list(citees):
            return
        if isinstance(section.repliques, dict):
            return
        if isinstance(section.repliques, list):
            self._semer_liste(section)
            section.repliques = self._projection_liste(section, citees)
            return
        section.repliques = repliques_automatiques(
            section.repliques,
            citees,
            self._voix_declarees(),
            self._ensemble,
        )

    def definir_instrumental(self, instrumental: bool) -> None:
        """Masque les voix de la section. Les valeurs restent."""
        self._instrumental = bool(instrumental)
        montrer = not self._instrumental
        self._bloc_voix.setVisible(montrer)
        self._bloc_repliques.setVisible(montrer)
        if self._label_voix is not None:
            self._label_voix.setVisible(montrer)
        if self._label_repliques is not None:
            self._label_repliques.setVisible(montrer)
        self.note_instrumental_structure.setVisible(self._instrumental)

    def choisir_repliques(self, mode: str) -> None:
        """Sélectionne un des quatre modes : une voix, ensemble, alterner, liste."""
        boutons = {
            "une voix": self.mode_une,
            "ensemble": self.mode_ensemble,
            "alterner": self.mode_alterner,
            "liste": self.mode_liste,
        }
        bouton = boutons.get(mode)
        if bouton is None or not bouton.isEnabled():
            return
        if bouton.isChecked():
            self._repli_sale = True
            self._preparer_mode(mode)
            self._ecrire_details()
            return
        bouton.setChecked(True)

    def ajouter_ligne_replique(self, cle: str | None = None, lignes: int = 2) -> None:
        """Ajoute une ligne et coche la voix déclarée."""
        if self._garde:
            return
        if not self.mode_liste.isChecked():
            if not self.mode_liste.isEnabled():
                return
            self.mode_liste.setChecked(True)
        choix = self._choix_voix()
        if not cle:
            citees = self._citees_cochees()
            for _libelle, valeur in choix:
                if valeur in citees:
                    cle = valeur
                    break
            if not cle and choix:
                cle = choix[0][1]
        if not cle:
            return
        self._repli_sale = True
        self._ajouter_widget_ligne(cle, lignes, choix)
        if cle in {valeur for _libelle, valeur in choix}:
            self._cocher_cle(cle, True)
        if self._repli_sale:
            self._ecrire_details()

    def monter_ligne_replique(self, index: int) -> None:
        self._deplacer_ligne(index, -1)

    def descendre_ligne_replique(self, index: int) -> None:
        self._deplacer_ligne(index, 1)

    def lignes_replique(self) -> list[dict]:
        """Les lignes affichées : clé et nombre de lignes."""
        return [{"voix": ligne.cle(), "lignes": ligne.lignes()} for ligne in self._widgets_lignes]

    def _sur_mode(self, coche: bool) -> None:
        if self._garde or not coche:
            return
        mode = self._mode_widget()
        self._preparer_mode(mode)
        self._repli_sale = True
        self._ecrire_details()

    def _sur_spin_alterner(self, _valeur: int) -> None:
        if self._garde or not self.mode_alterner.isChecked():
            return
        self._repli_sale = True
        self._ecrire_details()

    def _preparer_mode(self, mode: str) -> None:
        section = self._section_courante()
        with self._geler():
            if mode == "liste" and section is not None:
                if isinstance(section.repliques, list):
                    self._semer_liste(section)
                self._peindre_lignes(self._projection_liste(section, self._citees_cochees()))
            if mode == "alterner":
                memoire = self._souvenir.get(id(section), {}) if section is not None else {}
                garde = memoire.get("alterner")
                if _est_alterner(section.repliques) if section is not None else False:
                    self.spin_alterner.setValue(_nombre_saisi(section.repliques.get("lignes", 2)))
                elif _est_alterner(garde):
                    self.spin_alterner.setValue(_nombre_saisi(garde.get("lignes", 2)))
                else:
                    self.spin_alterner.setValue(2)
            self._maj_champs_repliques(mode)

    def _appliquer_repliques_saisies(self, section: Section, citees: list[str]) -> None:
        mode = self._mode_widget()
        self._note_alignement = ""
        if mode == "une voix":
            section.repliques = "une voix"
            return
        if mode == "ensemble":
            section.repliques = "ensemble"
            return
        if mode == "alterner":
            section.repliques = {"mode": "alterner", "lignes": int(self.spin_alterner.value())}
            self._souvenir.setdefault(id(section), {})["alterner"] = copy.deepcopy(section.repliques)
            return
        if mode == "liste":
            self._fusionner_liste(section, self.lignes_replique(), citees)
            section.repliques = self._projection_liste(section, citees)
            self._note_alignement = aligner_lignes_liste(section)
            return

    def _affichage_repliques_a_jour(self, section: Section) -> bool:
        repliques = section.repliques
        mode = self._mode_widget()
        if repliques == "une voix":
            return mode == "une voix"
        if repliques == "ensemble":
            return mode == "ensemble"
        if _est_alterner(repliques):
            return (
                mode == "alterner"
                and int(self.spin_alterner.value()) == _nombre_saisi(repliques.get("lignes", 2))
            )
        if isinstance(repliques, list):
            attendu = [
                {"voix": str(item.get("voix") or ""), "lignes": _nombre_saisi(item.get("lignes", 2))}
                for item in repliques
                if isinstance(item, dict)
            ]
            return mode == "liste" and self.lignes_replique() == attendu
        return mode == ""

    def _afficher_repliques(self, section: Section) -> None:
        repliques = section.repliques
        self._modes.setExclusive(False)
        for bouton in (self.mode_une, self.mode_ensemble, self.mode_alterner, self.mode_liste):
            bouton.setChecked(False)
        if repliques == "une voix":
            self.mode_une.setChecked(True)
        elif repliques == "ensemble":
            self.mode_ensemble.setChecked(True)
        elif _est_alterner(repliques):
            self.mode_alterner.setChecked(True)
            self.spin_alterner.setValue(_nombre_saisi(repliques.get("lignes", 2)))
            self._souvenir.setdefault(id(section), {})["alterner"] = copy.deepcopy(repliques)
        elif isinstance(repliques, list):
            self.mode_liste.setChecked(True)
            self._semer_liste(section)
            self._peindre_lignes(repliques)
        self._modes.setExclusive(True)
        mode = self._mode_widget()
        self._maj_champs_repliques(mode)
        self._maj_disponibilite(section)
        self._maj_notes_repliques(section)

    def _maj_champs_repliques(self, mode: str) -> None:
        self._ligne_alterner.setVisible(mode == "alterner")
        self._zone_liste.setVisible(mode == "liste")
        self.note_chaque_ligne.setVisible(
            mode == "alterner" and int(self.spin_alterner.value()) == 1
        )

    def _texte_ligne_section(self, section: Section) -> str:
        """Nom de la section, puis le mode et les voix quand ils sont choisis."""
        nom = libelle_section(section.nom)
        mode = libelle_mode_repliques(section.repliques)
        voix = self._noms_voix_citees(section)
        if mode == "Une voix" and not voix:
            return nom
        suite = []
        if mode:
            suite.append(mode)
        if voix:
            suite.append(voix)
        if not suite:
            return nom
        return f"{nom} — " + " · ".join(suite)

    def _noms_voix_citees(self, section: Section) -> str:
        par_cle = {
            str(carte.get("cle")): carte.get("libelle") or carte.get("cle")
            for carte in self._cartes_voix
            if carte.get("cle")
        }
        noms = []
        for cle in section.voix_citees or []:
            nom = par_cle.get(str(cle)) or str(cle)
            if nom and nom not in noms:
                noms.append(nom)
        return ", ".join(noms)

    def _maj_disponibilite(self, section: Section | None) -> None:
        nombre = len(self._citees_cochees())
        mode = self._mode_widget()
        inattendue = bool(section is not None and isinstance(section.repliques, dict) and not _est_alterner(section.repliques))
        if inattendue or nombre > 0:
            for bouton in (self.mode_une, self.mode_ensemble, self.mode_alterner, self.mode_liste):
                bouton.setEnabled(True)
            return
        self.mode_une.setEnabled(True)
        self.mode_ensemble.setEnabled(mode == "ensemble")
        self.mode_alterner.setEnabled(mode == "alterner")
        self.mode_liste.setEnabled(mode == "liste")

    def _maj_notes_repliques(self, section: Section | None) -> None:
        citees = self._citees_cochees()
        mode = self._mode_widget()
        inattendue = bool(section is not None and isinstance(section.repliques, dict) and not _est_alterner(section.repliques))
        seul = False
        if section is not None and section.repliques == "ensemble" and len(citees) == 1:
            seul = not self._est_groupe(citees[0])
        self.note_seul.setVisible(seul)
        self.note_aucune.setVisible(len(citees) == 0)
        self.note_inattendue.setVisible(inattendue and mode == "")
        if mode == "liste":
            self.note_repliques.setVisible(False)

    def _mode_widget(self) -> str:
        if self.mode_une.isChecked():
            return "une voix"
        if self.mode_ensemble.isChecked():
            return "ensemble"
        if self.mode_alterner.isChecked():
            return "alterner"
        if self.mode_liste.isChecked():
            return "liste"
        return ""

    def _section_courante(self) -> Section | None:
        if self._index is None or self._index >= len(self._sections):
            return None
        return self._sections[self._index]

    def _citees_cochees(self) -> list[str]:
        citees = []
        for i in range(self.voix.count()):
            item = self.voix.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                cle = item.data(Qt.ItemDataRole.UserRole) or ""
                if cle:
                    citees.append(str(cle))
        return citees

    def _cles_declarees(self) -> set[str]:
        return {str(carte.get("cle")) for carte in self._cartes_voix if carte.get("cle")}

    def _choix_voix(self) -> list[tuple[str, str]]:
        choix = []
        for carte in self._cartes_voix:
            cle = str(carte.get("cle") or "")
            if not cle:
                continue
            choix.append((carte.get("libelle") or cle, cle))
        return choix

    def _est_groupe(self, cle: str) -> bool:
        for carte in self._cartes_voix:
            if carte.get("cle") == cle:
                return carte.get("effectif") == "plusieurs"
        return False

    def _memoire(self, section: Section) -> dict:
        return self._souvenir.setdefault(id(section), {"liste": None, "alterner": None})

    def _semer_liste(self, section: Section) -> None:
        memoire = self._memoire(section)
        if memoire.get("liste") is None and isinstance(section.repliques, list):
            memoire["liste"] = [
                {"voix": str(item.get("voix") or ""), "lignes": _nombre_saisi(item.get("lignes", 2))}
                for item in section.repliques
                if isinstance(item, dict)
            ]

    def _projection_liste(self, section: Section, citees: list[str]) -> list[dict]:
        memoire = self._souvenir.get(id(section), {})
        liste = memoire.get("liste")
        if liste is None:
            if isinstance(section.repliques, list):
                liste = section.repliques
            else:
                liste = []
        presentes = set(citees)
        declarees = self._cles_declarees()
        ecrite = []
        for item in liste:
            if not isinstance(item, dict):
                continue
            cle = str(item.get("voix") or "")
            if not cle:
                continue
            if cle in declarees and cle not in presentes:
                continue
            ecrite.append({"voix": cle, "lignes": _nombre_saisi(item.get("lignes", 2))})
        return ecrite

    def _fusionner_liste(self, section: Section, visibles: list[dict], citees: list[str]) -> None:
        memoire = self._memoire(section)
        ancien = list(memoire.get("liste") or [])
        if not ancien and isinstance(section.repliques, list):
            ancien = [
                {"voix": str(item.get("voix") or ""), "lignes": _nombre_saisi(item.get("lignes", 2))}
                for item in section.repliques
                if isinstance(item, dict)
            ]
        declarees = self._cles_declarees()
        garees = {cle for cle in declarees if cle not in citees}
        resultat = []
        index = 0
        for item in ancien:
            cle = str(item.get("voix") or "")
            if cle in garees:
                resultat.append({"voix": cle, "lignes": _nombre_saisi(item.get("lignes", 2))})
                continue
            if index < len(visibles):
                resultat.append(visibles[index])
                index += 1
        while index < len(visibles):
            resultat.append(visibles[index])
            index += 1
        memoire["liste"] = resultat

    def _oublier_du_souvenir(self, section: Section, retirees: set[str]) -> None:
        memoire = self._souvenir.get(id(section))
        if not memoire or not memoire.get("liste"):
            return
        memoire["liste"] = [item for item in memoire["liste"] if item.get("voix") not in retirees]

    def _peindre_lignes(self, lignes) -> None:
        while self._widgets_lignes:
            ligne = self._widgets_lignes.pop()
            ligne.setParent(None)
            ligne.deleteLater()
        choix = self._choix_voix()
        for item in lignes or []:
            if not isinstance(item, dict):
                continue
            self._ajouter_widget_ligne(
                str(item.get("voix") or ""),
                _nombre_saisi(item.get("lignes", 2)),
                choix,
            )

    def _ajouter_widget_ligne(self, cle: str, lignes: int, choix: list[tuple[str, str]] | None = None) -> None:
        if choix is None:
            choix = self._choix_voix()
        ligne = _LigneReplique()
        ligne.definir(cle, lignes, choix)
        ligne.modifie.connect(lambda ligne=ligne: self._sur_ligne_modifiee(ligne))
        ligne.retiree.connect(lambda ligne=ligne: self._retirer_ligne(ligne))
        ligne.montee.connect(lambda ligne=ligne: self._deplacer_widget(ligne, -1))
        ligne.descendue.connect(lambda ligne=ligne: self._deplacer_widget(ligne, 1))
        self._widgets_lignes.append(ligne)
        self._lignes_liste.addWidget(ligne)

    def _sur_ligne_modifiee(self, _ligne: _LigneReplique) -> None:
        if self._garde:
            return
        self._repli_sale = True
        self._aligner_coches_sur_lignes()
        if self._repli_sale:
            self._ecrire_details()

    def _retirer_ligne(self, ligne: _LigneReplique) -> None:
        if self._garde or ligne not in self._widgets_lignes:
            return
        cle = ligne.cle()
        self._widgets_lignes.remove(ligne)
        ligne.setParent(None)
        ligne.deleteLater()
        self._repli_sale = True
        self._ecrire_details()
        reste = any(autre.cle() == cle for autre in self._widgets_lignes)
        if cle in self._cles_declarees() and not reste:
            self._cocher_cle(cle, False)

    def _deplacer_ligne(self, index: int, sens: int) -> None:
        if index < 0 or index >= len(self._widgets_lignes):
            return
        self._deplacer_widget(self._widgets_lignes[index], sens)

    def _deplacer_widget(self, ligne: _LigneReplique, sens: int) -> None:
        if self._garde or ligne not in self._widgets_lignes:
            return
        index = self._widgets_lignes.index(ligne)
        cible = index + sens
        if cible < 0 or cible >= len(self._widgets_lignes):
            return
        self._widgets_lignes[index], self._widgets_lignes[cible] = (
            self._widgets_lignes[cible],
            self._widgets_lignes[index],
        )
        self._repli_sale = True
        self._poser_ordre_lignes()
        self._ecrire_details()

    def _poser_ordre_lignes(self) -> None:
        while self._lignes_liste.count():
            self._lignes_liste.takeAt(0)
        for ligne in self._widgets_lignes:
            self._lignes_liste.addWidget(ligne)

    def _aligner_coches_sur_lignes(self) -> None:
        voulues = {ligne.cle() for ligne in self._widgets_lignes if ligne.cle() in self._cles_declarees()}
        for i in range(self.voix.count()):
            item = self.voix.item(i)
            cle = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if cle in voulues and item.checkState() != Qt.CheckState.Checked:
                item.setCheckState(Qt.CheckState.Checked)

    def _cocher_cle(self, cle: str, coche: bool) -> None:
        for i in range(self.voix.count()):
            item = self.voix.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == cle:
                etat = Qt.CheckState.Checked if coche else Qt.CheckState.Unchecked
                if item.checkState() != etat:
                    item.setCheckState(etat)
                return

    def _peindre_encore(self) -> None:
        while self._zone_encore.count():
            element = self._zone_encore.takeAt(0)
            widget = element.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        section = None
        if self._index is not None and self._index < len(self._sections):
            section = self._sections[self._index]
        orphelines = self._orphelines.get(id(section), []) if section is not None else []
        expliquees = {
            label.casefold()
            for label in voix_de_section(
                self._voix_declarees(),
                list(section.voix_citees) if section is not None else [],
                self._ensemble,
                [],
            )
        }
        for label in orphelines:
            if label.casefold() in expliquees:
                continue
            texte = QLabel(f"Encore indiqué : {label}")
            texte.setWordWrap(True)
            texte.setMinimumWidth(0)
            retirer = QPushButton("Retirer")
            retirer.clicked.connect(lambda _coche=False, nom=label: self._retirer_orpheline(nom))
            ligne = QWidget()
            disposition = QHBoxLayout(ligne)
            disposition.setContentsMargins(0, 0, 0, 0)
            disposition.addWidget(texte, 1)
            disposition.addWidget(retirer)
            self._zone_encore.addWidget(ligne)
        manquantes = []
        if section is not None:
            presentes = {carte.get("cle") for carte in self._cartes_voix}
            manquantes = [
                cle for cle in cles_dans_repliques(section.repliques) if cle not in presentes
            ]
        self.note_repliques.setText(
            "Encore indiqué : " + ", ".join(manquantes) if manquantes else ""
        )
        self.note_repliques.setVisible(bool(manquantes) and not self.mode_liste.isChecked())

    def _retirer_orpheline(self, label: str) -> None:
        if self._index is None or self._index >= len(self._sections):
            return
        section = self._sections[self._index]
        self._orphelines[id(section)] = [
            item for item in self._orphelines.get(id(section), []) if item != label
        ]
        self._ecrire_details()

    def _maj_contradiction(self) -> None:
        section = None
        if self._index is not None and self._index < len(self._sections):
            section = self._sections[self._index]
        note = avertissement_section(section)
        self.note_contradiction.setText(note)
        self.note_contradiction.setVisible(bool(note))

    def _maj_boutons(self) -> None:
        nombre = len(self._sections)
        index = self._index
        self.monter.setEnabled(index is not None and index > 0)
        self.descendre.setEnabled(index is not None and index < nombre - 1)
        self.retirer.setEnabled(index is not None)
        self.vider_structure.setEnabled(nombre > 0)

    def _appliquer_modele(self) -> None:
        nom = self.modeles.currentText()
        modele = structure_catalogue()["templates"].get(nom) or []
        if not modele:
            self.message.emit(
                "Le modèle « Personnalisée » ne change pas la composition. "
                "Ajoutez les composants depuis la liste.",
                "attention",
            )
            return
        if self._sections and not confirmer(
            self,
            "Modèle",
            f"Remplacer la composition actuelle par « {nom} » ?",
            "Remplacer",
            "Annuler",
        ):
            return
        self.definir([Section(nom=section) for section in modele])

    def _ajouter_palette(self) -> None:
        item = self.palette.currentItem()
        if item is None:
            self.message.emit("Choisissez un composant dans la liste.", "attention")
            return
        nom = item.data(Qt.ItemDataRole.UserRole) or item.text()
        self._ajouter_nom(str(nom))

    def _ajouter_libre(self) -> None:
        nom = valeur_section(self.nom_libre.text())
        if not nom:
            self.message.emit(
                "Écrivez un nom, ou choisissez un composant dans la liste.",
                "attention",
            )
            return
        self._ajouter_nom(nom)
        self.nom_libre.clear()

    def _ajouter_nom(self, nom: str) -> None:
        self._ecrire_details()
        self._sections.append(Section(nom=nom))
        self._remplir_liste(len(self._sections) - 1)
        self.modifie.emit()

    def _monter(self) -> None:
        self._deplacer(-1)

    def _descendre(self) -> None:
        self._deplacer(1)

    def _deplacer(self, sens: int) -> None:
        if self._index is None:
            return
        cible = self._index + sens
        if cible < 0 or cible >= len(self._sections):
            return
        self._ecrire_details()
        self._sections[self._index], self._sections[cible] = (
            self._sections[cible],
            self._sections[self._index],
        )
        self._remplir_liste(cible)
        self.modifie.emit()

    def _supprimer(self) -> None:
        if self._index is None:
            return
        del self._sections[self._index]
        suivant = min(self._index, len(self._sections) - 1)
        self._index = None
        self._remplir_liste(suivant if self._sections else None)
        self.modifie.emit()

    def recharger_noms(self) -> None:
        self._rafraichir_noms()

    def _rafraichir_noms(self) -> None:
        data, _erreurs = charger_structures(self.dossier)
        courant = self.combo_perso.currentText()
        self.combo_perso.clear()
        self.combo_perso.addItems(sorted(data))
        if courant:
            self.combo_perso.setCurrentText(courant)

    def _enregistrer_perso(self) -> None:
        nom = self.nom_perso.text().strip()
        if not nom:
            self.message.emit("Donnez un nom à la structure.", "erreur")
            return
        data, erreurs = charger_structures(self.dossier)
        if erreurs:
            self.message.emit(erreurs[0] + " Le fichier n'a pas été modifié.", "erreur")
            return
        if nom in data and not confirmer(
            self,
            "Structure",
            f"Une structure nommée « {nom} » existe déjà. La remplacer ?",
            "Remplacer",
            "Annuler",
        ):
            return
        try:
            enregistrer_structure(self.dossier, nom, self.sections())
        except ErreurStockage as erreur:
            self.message.emit(str(erreur), "erreur")
            return
        self._rafraichir_noms()
        self.combo_perso.setCurrentText(nom)
        self.message.emit(f"Structure « {nom} » enregistrée.", "ok")

    def _charger_perso(self) -> None:
        nom = self.combo_perso.currentText().strip()
        if not nom:
            self.message.emit("Choisissez une structure à charger.", "erreur")
            return
        data, erreurs = charger_structures(self.dossier)
        if erreurs:
            self.message.emit(erreurs[0], "erreur")
            return
        bloc = data.get(nom)
        if not isinstance(bloc, dict):
            self.message.emit(f"Structure « {nom} » introuvable.", "erreur")
            return
        sections = [Section.depuis(item) for item in (bloc.get("structure") or [])]
        self._relier_anciennes_cases(sections)
        self.definir(sections)
        self.nom_perso.setText(nom)
        self.message.emit(f"Structure « {nom} » chargée.", "ok")

    def _relier_anciennes_cases(self, sections: list[Section]) -> None:
        """Relie d'anciennes cases aux voix déjà déclarées.

        On ne touche pas une section déjà citée, ni des répliques précises.
        Le geste Duo, Trio ou chœur cité est retiré des restes : il vit dans
        les citations et dans « ensemble ».
        """
        voix = self._voix_declarees()
        presentes = {personne.cle for personne in voix if personne.cle}
        projet = Projet(voix=list(voix), ensemble=list(self._ensemble))
        gestes = {
            " ".join(str(nom).split()).casefold()
            for nom in (voix_types().get("Ensembles") or [])
        }
        for section in sections:
            if section.voix_citees or isinstance(section.repliques, (list, dict)):
                continue
            poser_cites(section, projet)
            section.voix_citees = [cle for cle in section.voix_citees if cle in presentes]
            if section.repliques != "ensemble":
                continue
            if not section.voix_citees:
                section.repliques = "une voix"
                continue
            section.voix = [
                label
                for label in section.voix
                if " ".join(str(label).split()).casefold() not in gestes
            ]

    def _supprimer_perso(self) -> None:
        nom = self.combo_perso.currentText().strip()
        if not nom:
            return
        if not confirmer(
            self,
            "Structure",
            f"Supprimer la structure « {nom} » ?",
            "Supprimer",
            "Annuler",
        ):
            return
        try:
            supprimer_structure(self.dossier, nom)
        except ErreurStockage as erreur:
            self.message.emit(str(erreur), "erreur")
            return
        self._rafraichir_noms()
        self.message.emit(f"Structure « {nom} » supprimée.", "ok")
