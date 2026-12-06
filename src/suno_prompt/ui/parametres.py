"""Clés, modèles, prix et thème visuel."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QFrame,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.catalogues import fournisseurs, obtenir_fournisseur
from ..core.images import formuler_images, images_frequentes
from ..providers.secrets import resoudre_cle
from ..storage.journal import effacer_journal, lire_journal
from ..storage.prompts import lister_prompts
from .controles import ComboFixe, SpinDoubleFixe, confirmer


class PageParametres(QWidget):
    theme_demande = Signal(str)
    cles_modifiees = Signal()
    tester_demande = Signal(str, str, str)
    mots_uses_modifies = Signal(str)

    def __init__(self, reglages, coffre, dossier):
        super().__init__()
        self.reglages = reglages
        self.coffre = coffre
        self.dossier = dossier
        self._cartes: dict[str, dict] = {}
        self.sombre = QRadioButton("Sombre")
        self.clair = QRadioButton("Clair")
        if reglages.theme_visuel() == "clair":
            self.clair.setChecked(True)
        else:
            self.sombre.setChecked(True)
        self.sombre.toggled.connect(lambda coche: coche and self.theme_demande.emit("sombre"))
        self.clair.toggled.connect(lambda coche: coche and self.theme_demande.emit("clair"))
        self.message = QLabel()
        self.message.setObjectName("banniere")
        self.message.setWordWrap(True)
        self.message.setVisible(False)

        contenu = QWidget()
        disposition = QVBoxLayout(contenu)
        disposition.setContentsMargins(8, 4, 8, 4)
        disposition.setSpacing(4)
        theme = QGroupBox("Apparence")
        theme_layout = QHBoxLayout(theme)
        theme_layout.addWidget(self.sombre)
        theme_layout.addWidget(self.clair)
        theme_layout.addStretch(1)
        disposition.addWidget(theme)
        disposition.addWidget(self.message)
        dossier_label = QLabel("Dossier des chansons : " + str(dossier / "saved_prompts"))
        dossier_label.setWordWrap(True)
        dossier_label.setObjectName("discret")
        dossier_label.setMinimumWidth(0)
        dossier_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        rappel = QLabel(
            "Une clé se range dans le coffre Windows, ou dans le fichier .env "
            "à côté de Lancer.bat ou d'AetherkorPromptStudio.exe. "
            "Le test envoie une demande très courte."
        )
        rappel.setWordWrap(True)
        rappel.setObjectName("discret")
        rappel.setMinimumWidth(0)
        rappel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        disposition.addWidget(dossier_label)
        disposition.addWidget(rappel)

        mots = QGroupBox("Mots usés")
        self.mots_uses = QPlainTextEdit()
        self.mots_uses.setPlaceholderText(
            "Un mot ou une expression par ligne, ou séparés par des virgules"
        )
        self.mots_uses.setFixedHeight(52)
        self.mots_uses.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.aide_images = QLabel()
        self.aide_images.setWordWrap(True)
        self.aide_images.setObjectName("discret")
        self.aide_images.setMinimumWidth(0)
        self.aide_images.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.aide_images.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.mots_uses.setPlainText(reglages.mots_uses())
        self.mots_uses.textChanged.connect(self._changer_mots_uses)
        note_mots = QLabel(
            "Exclus du style, des balises, des paroles et du titre. "
            "La liste reste vide tant que vous n'y écrivez rien."
        )
        note_mots.setWordWrap(True)
        note_mots.setObjectName("discret")
        note_mots.setMinimumWidth(0)
        note_mots.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        mots_layout = QVBoxLayout(mots)
        mots_layout.setSpacing(4)
        mots_layout.addWidget(note_mots)
        mots_layout.addWidget(self.mots_uses)
        mots_layout.addWidget(self.aide_images)
        disposition.addWidget(mots)

        self.choix_fournisseur = ComboFixe()
        self.choix_fournisseur.addItems(list(fournisseurs()))
        etiquette_cle = QLabel("Clé et modèle")
        etiquette_cle.setToolTip(
            "Ouvre la clé, le modèle et les prix. "
            "Le fournisseur du morceau se choisit une seule fois, dans la barre du bas."
        )
        self.choix_fournisseur.setToolTip(etiquette_cle.toolTip())
        ligne_choix = QHBoxLayout()
        ligne_choix.addWidget(etiquette_cle)
        ligne_choix.addWidget(self.choix_fournisseur, 1)
        disposition.addLayout(ligne_choix)

        self._pile = QStackedWidget()
        self._pile.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        for nom in fournisseurs():
            carte = self._carte(nom)
            self._pile.addWidget(carte)
            self._cartes[nom]["page"] = carte
        self.choix_fournisseur.currentTextChanged.connect(self._changer_fournisseur)
        disposition.addWidget(self._pile)
        disposition.addWidget(self._bloc_journal(), 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(contenu)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)
        self.rafraichir_cles()
        self.rafraichir_journal()
        self.rafraichir_images()

    def mots_saisis(self) -> str:
        return self.mots_uses.toPlainText()

    def _changer_mots_uses(self) -> None:
        texte = self.mots_uses.toPlainText()
        self.reglages.definir_mots_uses(texte)
        self.mots_uses_modifies.emit(texte)

    def rafraichir_images(self) -> None:
        entrees, _avertissements = lister_prompts(self.dossier / "saved_prompts")
        paroles = [
            str((data or {}).get("paroles") or "")
            for _nom, data in entrees[:20]
        ]
        self.aide_images.setText(formuler_images(images_frequentes(paroles)))

    def _bloc_journal(self) -> QGroupBox:
        groupe = QGroupBox("Journal")
        self.journal = QPlainTextEdit()
        self.journal.setReadOnly(True)
        self.journal.setMinimumHeight(64)
        self.journal.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        groupe.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self.journal.setPlaceholderText("Le journal est vide.")
        note = QLabel(
            "Le journal note les générations, les imports et les erreurs. "
            "Il ne contient pas vos clés."
        )
        note.setWordWrap(True)
        note.setObjectName("discret")
        actualiser = QPushButton("Actualiser le journal")
        effacer = QPushButton("Effacer le journal")
        actualiser.clicked.connect(self.rafraichir_journal)
        effacer.clicked.connect(self._effacer_journal)
        ligne = QHBoxLayout()
        ligne.addWidget(actualiser)
        ligne.addWidget(effacer)
        ligne.addStretch(1)
        disposition = QVBoxLayout(groupe)
        disposition.addWidget(note)
        disposition.addWidget(self.journal, 1)
        disposition.addLayout(ligne)
        return groupe

    def rafraichir_journal(self) -> None:
        self.journal.setPlainText(lire_journal(self.dossier))
        curseur = self.journal.textCursor()
        curseur.movePosition(QTextCursor.MoveOperation.End)
        self.journal.setTextCursor(curseur)

    def _effacer_journal(self) -> None:
        if not confirmer(
            self,
            "Journal",
            "Effacer le journal ? Les chansons enregistrées ne sont pas touchées.",
            "Effacer",
            "Annuler",
        ):
            return
        effacer_journal(self.dossier)
        self.rafraichir_journal()
        self.definir_message("Journal effacé.", "ok")

    def definir_message(self, texte: str, genre: str = "ok") -> None:
        self.message.setText(texte or "")
        self.message.setVisible(bool(texte))
        self.message.setProperty("genre", genre or "ok")
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def rafraichir_cles(self) -> None:
        for nom in self._cartes:
            self._maj_statut(nom)

    def _carte(self, nom: str) -> QGroupBox:
        config = obtenir_fournisseur(nom)
        groupe = QGroupBox(nom)
        cle = QLineEdit()
        cle.setEchoMode(QLineEdit.EchoMode.Password)
        cle.setPlaceholderText("Coller une nouvelle clé")
        afficher = QPushButton("Afficher")
        afficher.clicked.connect(lambda _c=False, n=nom: self._basculer(n))
        enregistrer = QPushButton("Enregistrer la clé")
        effacer = QPushButton("Effacer")
        tester = QPushButton("Tester la clé")
        enregistrer.clicked.connect(lambda _c=False, n=nom: self._enregistrer_cle(n))
        effacer.clicked.connect(lambda _c=False, n=nom: self._effacer_cle(n))
        tester.clicked.connect(lambda _c=False, n=nom: self._tester(n))
        statut = QLabel()
        statut.setWordWrap(True)
        modele = QLineEdit()
        prix_prompt = SpinDoubleFixe()
        prix_completion = SpinDoubleFixe()
        for spin in (prix_prompt, prix_completion):
            spin.setRange(0, 1000)
            spin.setDecimals(4)
            spin.setSingleStep(0.01)
        sauver = QPushButton("Enregistrer le modèle et les prix")
        origine = QPushButton("Revenir aux valeurs d'origine")
        sauver.clicked.connect(lambda _c=False, n=nom: self._sauver_modele(n))
        origine.clicked.connect(lambda _c=False, n=nom: self._origine(n))
        note = QLabel(config.get("note_prix") or "")
        note.setWordWrap(True)
        note.setObjectName("discret")
        note.setVisible(bool(config.get("note_prix")))
        note.setMinimumWidth(0)
        note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        prix_prompt.setToolTip("Prix d'un million de jetons de la demande, en dollars.")
        prix_completion.setToolTip("Prix d'un million de jetons de la sortie, en dollars.")

        self._cartes[nom] = {
            "cle": cle,
            "afficher": afficher,
            "statut": statut,
            "modele": modele,
            "prix_prompt": prix_prompt,
            "prix_completion": prix_completion,
            "env": config["env"],
        }
        self._remplir_modele(nom)

        variable = QLabel("Variable : " + config["env"])
        variable.setObjectName("discret")
        ligne_statut = QHBoxLayout()
        ligne_statut.addWidget(variable)
        ligne_statut.addStretch(1)
        ligne_statut.addWidget(statut)
        ligne_cle = QHBoxLayout()
        ligne_cle.addWidget(cle, 1)
        ligne_cle.addWidget(afficher)
        ligne_cle.addWidget(enregistrer)
        ligne_cle.addWidget(effacer)
        ligne_cle.addWidget(tester)
        ligne_modele = QHBoxLayout()
        ligne_modele.addWidget(QLabel("Modèle"))
        ligne_modele.addWidget(modele, 1)
        ligne_tarifs = QHBoxLayout()
        ligne_tarifs.addWidget(QLabel("Demande ($ / million)"))
        ligne_tarifs.addWidget(prix_prompt)
        ligne_tarifs.addSpacing(16)
        ligne_tarifs.addWidget(QLabel("Sortie ($ / million)"))
        ligne_tarifs.addWidget(prix_completion)
        ligne_tarifs.addStretch(1)
        ligne_prix = QHBoxLayout()
        ligne_prix.addWidget(sauver)
        ligne_prix.addWidget(origine)
        ligne_prix.addStretch(1)
        disposition = QVBoxLayout(groupe)
        disposition.addLayout(ligne_statut)
        disposition.addLayout(ligne_cle)
        disposition.addLayout(ligne_modele)
        disposition.addLayout(ligne_tarifs)
        disposition.addWidget(note)
        disposition.addLayout(ligne_prix)
        return groupe

    def montrer_fournisseur(self, nom: str) -> None:
        if nom in self._cartes:
            self.choix_fournisseur.setCurrentText(nom)

    def _changer_fournisseur(self, nom: str) -> None:
        page = self._cartes.get(nom, {}).get("page")
        if page is not None:
            self._pile.setCurrentWidget(page)

    def _remplir_modele(self, nom: str) -> None:
        config = obtenir_fournisseur(nom)
        surcharge = self.reglages.surcharge(nom)
        carte = self._cartes[nom]
        carte["modele"].setText(str(surcharge.get("modele") or config.get("modele") or ""))
        carte["prix_prompt"].setValue(self._prix(surcharge.get("prix_prompt"), config.get("prix_prompt")))
        carte["prix_completion"].setValue(
            self._prix(surcharge.get("prix_completion"), config.get("prix_completion"))
        )

    def _prix(self, valeur, defaut) -> float:
        for candidat in (valeur, defaut, 0):
            if candidat is None or candidat == "":
                continue
            try:
                return float(candidat)
            except (TypeError, ValueError):
                continue
        return 0.0

    def _maj_statut(self, nom: str) -> None:
        env = self._cartes[nom]["env"]
        dans_coffre = False
        try:
            valeur = self.coffre.lire(env)
            dans_coffre = isinstance(valeur, str) and bool(valeur.strip())
        except Exception:
            dans_coffre = False
        if dans_coffre:
            texte = "Enregistrée dans le coffre Windows."
        elif resoudre_cle(env, coffre=None):
            texte = "Lue dans l'environnement ou le fichier .env."
        else:
            texte = "Absente."
        self._cartes[nom]["statut"].setText(texte)

    def _basculer(self, nom: str) -> None:
        champ = self._cartes[nom]["cle"]
        bouton = self._cartes[nom]["afficher"]
        if champ.echoMode() == QLineEdit.EchoMode.Password:
            champ.setEchoMode(QLineEdit.EchoMode.Normal)
            bouton.setText("Masquer")
        else:
            champ.setEchoMode(QLineEdit.EchoMode.Password)
            bouton.setText("Afficher")

    def _enregistrer_cle(self, nom: str) -> None:
        texte = self._cartes[nom]["cle"].text().strip()
        if not texte:
            self.definir_message("Collez la clé avant de l'enregistrer.", "erreur")
            return
        try:
            self.coffre.ecrire(self._cartes[nom]["env"], texte)
        except Exception:
            self.definir_message(
                "Le coffre Windows est indisponible. La clé n'a pas été enregistrée. "
                "Vous pouvez la mettre dans un fichier .env à côté de Lancer.bat "
                "ou d'AetherkorPromptStudio.exe.",
                "erreur",
            )
            return
        self._cartes[nom]["cle"].clear()
        self._maj_statut(nom)
        self.definir_message(f"Clé {nom} enregistrée dans le coffre Windows.", "ok")
        self.cles_modifiees.emit()

    def _effacer_cle(self, nom: str) -> None:
        if not confirmer(
            self,
            "Clé API",
            f"Effacer la clé {nom} du coffre Windows ?",
            "Effacer",
            "Annuler",
        ):
            return
        try:
            self.coffre.effacer(self._cartes[nom]["env"])
        except Exception:
            self.definir_message("Le coffre Windows est indisponible. La clé n'a pas été effacée.", "erreur")
            return
        self._maj_statut(nom)
        self.definir_message(f"Clé {nom} effacée du coffre Windows.", "ok")
        self.cles_modifiees.emit()

    def _tester(self, nom: str) -> None:
        carte = self._cartes[nom]
        self.tester_demande.emit(nom, carte["cle"].text().strip(), carte["modele"].text().strip())

    def _sauver_modele(self, nom: str) -> None:
        carte = self._cartes[nom]
        self.reglages.definir_surcharge(
            nom,
            carte["modele"].text(),
            carte["prix_prompt"].value(),
            carte["prix_completion"].value(),
        )
        self.reglages.enregistrer()
        self.definir_message(f"Modèle et prix de {nom} enregistrés.", "ok")
        self.cles_modifiees.emit()

    def _origine(self, nom: str) -> None:
        self.reglages.effacer_surcharge(nom)
        self.reglages.enregistrer()
        self._remplir_modele(nom)
        self.definir_message(f"Modèle et prix de {nom} revenus aux valeurs d'origine.", "ok")
        self.cles_modifiees.emit()
