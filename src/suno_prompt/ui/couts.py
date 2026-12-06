"""Onglet Coûts : chiffres, filtres, tableaux. Le journal n'est jamais réécrit."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.bilan_couts import copies_du_dossier, ecrire_csv, vue
from ..storage.journal_couts import chemin_journal_couts, lire_journal_couts
from .controles import ComboFixe

_ENTETES = (
    "Date",
    "Fournisseur",
    "Modèle",
    "Type",
    "Chanson",
    "Titre",
    "Statut",
    "Coût",
    "Entrée",
    "Sortie",
    "Raisonnement",
    "Pointe",
)
_INFOBULLES = (
    "Date locale",
    "Fournisseur",
    "Modèle",
    "Type d'appel",
    "Fichier de la chanson",
    "Titre",
    "Statut",
    "Coût",
    "Jetons entrée",
    "Jetons sortie",
    "Jetons raisonnement",
    "Heure de pointe",
)
_MOIS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
_STYLE_CHIFFRE = "font-size: 16px; font-weight: 600; background: transparent;"


class _LigneTri(QTreeWidgetItem):
    """Trie sur la valeur rangée dans la colonne, pas sur le texte affiché."""

    def __lt__(self, autre: QTreeWidgetItem) -> bool:
        arbre = self.treeWidget()
        colonne = arbre.sortColumn() if arbre is not None else 0
        gauche = self.data(colonne, Qt.ItemDataRole.UserRole)
        droite = autre.data(colonne, Qt.ItemDataRole.UserRole)
        if (
            isinstance(gauche, (int, float))
            and isinstance(droite, (int, float))
            and not isinstance(gauche, bool)
            and not isinstance(droite, bool)
        ):
            return float(gauche) < float(droite)
        return str(gauche if gauche is not None else "").casefold() < str(
            droite if droite is not None else ""
        ).casefold()


class PageCouts(QWidget):
    def __init__(self, dossier):
        super().__init__()
        self.dossier = Path(dossier)
        self._lignes: list[dict] = []
        self._copies: set[str] = set()
        self._vue: dict = {}
        self._apercu: dict = {}
        self._repartition: dict = {}
        self._garde = False

        self.totaux = _chiffre("Tout\n—\n0 chanson")
        self.chiffre_mois = _chiffre("Ce mois-ci\n—")
        self.chiffre_semaine = _chiffre("Cette semaine\n—")
        self.chiffre_aujourdhui = _chiffre("Aujourd'hui\n—")
        self.assistant = _chiffre("Assistant :\n—")
        self.statuts = QLabel("Ok : — · Erreur : — · Annulé : — · Historique : —")
        self.statuts.setObjectName("discret")
        self.statuts.setWordWrap(True)
        self.periodes = QLabel("Jours : — · Semaines : — · Mois : —")
        self.periodes.setWordWrap(True)
        self.repartitions = QLabel("Chansons : —")
        self.repartitions.setWordWrap(True)
        self._libelles = (self.totaux, self.statuts, self.assistant, self.periodes, self.repartitions)
        for libelle in (self.statuts, self.periodes, self.repartitions):
            libelle.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        self.libelle_periode = QLabel("Période")
        self.libelle_fournisseur = QLabel("Fournisseur")
        self.libelle_type = QLabel("Type")
        self.libelle_chanson = QLabel("Chanson")
        self.periode = ComboFixe()
        self.fournisseur = ComboFixe()
        self.type_appel = ComboFixe()
        self.chanson = ComboFixe()
        for combo in (self.periode, self.fournisseur, self.type_appel, self.chanson):
            combo.setSizeAdjustPolicy(ComboFixe.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(14)
            combo.setMinimumWidth(110)
            combo.setMaximumWidth(180)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.currentIndexChanged.connect(self._afficher)
        self.bouton_exporter = QPushButton("Exporter le CSV")
        self.bouton_exporter.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.bouton_exporter.clicked.connect(self._choisir_export)

        self.grain = ComboFixe()
        self.grain.addItem("Par mois", "mois")
        self.grain.addItem("Par semaine", "semaine")
        self.grain.addItem("Par jour", "jour")
        self.grain.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.grain.currentIndexChanged.connect(self._montrer_periodes)
        self.table_periodes = _tableau_simple(("Période", "Montant", "Lignes"))
        self.table_fournisseurs = _tableau_simple(("Fournisseur", "Modèle", "Montant", "Lignes"))
        self.libelle_fournisseurs = QLabel("Fournisseurs")
        self.table_chansons = _tableau_simple(("Chanson", "Montant", "Lignes"))
        self.table_chansons.setToolTip("Cliquer une chanson filtre le détail.")
        self.table_chansons.itemClicked.connect(self._choisir_chanson)

        self.libelle_detail = QLabel("Détail")
        self.libelle_detail.setObjectName("titre_section")
        self.detail = _tableau_detail()
        self.detail.setMinimumHeight(80)
        self.titre_historique = QLabel("Historique")
        self.titre_historique.setObjectName("titre_section")
        self.historique = _tableau_detail()
        self.historique.setMinimumHeight(72)

        zone_cles = QHBoxLayout()
        zone_cles.setSpacing(12)
        zone_cles.addWidget(self.totaux, 2)
        zone_cles.addWidget(self.chiffre_mois, 1)
        zone_cles.addWidget(self.chiffre_semaine, 1)
        zone_cles.addWidget(self.chiffre_aujourdhui, 1)
        zone_cles.addWidget(self.assistant, 1)

        filtres = QHBoxLayout()
        filtres.setSpacing(8)
        for libelle, combo in (
            (self.libelle_periode, self.periode),
            (self.libelle_fournisseur, self.fournisseur),
            (self.libelle_type, self.type_appel),
            (self.libelle_chanson, self.chanson),
        ):
            libelle.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            filtres.addWidget(libelle)
            filtres.addWidget(combo, 1)
        filtres.addWidget(self.bouton_exporter)

        entete_periode = QHBoxLayout()
        entete_periode.addWidget(self.periodes, 1)
        entete_periode.addWidget(self.grain)
        colonne_periodes = QVBoxLayout()
        colonne_periodes.setSpacing(4)
        colonne_periodes.addLayout(entete_periode)
        colonne_periodes.addWidget(self.table_periodes, 1)
        colonne_fournisseurs = QVBoxLayout()
        colonne_fournisseurs.setSpacing(4)
        colonne_fournisseurs.addWidget(self.libelle_fournisseurs)
        colonne_fournisseurs.addWidget(self.table_fournisseurs, 1)
        colonne_chansons = QVBoxLayout()
        colonne_chansons.setSpacing(4)
        colonne_chansons.addWidget(self.repartitions)
        colonne_chansons.addWidget(self.table_chansons, 1)
        self.zone_repartitions = QWidget()
        bandes = QHBoxLayout(self.zone_repartitions)
        bandes.setContentsMargins(0, 0, 0, 0)
        bandes.setSpacing(8)
        bandes.addLayout(colonne_periodes, 1)
        bandes.addLayout(colonne_fournisseurs, 1)
        bandes.addLayout(colonne_chansons, 1)
        self.zone_repartitions.setFixedHeight(156)

        racine = QVBoxLayout(self)
        racine.setContentsMargins(12, 8, 12, 8)
        racine.setSpacing(6)
        racine.addLayout(zone_cles)
        racine.addWidget(self.statuts)
        racine.addLayout(filtres)
        racine.addWidget(self.zone_repartitions)
        racine.addWidget(self.libelle_detail)
        racine.addWidget(self.detail, 1)
        racine.addWidget(self.titre_historique)
        racine.addWidget(self.historique, 1)

    def rafraichir(self) -> None:
        """Relit le journal. N'ouvre le fichier qu'en lecture."""
        self._lignes = lire_journal_couts(self.dossier)
        self._copies = copies_du_dossier(self.dossier)
        self._reposer_filtres()
        self._afficher()

    def exporter_csv(self, chemin) -> None:
        """Écrit le détail affiché. Refuse le fichier du journal."""
        if not self._vue:
            self.rafraichir()
        cible = Path(chemin)
        journal = chemin_journal_couts(self.dossier)
        if cible.resolve() == journal.resolve():
            return
        ecrire_csv(cible, self._vue)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ajuster_libelles()

    def _choisir_export(self) -> None:
        chemin, _filtre = QFileDialog.getSaveFileName(
            self,
            "Exporter les coûts",
            "couts.csv",
            "CSV (*.csv)",
        )
        if chemin:
            self.exporter_csv(chemin)

    def _choisir_chanson(self, item: QTreeWidgetItem, _colonne: int) -> None:
        fichier = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if not isinstance(fichier, str) or not fichier:
            return
        index = self.chanson.findData(fichier)
        if index >= 0:
            self.chanson.setCurrentIndex(index)

    def _afficher(self, _index: int = 0) -> None:
        if self._garde:
            return
        periode = self._valeur(self.periode, "tout")
        fournisseur = self._valeur(self.fournisseur, "")
        type_appel = self._valeur(self.type_appel, "")
        chanson = self._valeur(self.chanson, "")
        self._apercu = vue(self._lignes, copies=self._copies)
        self._repartition = vue(
            self._lignes,
            copies=self._copies,
            periode=periode,
            fournisseur=fournisseur,
            type_appel=type_appel,
        )
        self._vue = vue(
            self._lignes,
            copies=self._copies,
            periode=periode,
            fournisseur=fournisseur,
            type_appel=type_appel,
            chanson=chanson,
        )
        self._ecrire_textes()
        self._montrer_periodes()
        _remplir_couples(self.table_fournisseurs, self._repartition["par_fournisseur"])
        _remplir_chansons(self.table_chansons, self._repartition["par_chanson"])
        _marquer_chanson(self.table_chansons, chanson)
        _remplir_detail(self.detail, self._vue["detail"])
        _remplir_detail(self.historique, self._vue["historique"])
        montrer_historique = not type_appel
        self.titre_historique.setVisible(montrer_historique)
        self.historique.setVisible(montrer_historique)
        self._ajuster_libelles()

    def _ecrire_textes(self) -> None:
        apercu = self._apercu
        maintenant = datetime.now()
        jour = maintenant.strftime("%Y-%m-%d")
        mois = maintenant.strftime("%Y-%m")
        lundi = (maintenant.date() - timedelta(days=maintenant.weekday())).isoformat()
        nombre = apercu["nombre_chansons"]
        mot = _mot(nombre, "chanson", "chansons")
        texte = f"Tout\n{_montant_total(apercu)}\n{nombre} {mot}"
        if apercu["nombre_copies"]:
            texte += "\nles copies ne sont pas recomptées"
        self.totaux.setText(texte)
        self.totaux.setToolTip(
            "Chansons distinctes dans tout le journal. "
            "Une copie n'est pas recomptée. "
            "Un coût sans fichier n'est pas compté comme une chanson."
        )
        self.chiffre_mois.setText("Ce mois-ci\n" + _montant_groupe(apercu["par_mois"].get(mois)))
        self.chiffre_semaine.setText("Cette semaine\n" + _montant_groupe(apercu["par_semaine"].get(lundi)))
        self.chiffre_aujourdhui.setText("Aujourd'hui\n" + _montant_groupe(apercu["par_jour"].get(jour)))
        self.assistant.setText("Assistant :\n" + _montant_bloc(apercu["assistant"]))
        appels = _mot(apercu["assistant"]["nombre"], "appel", "appels")
        self.assistant.setToolTip(f"{apercu['assistant']['nombre']} {appels}")
        statuts = apercu["statuts"]
        self.statuts.setText(
            "Ok : "
            + _petit(statuts["ok"])
            + " · Erreur : "
            + _petit(statuts["erreur"])
            + " · Annulé : "
            + _petit(statuts["annulé"])
            + " · Historique : "
            + _petit(apercu["historique_total"])
        )
        repartition = self._repartition
        self.periodes.setText(
            f"Jours : {len(repartition['par_jour'])}"
            f" · Semaines : {len(repartition['par_semaine'])}"
            f" · Mois : {len(repartition['par_mois'])}"
        )
        chansons = repartition["nombre_chansons"]
        au_tableau = len(repartition["par_chanson"])
        if au_tableau == chansons:
            self.repartitions.setText(f"Chansons : {chansons}")
        else:
            self.repartitions.setText(f"Chansons : {chansons} · {au_tableau} au tableau")
        self.repartitions.setToolTip(
            "Le premier nombre compte les chansons distinctes "
            "pour la période et le fournisseur choisis. "
            "Une copie n'est pas recomptée. "
            "Le chiffre du haut compte tout le journal, sans filtre. "
            "Le second nombre, s'il apparaît, compte les rangées du tableau : "
            "il ajoute les copies et les coûts sans chanson."
        )

    def _montrer_periodes(self, _index: int = 0) -> None:
        if not self._repartition:
            return
        grain = self._valeur(self.grain, "mois")
        groupes = self._repartition.get(f"par_{grain}") or {}
        self.table_periodes.setSortingEnabled(False)
        self.table_periodes.clear()
        for cle, bloc in groupes.items():
            item = _LigneTri([_periode_lisible(grain, cle), _montant_bloc(bloc), str(bloc["nombre"])])
            item.setData(0, Qt.ItemDataRole.UserRole, cle)
            item.setData(1, Qt.ItemDataRole.UserRole, float(bloc["cout"] or 0))
            item.setData(2, Qt.ItemDataRole.UserRole, int(bloc["nombre"]))
            item.setToolTip(0, cle)
            self.table_periodes.addTopLevelItem(item)
        self.table_periodes.setSortingEnabled(True)
        self.table_periodes.sortByColumn(0, Qt.SortOrder.DescendingOrder)

    def _reposer_filtres(self) -> None:
        choix = vue(self._lignes, copies=self._copies)["choix"]
        periodes = [("Tout", "tout")]
        periodes.extend((f"Jour {_date_courte(jour)}", f"jour:{jour}") for jour in choix["jours"])
        periodes.extend((f"Semaine du {_date_courte(lundi)}", f"semaine:{lundi}") for lundi in choix["semaines"])
        periodes.extend((f"Mois {_mois_lisible(mois)}", f"mois:{mois}") for mois in choix["mois"])
        fournisseurs = [("Tous les fournisseurs", "")]
        fournisseurs.extend((nom, nom) for nom in choix["fournisseurs"])
        types = [("Tous les types", "")]
        types.extend((nom, nom) for nom in choix["types"])
        chansons = [("Toutes les chansons", "")]
        infos = [""]
        for morceau in choix["chansons"]:
            titre = morceau["titre"] or morceau["chanson"]
            if morceau["copie"]:
                titre = f"{titre} (copie)"
            chansons.append((titre, morceau["chanson"]))
            infos.append(_avec_fichier(titre, morceau["chanson"]))
        self._garde = True
        try:
            _reposer(self.periode, periodes)
            _reposer(self.fournisseur, fournisseurs)
            _reposer(self.type_appel, types)
            _reposer(self.chanson, chansons, infos)
        finally:
            self._garde = False

    def _ajuster_libelles(self) -> None:
        for libelle in self._libelles:
            if not libelle.isVisible():
                continue
            largeur = libelle.width()
            if largeur < 80:
                continue
            hauteur = libelle.heightForWidth(largeur)
            if hauteur > 0 and libelle.minimumHeight() != hauteur:
                libelle.setMinimumHeight(hauteur)

    @staticmethod
    def _valeur(combo: ComboFixe, defaut: str) -> str:
        valeur = combo.currentData()
        if isinstance(valeur, str):
            return valeur
        return defaut


def _chiffre(texte: str) -> QLabel:
    libelle = QLabel(texte)
    libelle.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    libelle.setWordWrap(True)
    libelle.setStyleSheet(_STYLE_CHIFFRE)
    libelle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    return libelle


def _tableau_detail() -> QTreeWidget:
    arbre = _arbre(list(_ENTETES))
    entete = arbre.header()
    entete.setStretchLastSection(False)
    entete.setMinimumSectionSize(96)
    entete.setMaximumSectionSize(220)
    entete.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    item = arbre.headerItem()
    if item is not None:
        for index, info in enumerate(_INFOBULLES):
            item.setToolTip(index, info)
    return arbre


def _tableau_simple(entetes: tuple[str, ...]) -> QTreeWidget:
    arbre = _arbre(list(entetes))
    entete = arbre.header()
    entete.setStretchLastSection(False)
    entete.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for index in range(1, len(entetes)):
        entete.setSectionResizeMode(index, QHeaderView.ResizeMode.ResizeToContents)
    arbre.setMinimumHeight(72)
    return arbre


def _arbre(entetes: list[str]) -> QTreeWidget:
    arbre = QTreeWidget()
    arbre.setColumnCount(len(entetes))
    arbre.setHeaderLabels(entetes)
    arbre.setRootIsDecorated(False)
    arbre.setUniformRowHeights(True)
    arbre.setWordWrap(False)
    arbre.setTextElideMode(Qt.TextElideMode.ElideRight)
    arbre.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    arbre.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    arbre.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    arbre.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    arbre.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    arbre.setSortingEnabled(True)
    return arbre


def _remplir_detail(arbre: QTreeWidget, lignes: list[dict]) -> None:
    arbre.setSortingEnabled(False)
    arbre.clear()
    for ligne in lignes:
        chanson = ligne["chanson"] or "—"
        titre = ligne["titre"] or "—"
        item = _LigneTri(
            [
                _date_lisible(ligne["date"]),
                ligne["fournisseur"] or "—",
                ligne["modele"] or "—",
                ligne["type_appel"] or "—",
                chanson,
                titre,
                ligne["issue"] or "—",
                _montant_valeur(ligne["cout"]),
                str(ligne["jetons_entree"]),
                str(ligne["jetons_sortie"]),
                str(ligne["jetons_raisonnement"]),
                ligne["heure_pointe"] or "inconnu",
            ]
        )
        item.setData(0, Qt.ItemDataRole.UserRole, ligne["date"])
        item.setData(7, Qt.ItemDataRole.UserRole, ligne["cout"] if ligne["cout"] is not None else float("-inf"))
        item.setToolTip(0, ligne["date"])
        item.setToolTip(4, ligne["chanson"] or "Sans chanson")
        item.setToolTip(5, ligne["titre"] or "Sans titre")
        arbre.addTopLevelItem(item)
    arbre.setSortingEnabled(True)
    arbre.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    for index in range(arbre.columnCount()):
        arbre.resizeColumnToContents(index)


def _remplir_couples(arbre: QTreeWidget, groupes: list[dict]) -> None:
    arbre.setSortingEnabled(False)
    arbre.clear()
    for bloc in groupes:
        fournisseur = bloc["fournisseur"] or "non précisé"
        modele = bloc["modele"] or "modèle non précisé"
        item = _LigneTri([fournisseur, modele, _montant_bloc(bloc), str(bloc["nombre"])])
        item.setData(0, Qt.ItemDataRole.UserRole, fournisseur.casefold())
        item.setData(1, Qt.ItemDataRole.UserRole, modele.casefold())
        item.setData(2, Qt.ItemDataRole.UserRole, float(bloc["cout"] or 0))
        item.setData(3, Qt.ItemDataRole.UserRole, int(bloc["nombre"]))
        item.setToolTip(0, fournisseur)
        item.setToolTip(1, modele)
        arbre.addTopLevelItem(item)
    arbre.setSortingEnabled(True)
    arbre.sortByColumn(2, Qt.SortOrder.DescendingOrder)


def _remplir_chansons(arbre: QTreeWidget, groupes: list[dict]) -> None:
    arbre.setSortingEnabled(False)
    arbre.clear()
    for bloc in groupes:
        if not bloc["chanson"]:
            nom = "Sans chanson"
            fichier = ""
        else:
            nom = bloc["titre"] or bloc["chanson"]
            if bloc["copie"]:
                nom = f"{nom} (copie)"
            fichier = bloc["chanson"]
        texte = _avec_fichier(nom, fichier)
        item = _LigneTri([texte, _montant_bloc(bloc), str(bloc["nombre"])])
        item.setData(0, Qt.ItemDataRole.UserRole, texte.casefold())
        item.setData(0, Qt.ItemDataRole.UserRole + 1, bloc["chanson"])
        item.setData(1, Qt.ItemDataRole.UserRole, float(bloc["cout"] or 0))
        item.setData(2, Qt.ItemDataRole.UserRole, int(bloc["nombre"]))
        item.setToolTip(0, texte)
        arbre.addTopLevelItem(item)
    arbre.setSortingEnabled(True)
    arbre.sortByColumn(1, Qt.SortOrder.DescendingOrder)


def _marquer_chanson(arbre: QTreeWidget, fichier: str) -> None:
    if not fichier:
        arbre.clearSelection()
        return
    for index in range(arbre.topLevelItemCount()):
        item = arbre.topLevelItem(index)
        if item is not None and item.data(0, Qt.ItemDataRole.UserRole + 1) == fichier:
            arbre.setCurrentItem(item)
            return


def _reposer(combo: ComboFixe, choix: list[tuple[str, str]], infos: list[str] | None = None) -> None:
    courant = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    for index, (libelle, valeur) in enumerate(choix):
        combo.addItem(libelle, valeur)
        if infos is not None:
            combo.setItemData(index, infos[index], Qt.ItemDataRole.ToolTipRole)
    index = combo.findData(courant) if isinstance(courant, str) else -1
    combo.setCurrentIndex(index if index >= 0 else 0)
    combo.blockSignals(False)


def _avec_fichier(nom: str, fichier: str) -> str:
    """Ajoute le fichier quand le titre seul ne suffit pas à reconnaître la chanson."""
    if not fichier or nom == fichier or nom == f"{fichier} (copie)":
        return nom
    return f"{nom} — {fichier}"


def _mot(nombre: int, un: str, plusieurs: str) -> str:
    return un if nombre == 1 else plusieurs


def _montant_valeur(cout) -> str:
    if isinstance(cout, bool) or cout is None:
        return "—"
    try:
        valeur = float(cout)
    except (TypeError, ValueError):
        return "—"
    return f"{valeur:.4f}".replace(".", ",") + " $"


def _montant_bloc(bloc: dict | None) -> str:
    if not bloc or not bloc.get("chiffre"):
        return "—"
    return _montant_valeur(bloc.get("cout"))


def _montant_total(apercu: dict) -> str:
    if not apercu.get("chiffre"):
        return "—"
    return _montant_valeur(apercu.get("total"))


def _montant_groupe(bloc: dict | None) -> str:
    if not bloc:
        return "0,0000 $"
    return _montant_bloc(bloc)


def _petit(bloc: dict) -> str:
    return f"{_montant_bloc(bloc)} · {bloc['nombre']}"


def _date_lisible(brut: str) -> str:
    texte = (brut or "").strip()
    if len(texte) >= 16 and texte[4] == "-" and texte[7] == "-" and texte[10] == " ":
        return f"{texte[8:10]}/{texte[5:7]}/{texte[0:4]} {texte[11:16]}"
    if len(texte) >= 10 and texte[4] == "-" and texte[7] == "-":
        return f"{texte[8:10]}/{texte[5:7]}/{texte[0:4]}"
    return texte or "—"


def _date_courte(iso: str) -> str:
    if len(iso) >= 10 and iso[4] == "-" and iso[7] == "-":
        return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"
    return iso


def _mois_lisible(iso: str) -> str:
    if len(iso) >= 7 and iso[4] == "-":
        try:
            mois = int(iso[5:7])
        except ValueError:
            return iso
        if 1 <= mois <= 12:
            return f"{_MOIS[mois - 1]} {iso[0:4]}"
    return iso


def _periode_lisible(grain: str, cle: str) -> str:
    if grain == "mois":
        return _mois_lisible(cle)
    if grain == "semaine":
        return f"semaine du {_date_courte(cle)}"
    return _date_courte(cle)
