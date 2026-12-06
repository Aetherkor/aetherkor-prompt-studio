"""Bibliothèque : chercher, charger, modifier, exporter et importer les chansons."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..storage.bibliotheque import (
    agreger_couts,
    dupliquer_prompt,
    filtrer_prompts,
    formater_export,
    mettre_a_jour_prompt,
    mots_cles,
    nom_export,
    trier_prompts,
)
from ..storage.erreurs import ErreurStockage
from ..storage.import_legacy import importer_dossier
from ..storage.journal import journaliser
from ..storage.prompts import lister_prompts, supprimer_prompt
from .apercu import formater_cout
from .controles import ComboFixe, confirmer, proteger_defilement


class PageBibliotheque(QWidget):
    charger_demande = Signal(str)
    modifie = Signal(str)
    supprime = Signal(str)
    importe = Signal()

    def __init__(self, dossier_prompts, dossier_structures, dossier_journal):
        super().__init__()
        self.dossier_prompts = Path(dossier_prompts)
        self.dossier_structures = Path(dossier_structures)
        self.dossier_journal = Path(dossier_journal)
        self._entrees: list[tuple[str, dict]] = []
        self._garde = False
        self._nom_edition = ""
        self._bloquer_selection = False
        self._en_cours_affichage = False

        self.totaux = QLabel("Aucune chanson enregistrée.")
        self.totaux.setWordWrap(True)
        self.compte = QLabel("")
        self.compte.setObjectName("discret")
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Chercher dans le titre, le thème, les paroles, le style…")
        self.recherche.textChanged.connect(lambda _t: self._afficher())
        self.langue = ComboFixe()
        self.fournisseur = ComboFixe()
        self.periode = ComboFixe()
        self.periode.addItem("Toutes les dates", "")
        self.periode.addItem("Ce mois-ci", "mois")
        self.periode.addItem("Cette année", "annee")
        self.tri = ComboFixe()
        self.tri.addItem("Plus récentes", "recent")
        self.tri.addItem("Plus anciennes", "ancien")
        self.tri.addItem("Titre", "titre")
        self.tri.addItem("Coût", "cout")
        for combo in (self.langue, self.fournisseur, self.periode, self.tri):
            combo.setMinimumWidth(0)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.currentIndexChanged.connect(lambda _i: self._afficher())
        self.favoris = QCheckBox("Favoris seulement")
        self.favoris.toggled.connect(lambda _c: self._afficher())

        self.liste = QListWidget()
        self.liste.setMinimumHeight(200)
        proteger_defilement(self.liste)
        self.liste.currentRowChanged.connect(self._selection)
        self.liste.itemDoubleClicked.connect(self._double_clic)

        self.apercu = QPlainTextEdit()
        self.apercu.setReadOnly(True)
        self.apercu.setMinimumHeight(160)
        self.apercu.setPlaceholderText("Choisissez une chanson pour voir son contenu.")
        self.mots = QLineEdit()
        self.mots.setPlaceholderText("Mots-clés, séparés par des virgules")
        self.bouton_mots = QPushButton("Enregistrer les mots-clés")
        self.bouton_mots.clicked.connect(self._enregistrer_mots)
        self.bouton_favori = QPushButton("Mettre en favori")
        self.bouton_favori.clicked.connect(self._basculer_favori)

        self.bouton_charger = QPushButton("Charger")
        self.bouton_charger.setObjectName("principal")
        self.bouton_modifier = QPushButton("Modifier")
        self.bouton_renommer = QPushButton("Renommer")
        self.bouton_dupliquer = QPushButton("Dupliquer")
        self.bouton_txt = QPushButton("Exporter en texte")
        self.bouton_md = QPushButton("Exporter en Markdown")
        self.bouton_supprimer = QPushButton("Supprimer")
        self.bouton_importer = QPushButton("Importer un ancien dossier")
        self.bouton_charger.clicked.connect(self._charger)
        self.bouton_modifier.clicked.connect(self._ouvrir_modification)
        self.bouton_renommer.clicked.connect(self._ouvrir_renommage)
        self.bouton_dupliquer.clicked.connect(self._dupliquer)
        self.bouton_txt.clicked.connect(lambda: self._exporter(False))
        self.bouton_md.clicked.connect(lambda: self._exporter(True))
        self.bouton_supprimer.clicked.connect(self._supprimer)
        self.bouton_importer.clicked.connect(self._choisir_import)

        self.edit_titre_chanson = QLineEdit()
        self.edit_paroles = QPlainTextEdit()
        self.edit_paroles.setMinimumHeight(90)
        self.edit_style = QPlainTextEdit()
        self.edit_style.setMinimumHeight(70)
        self.edit_traduction = QPlainTextEdit()
        self.edit_traduction.setMinimumHeight(70)
        self.bouton_sauver_edit = QPushButton("Enregistrer les modifications")
        self.bouton_annuler_edit = QPushButton("Annuler")
        self.bouton_sauver_edit.clicked.connect(self._enregistrer_modification)
        self.bouton_annuler_edit.clicked.connect(self._annuler_modification)
        edition = QGroupBox("Modifier la chanson")
        edition_form = QFormLayout(edition)
        edition_form.addRow("Titre de la chanson", self.edit_titre_chanson)
        edition_form.addRow("Paroles", self.edit_paroles)
        edition_form.addRow("Prompt de style", self.edit_style)
        edition_form.addRow("Traduction française", self.edit_traduction)
        ligne_edit = QHBoxLayout()
        ligne_edit.addWidget(self.bouton_sauver_edit)
        ligne_edit.addWidget(self.bouton_annuler_edit)
        ligne_edit.addStretch(1)
        edition_form.addRow("", ligne_edit)
        self.edition = edition
        self.edition.setVisible(False)

        self.edit_titre = QLineEdit()
        self.edit_titre.setPlaceholderText("Nouveau titre de la sauvegarde")
        self.bouton_sauver_titre = QPushButton("Enregistrer le titre")
        self.bouton_annuler_titre = QPushButton("Annuler")
        self.bouton_sauver_titre.clicked.connect(self._enregistrer_titre)
        self.bouton_annuler_titre.clicked.connect(lambda: self.renommage.setVisible(False))
        renommage = QGroupBox("Renommer la sauvegarde")
        ligne_nom = QHBoxLayout(renommage)
        ligne_nom.addWidget(self.edit_titre, 1)
        ligne_nom.addWidget(self.bouton_sauver_titre)
        ligne_nom.addWidget(self.bouton_annuler_titre)
        self.renommage = renommage
        self.renommage.setVisible(False)

        self.message = QLabel()
        self.message.setObjectName("banniere")
        self.message.setWordWrap(True)
        self.message.setVisible(False)

        filtres = QHBoxLayout()
        filtres.addWidget(QLabel("Langue"))
        filtres.addWidget(self.langue, 1)
        filtres.addWidget(QLabel("Fournisseur"))
        filtres.addWidget(self.fournisseur, 1)
        filtres_suite = QHBoxLayout()
        filtres_suite.addWidget(self.periode, 1)
        filtres_suite.addWidget(self.tri, 1)
        filtres_suite.addWidget(self.favoris)

        gauche = QWidget()
        gauche_layout = QVBoxLayout(gauche)
        gauche_layout.setContentsMargins(0, 0, 0, 0)
        gauche_layout.addWidget(self.totaux)
        gauche_layout.addWidget(self.compte)
        gauche_layout.addWidget(self.recherche)
        gauche_layout.addLayout(filtres)
        gauche_layout.addLayout(filtres_suite)
        gauche_layout.addWidget(self.liste, 1)
        aide_liste = QLabel("Double-clic sur une chanson pour la charger.")
        aide_liste.setObjectName("discret")
        aide_liste.setWordWrap(True)
        gauche_layout.addWidget(aide_liste)

        ligne_mots = QHBoxLayout()
        ligne_mots.addWidget(self.mots, 1)
        ligne_mots.addWidget(self.bouton_mots)
        ligne_mots.addWidget(self.bouton_favori)
        ligne_actions = QHBoxLayout()
        for bouton in (
            self.bouton_charger,
            self.bouton_modifier,
            self.bouton_renommer,
            self.bouton_dupliquer,
        ):
            ligne_actions.addWidget(bouton)
        ligne_actions.addStretch(1)
        ligne_export = QHBoxLayout()
        ligne_export.addWidget(self.bouton_txt)
        ligne_export.addWidget(self.bouton_md)
        ligne_export.addStretch(1)
        ligne_fichiers = QHBoxLayout()
        ligne_fichiers.addWidget(self.bouton_supprimer)
        ligne_fichiers.addWidget(self.bouton_importer)
        ligne_fichiers.addStretch(1)

        droite = QWidget()
        droite_layout = QVBoxLayout(droite)
        droite_layout.setContentsMargins(0, 0, 0, 0)
        droite_layout.addWidget(self.message)
        droite_layout.addWidget(self.apercu, 1)
        droite_layout.addLayout(ligne_mots)
        droite_layout.addLayout(ligne_actions)
        droite_layout.addLayout(ligne_export)
        droite_layout.addLayout(ligne_fichiers)
        droite_layout.addWidget(self.edition)
        droite_layout.addWidget(self.renommage)

        separateur = QSplitter()
        separateur.addWidget(gauche)
        separateur.addWidget(droite)
        separateur.setStretchFactor(0, 1)
        separateur.setStretchFactor(1, 1)
        disposition = QVBoxLayout(self)
        disposition.addWidget(separateur)
        self.rafraichir()

    def definir_message(self, texte: str, genre: str = "ok") -> None:
        self.message.setText(texte or "")
        self.message.setVisible(bool(texte))
        self.message.setProperty("genre", genre or "ok")
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def rafraichir(self) -> None:
        self._entrees, avertissements = lister_prompts(self.dossier_prompts)
        if avertissements:
            self.definir_message("\n".join(avertissements), "attention")
        self._remplir_filtres()
        self._maj_totaux()
        self._afficher()

    def importer_depuis(self, source) -> None:
        rapport = importer_dossier(source, self.dossier_prompts, self.dossier_structures)

        def compte(nombre: int, singulier: str, pluriel: str) -> str:
            return f"{nombre} {singulier if nombre == 1 else pluriel}"

        texte = (
            "Import terminé. "
            + compte(rapport.prompts_copies, "chanson copiée", "chansons copiées")
            + ", "
            + compte(rapport.prompts_deja_presents, "déjà présente", "déjà présentes")
            + ", "
            + compte(rapport.prompts_ignores, "ignorée", "ignorées")
            + ", "
            + compte(rapport.structures_ajoutees, "structure ajoutée", "structures ajoutées")
            + "."
        )
        if rapport.avertissements:
            texte += "\n" + "\n".join(rapport.avertissements)
        genre = "attention" if rapport.avertissements or rapport.prompts_ignores else "ok"
        self.definir_message(texte, genre)
        journaliser(self.dossier_journal, "Import. " + texte.replace("\n", " "))
        self.rafraichir()
        self.importe.emit()

    def exporter_vers(self, nom: str, chemin, markdown: bool = False) -> None:
        data = self._donnees(nom)
        if data is None:
            raise ErreurStockage("Cette chanson est introuvable.")
        destination = Path(chemin)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(formater_export(data, markdown), encoding="utf-8")

    def _remplir_filtres(self) -> None:
        langues = sorted({
            str(data.get("langue") or "").strip()
            for _nom, data in self._entrees
            if str(data.get("langue") or "").strip()
        })
        fournisseurs = sorted({
            str(data.get("fournisseur") or "").strip()
            for _nom, data in self._entrees
            if str(data.get("fournisseur") or "").strip()
        })
        self._garde = True
        try:
            self._reposer(self.langue, ["Toutes les langues", *langues], 0)
            self._reposer(self.fournisseur, ["Tous les fournisseurs", *fournisseurs], 0)
        finally:
            self._garde = False

    def _reposer(self, combo: ComboFixe, libelles: list[str], index_tous: int) -> None:
        courant = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(libelles[0], "")
        for libelle in libelles[1:]:
            combo.addItem(libelle, libelle)
        if courant:
            trouve = combo.findText(courant)
            combo.setCurrentIndex(trouve if trouve >= 0 else index_tous)
        combo.blockSignals(False)

    def _maj_totaux(self) -> None:
        agregat = agreger_couts(self._entrees)
        if agregat["nombre"] == 0:
            self.totaux.setText("Aucune chanson enregistrée.")
            return
        cle = datetime.now().strftime("%Y-%m")
        mois = agregat["mois"].get(cle) or {"total": 0.0, "nombre": 0, "fournisseurs": {}}
        detail = ""
        if mois["fournisseurs"]:
            parts = [
                f"{nom} {formater_cout(valeur)}"
                for nom, valeur in sorted(mois["fournisseurs"].items())
            ]
            detail = " (" + ", ".join(parts) + ")"

        def mot(nombre: int) -> str:
            return "chanson" if nombre == 1 else "chansons"

        self.totaux.setText(
            f"Ce mois-ci : {formater_cout(mois['total'])} · {mois['nombre']} {mot(mois['nombre'])}{detail}"
            f"    ·    Total : {formater_cout(agregat['total'])} · {agregat['nombre']} {mot(agregat['nombre'])}"
        )

    def _afficher(self) -> None:
        if self._garde:
            return
        self._en_cours_affichage = True
        try:
            self._remplir_liste()
        finally:
            self._en_cours_affichage = False

    def _remplir_liste(self) -> None:
        nom_garde = self._nom_courant()
        visible = trier_prompts(
            filtrer_prompts(
                self._entrees,
                self.recherche.text(),
                self.langue.currentData() or "",
                self.fournisseur.currentData() or "",
                self.favoris.isChecked(),
                self.periode.currentData() or "",
            ),
            self.tri.currentData() or "recent",
        )
        self.liste.clear()
        for nom, data in visible:
            item = QListWidgetItem(self._libelle(data))
            item.setData(Qt.ItemDataRole.UserRole, nom)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            item.setToolTip(self._infobulle(data))
            self.liste.addItem(item)
        total = len(self._entrees)
        if total == 0:
            self.compte.setText("Générez un prompt, ou importez un ancien dossier.")
        else:
            mot = "affichée" if len(visible) == 1 else "affichées"
            self.compte.setText(f"{len(visible)} {mot} sur {total}")
        if nom_garde:
            for i in range(self.liste.count()):
                if self.liste.item(i).data(Qt.ItemDataRole.UserRole) == nom_garde:
                    self.liste.setCurrentRow(i)
                    return
        if self.liste.count():
            self.liste.setCurrentRow(0)
        else:
            self._vider_details()

    def _libelle(self, data: dict) -> str:
        titre = str(data.get("titre") or "Sans titre").replace("\n", " ")
        date = str(data.get("date") or "")
        style = str(data.get("style_musical") or "").replace("\n", " ")
        if len(style) > 42:
            style = style[:42] + "…"
        etoile = "★ " if data.get("favori") else ""
        return f"{etoile}{titre}   ·   {date}   ·   {style}   ·   {formater_cout(data.get('cout_usd'))}"

    def _infobulle(self, data: dict) -> str:
        titre = str(data.get("titre") or "Sans titre").replace("\n", " ").strip() or "Sans titre"
        date = str(data.get("date") or "").strip() or "date inconnue"
        style = str(data.get("style_musical") or "")
        return f"{titre}\n{date}\nStyle : {style}\nCoût : {formater_cout(data.get('cout_usd'))}"

    def _nom_courant(self) -> str:
        item = self.liste.currentItem()
        if item is None:
            return ""
        return str(item.data(Qt.ItemDataRole.UserRole) or "")

    def _donnees(self, nom: str | None = None) -> dict | None:
        cherche = nom if nom is not None else self._nom_courant()
        for fichier, data in self._entrees:
            if fichier == cherche:
                return data
        return None

    def _exiger(self) -> tuple[str, dict] | None:
        nom = self._nom_courant()
        data = self._donnees(nom)
        if not nom or data is None:
            self.definir_message("Choisissez une chanson dans la liste.", "attention")
            return None
        return nom, data

    def _edition_modifiee(self) -> bool:
        if not self.edition.isVisible() or not self._nom_edition:
            return False
        data = self._donnees(self._nom_edition)
        if data is None:
            return True
        return (
            self.edit_titre_chanson.text() != str(data.get("titre_chanson") or "")
            or self.edit_paroles.toPlainText() != str(data.get("paroles") or "")
            or self.edit_style.toPlainText() != str(data.get("prompt_style") or "")
            or self.edit_traduction.toPlainText() != str(data.get("traduction") or "")
        )

    def _restaurer_edition(self) -> None:
        self._bloquer_selection = True
        try:
            for i in range(self.liste.count()):
                nom = str(self.liste.item(i).data(Qt.ItemDataRole.UserRole) or "")
                if nom == self._nom_edition:
                    self.liste.setCurrentRow(i)
                    break
        finally:
            self._bloquer_selection = False

    def _selection(self, ligne: int) -> None:
        if self._bloquer_selection:
            return
        if self._en_cours_affichage and self.edition.isVisible():
            return
        if self.edition.isVisible() and not self._en_cours_affichage:
            nouveau = ""
            if ligne is not None and ligne >= 0:
                item = self.liste.item(ligne)
                if item is not None:
                    nouveau = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if nouveau == self._nom_edition:
                return
            if self._edition_modifiee() and not confirmer(
                self,
                "Modifications",
                "Abandonner les modifications de cette chanson ?",
                "Abandonner",
                "Continuer l'édition",
            ):
                self._restaurer_edition()
                return
        data = self._donnees()
        self.edition.setVisible(False)
        self._nom_edition = ""
        self.renommage.setVisible(False)
        if data is None:
            self._vider_details()
            return
        self.apercu.setPlainText(self._texte_apercu(data))
        self.mots.setText(", ".join(mots_cles(data.get("tags"))))
        if data.get("favori"):
            self.bouton_favori.setText("Retirer des favoris")
        else:
            self.bouton_favori.setText("Mettre en favori")

    def _vider_details(self) -> None:
        self.apercu.clear()
        self.mots.clear()
        self.bouton_favori.setText("Mettre en favori")
        self.edition.setVisible(False)
        self._nom_edition = ""
        self.renommage.setVisible(False)

    def _texte_apercu(self, data: dict) -> str:
        fournisseur = str(data.get("fournisseur") or "").strip() or "non précisé"
        lignes = [
            str(data.get("titre") or "Sans titre"),
            str(data.get("date") or ""),
            "Thème : " + str(data.get("theme") or ""),
            "Styles choisis : " + str(data.get("style_musical") or ""),
            "Langue : " + str(data.get("langue") or ""),
            "Fournisseur : " + fournisseur,
            "Coût : " + formater_cout(data.get("cout_usd")),
            "",
            "Titre de la chanson : " + str(data.get("titre_chanson") or ""),
            "",
            "Paroles :",
            str(data.get("paroles") or ""),
            "",
            "Prompt de style :",
            str(data.get("prompt_style") or ""),
        ]
        traduction = str(data.get("traduction") or "").strip()
        if traduction:
            lignes.extend(["", "Traduction :", traduction])
        tags = mots_cles(data.get("tags"))
        if tags:
            lignes.extend(["", "Mots-clés : " + ", ".join(tags)])
        return "\n".join(lignes)

    def _charger(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        self.charger_demande.emit(choisi[0])

    def _double_clic(self, _item) -> None:
        if self._edition_modifiee():
            return
        self._charger()

    def _ouvrir_modification(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        _nom, data = choisi
        self.renommage.setVisible(False)
        self._nom_edition = _nom
        self.edit_titre_chanson.setText(str(data.get("titre_chanson") or ""))
        self.edit_paroles.setPlainText(str(data.get("paroles") or ""))
        self.edit_style.setPlainText(str(data.get("prompt_style") or ""))
        self.edit_traduction.setPlainText(str(data.get("traduction") or ""))
        self.edition.setVisible(True)

    def _annuler_modification(self) -> None:
        self.edition.setVisible(False)
        self._nom_edition = ""

    def _enregistrer_modification(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        nom, _data = choisi
        try:
            mettre_a_jour_prompt(
                self.dossier_prompts,
                nom,
                {
                    "titre_chanson": self.edit_titre_chanson.text().strip(),
                    "paroles": self.edit_paroles.toPlainText(),
                    "prompt_style": self.edit_style.toPlainText(),
                    "traduction": self.edit_traduction.toPlainText(),
                },
            )
        except ErreurStockage as erreur:
            self.definir_message(str(erreur), "erreur")
            return
        self.edition.setVisible(False)
        self._nom_edition = ""
        self.definir_message("Modifications enregistrées.", "ok")
        self.rafraichir()
        self.modifie.emit(nom)

    def _ouvrir_renommage(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        self.edition.setVisible(False)
        self.edit_titre.setText(str(choisi[1].get("titre") or ""))
        self.renommage.setVisible(True)
        self.edit_titre.setFocus()

    def _enregistrer_titre(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        titre = self.edit_titre.text().strip()
        if not titre:
            self.definir_message("Donnez un titre à la sauvegarde.", "erreur")
            return
        nom = choisi[0]
        try:
            mettre_a_jour_prompt(self.dossier_prompts, nom, {"titre": titre})
        except ErreurStockage as erreur:
            self.definir_message(str(erreur), "erreur")
            return
        self.renommage.setVisible(False)
        self.definir_message(f"Sauvegarde renommée : {titre}", "ok")
        self.rafraichir()
        self.modifie.emit(nom)

    def _enregistrer_mots(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        nom = choisi[0]
        try:
            mettre_a_jour_prompt(self.dossier_prompts, nom, {"tags": self.mots.text()})
        except ErreurStockage as erreur:
            self.definir_message(str(erreur), "erreur")
            return
        self.definir_message("Mots-clés enregistrés.", "ok")
        self.rafraichir()
        self.modifie.emit(nom)

    def _basculer_favori(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        nom, data = choisi
        try:
            mettre_a_jour_prompt(self.dossier_prompts, nom, {"favori": not bool(data.get("favori"))})
        except ErreurStockage as erreur:
            self.definir_message(str(erreur), "erreur")
            return
        self.rafraichir()
        self.modifie.emit(nom)

    def _dupliquer(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        try:
            nouveau = dupliquer_prompt(self.dossier_prompts, choisi[0])
        except ErreurStockage as erreur:
            self.definir_message(str(erreur), "erreur")
            return
        self.definir_message("Copie ajoutée à la bibliothèque.", "ok")
        self.rafraichir()
        for i in range(self.liste.count()):
            if self.liste.item(i).data(Qt.ItemDataRole.UserRole) == nouveau:
                self.liste.setCurrentRow(i)
                break

    def _supprimer(self) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        nom, data = choisi
        titre = str(data.get("titre") or nom)
        if not confirmer(
            self,
            "Supprimer",
            f"Supprimer « {titre} » ? Le fichier sera effacé du dossier.",
            "Supprimer",
            "Annuler",
        ):
            return
        if not supprimer_prompt(self.dossier_prompts, nom):
            self.definir_message("Le fichier était déjà absent.", "attention")
        else:
            journaliser(self.dossier_journal, f"Suppression : {titre}")
            self.definir_message(f"« {titre} » a été supprimée.", "ok")
        self.supprime.emit(nom)
        self.rafraichir()

    def _exporter(self, markdown: bool) -> None:
        choisi = self._exiger()
        if choisi is None:
            return
        nom, data = choisi
        extension = ".md" if markdown else ".txt"
        filtre = "Markdown (*.md)" if markdown else "Texte (*.txt)"
        chemin, _filtre = QFileDialog.getSaveFileName(
            self,
            "Exporter la chanson",
            str(Path.home() / nom_export(data, extension)),
            filtre,
        )
        if not chemin:
            return
        if not chemin.lower().endswith(extension):
            chemin += extension
        try:
            self.exporter_vers(nom, chemin, markdown)
        except (ErreurStockage, OSError) as erreur:
            self.definir_message(str(erreur), "erreur")
            return
        self.definir_message(f"Exporté : {chemin}", "ok")

    def _choisir_import(self) -> None:
        dossier = QFileDialog.getExistingDirectory(
            self,
            "Choisir le dossier des anciennes sauvegardes",
        )
        if not dossier:
            return
        self.importer_depuis(dossier)
