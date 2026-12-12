"""Onglet Assistant : discussion, coût et carte des différences. Aucun appel réseau."""

from __future__ import annotations

import json

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QVBoxLayout,
    QWidget,
)

from ..core.assistant import (
    CHOIX_AUTRE,
    CHOIX_DECIDE,
    choix_complets,
    formater_reponses,
    lire_reponse_assistant,
    message_autres_questions,
    message_ecrire_maintenant,
)
from ..core.catalogues import fournisseurs, obtenir_fournisseur
from ..core.cout import ajouter_couts, date_tarifs
from .apercu import formater_cout
from .controles import ComboFixe


class EtiquetteFil(QLabel):
    """Texte du fil : revient à la ligne dans la largeur du panneau."""

    def __init__(self, texte: str = ""):
        super().__init__(texte)
        self.setWordWrap(True)
        self.setMinimumWidth(80)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    def hasHeightForWidth(self) -> bool:
        return True

    def sizeHint(self):
        largeur = self.width() if self.width() > 80 else 200
        return QSize(largeur, self.heightForWidth(largeur))

    def minimumSizeHint(self):
        return QSize(80, self.heightForWidth(80))


class EtiquetteLigne(EtiquetteFil):
    """Texte d'une ligne de proposition. Un clic coche ou décoche la case."""

    def __init__(self, texte: str, case: QCheckBox):
        super().__init__(texte)
        self._case = case

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._case.toggle()
        super().mouseReleaseEvent(event)


class CaseCourte(QCheckBox):
    """Garde le libellé pour les tests, et ne dessine que la coche."""

    def __init__(self, texte: str):
        super().__init__(texte)

    def _largeur(self) -> int:
        return self.style().pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth) + 8

    def sizeHint(self):
        return QSize(self._largeur(), self.fontMetrics().height() + 8)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        peintre = QPainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        self.style().drawControl(QStyle.ControlElement.CE_CheckBox, option, peintre, self)
        peintre.end()


class RadioCourt(QRadioButton):
    """Garde le libellé pour les tests, et ne dessine que le bouton radio."""

    def _largeur(self) -> int:
        return self.style().pixelMetric(QStyle.PixelMetric.PM_ExclusiveIndicatorWidth) + 8

    def sizeHint(self):
        return QSize(self._largeur(), self.fontMetrics().height() + 8)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        peintre = QPainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        self.style().drawControl(QStyle.ControlElement.CE_RadioButton, option, peintre, self)
        peintre.end()


class EtiquetteChoix(EtiquetteFil):
    """Texte d'un choix. Un clic sélectionne le bouton à côté."""

    def __init__(self, texte: str, bouton):
        super().__init__(texte)
        self._bouton = bouton
        self.setMinimumWidth(40)

    def sizeHint(self):
        largeur = self.width() if self.width() > 40 else 72
        return QSize(largeur, self.heightForWidth(largeur))

    def minimumSizeHint(self):
        return QSize(40, self.heightForWidth(40))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._bouton.isEnabled():
            if isinstance(self._bouton, QRadioButton):
                self._bouton.setChecked(True)
            else:
                self._bouton.toggle()
        super().mouseReleaseEvent(event)


class BlocQuestion(QWidget):
    """Une question numérotée, ses choix, puis le champ libre s'il sert."""

    def __init__(self, question, numero: int):
        super().__init__()
        self.question = question
        self.setObjectName("bloc_question")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._decide = None
        self._autre = None
        self._champ = None
        self._options: list[tuple] = []
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 4, 0, 4)
        disposition.setSpacing(4)
        titre = EtiquetteFil(f"{numero}. {question.texte}")
        titre.setObjectName("texte_question")
        disposition.addWidget(titre)
        if question.choix:
            self._poser_choix(disposition)
        else:
            self._poser_libre(disposition)
        if self._champ is not None:
            self._champ.textChanged.connect(self._texte_saisi)

    def _poser_choix(self, disposition: QVBoxLayout) -> None:
        grille = QGridLayout()
        grille.setContentsMargins(0, 0, 0, 0)
        grille.setHorizontalSpacing(8)
        grille.setVerticalSpacing(2)
        groupe = None
        if not self.question.plusieurs:
            groupe = QButtonGroup(self)
            groupe.setExclusive(True)
        for index, libelle in enumerate(choix_complets(self.question)):
            bouton = self._bouton(libelle)
            self._options.append((bouton, libelle))
            if groupe is not None:
                groupe.addButton(bouton)
            if libelle.casefold() == CHOIX_AUTRE.casefold():
                self._autre = bouton
                bouton.toggled.connect(self._maj_champ)
            if libelle.casefold() == CHOIX_DECIDE.casefold():
                self._decide = bouton
            if self.question.plusieurs:
                bouton.toggled.connect(self._basculer)
            grille.addWidget(self._cellule(bouton, libelle), index // 2, index % 2)
        grille.setColumnStretch(0, 1)
        grille.setColumnStretch(1, 1)
        disposition.addLayout(grille)
        self._champ = self._champ_libre()
        self._champ.setVisible(False)
        disposition.addWidget(self._champ)

    def _poser_libre(self, disposition: QVBoxLayout) -> None:
        self._champ = self._champ_libre()
        disposition.addWidget(self._champ)
        bouton = self._bouton(CHOIX_DECIDE)
        self._decide = bouton
        self._options.append((bouton, CHOIX_DECIDE))
        disposition.addWidget(self._cellule(bouton, CHOIX_DECIDE))

    def _bouton(self, libelle: str):
        if self.question.plusieurs:
            return CaseCourte(libelle)
        return RadioCourt(libelle)

    def _champ_libre(self) -> QLineEdit:
        champ = QLineEdit()
        champ.setObjectName("champ_libre")
        champ.setPlaceholderText("Écris ta réponse")
        champ.setMinimumWidth(0)
        champ.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        return champ

    def _cellule(self, bouton, libelle: str) -> QWidget:
        ligne = QWidget()
        ligne.setObjectName("ligne_choix")
        ligne.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ligne.setProperty("coche", False)
        ligne.setMinimumWidth(0)
        ligne.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        disposition = QHBoxLayout(ligne)
        disposition.setContentsMargins(4, 2, 4, 2)
        texte = EtiquetteChoix(libelle, bouton)
        texte.setObjectName("choix_question")
        disposition.addWidget(bouton, 0)
        disposition.addWidget(texte, 1)
        bouton.toggled.connect(lambda coche, cible=ligne: self._peindre_choix(cible, coche))
        return ligne

    def _peindre_choix(self, ligne: QWidget, coche: bool) -> None:
        ligne.setProperty("coche", bool(coche))
        ligne.style().unpolish(ligne)
        ligne.style().polish(ligne)
        ligne.update()

    def _maj_champ(self, coche: bool) -> None:
        if self._champ is not None:
            self._champ.setVisible(bool(coche))

    def _texte_saisi(self, texte: str) -> None:
        if str(texte).strip() and self._decide is not None and self._decide.isChecked():
            self._decide.setChecked(False)

    def _basculer(self, coche: bool) -> None:
        if not self.question.plusieurs:
            return
        source = self.sender()
        if source is self._decide and coche:
            for bouton, _libelle in self._options:
                if bouton is self._decide:
                    continue
                bouton.blockSignals(True)
                bouton.setChecked(False)
                bouton.blockSignals(False)
            if self._champ is not None:
                self._champ.setVisible(False)
            return
        if (
            coche
            and source is not self._decide
            and self._decide is not None
            and self._decide.isChecked()
        ):
            self._decide.blockSignals(True)
            self._decide.setChecked(False)
            self._decide.blockSignals(False)

    def reponse(self):
        """Un choix, une liste, le texte libre tel quel, ou rien."""
        if self.question.plusieurs:
            if self._decide is not None and self._decide.isChecked():
                return CHOIX_DECIDE
            choisis = []
            for bouton, libelle in self._options:
                if not bouton.isChecked():
                    continue
                if libelle.casefold() == CHOIX_DECIDE.casefold():
                    continue
                if libelle.casefold() == CHOIX_AUTRE.casefold():
                    texte = self._champ.text() if self._champ is not None else ""
                    if texte.strip():
                        choisis.append(texte)
                    continue
                choisis.append(libelle)
            return choisis
        for bouton, libelle in self._options:
            if not bouton.isChecked():
                continue
            if libelle.casefold() == CHOIX_DECIDE.casefold():
                return ""
            if libelle.casefold() == CHOIX_AUTRE.casefold():
                return self._champ.text() if self._champ is not None else ""
            return libelle
        if not self.question.choix and self._champ is not None:
            return self._champ.text()
        return ""


class ZoneFil(QScrollArea):
    """Le fil prend la largeur visible et ne défile pas horizontalement."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        contenu = self.widget()
        largeur = self.viewport().width()
        if contenu is not None and largeur > 0 and contenu.maximumWidth() != largeur:
            contenu.setMaximumWidth(largeur)


class ChampSaisie(QPlainTextEdit):
    """Ctrl+Entrée envoie. Entrée seule reste un retour à la ligne."""

    demande = Signal()

    def keyPressEvent(self, event) -> None:
        controle = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        if controle and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.demande.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class BoutonLigne(QPushButton):
    """Bouton dont le texte revient à la ligne, sans élargir le panneau."""

    def __init__(self, texte: str):
        super().__init__(texte)
        self._texte = texte
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.setMinimumWidth(120)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, largeur: int) -> int:
        zone = max(40, largeur - 16)
        rect = self.fontMetrics().boundingRect(
            0,
            0,
            zone,
            1000,
            int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
            self._texte,
        )
        return rect.height() + 16

    def sizeHint(self):
        return QSize(160, self.heightForWidth(160))

    def minimumSizeHint(self):
        return QSize(120, self.heightForWidth(120))

    def paintEvent(self, _event) -> None:
        peintre = QPainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, peintre, self)
        if self.isEnabled():
            peintre.setPen(self.palette().color(QPalette.ColorRole.ButtonText))
        else:
            peintre.setPen(
                self.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText)
            )
        zone = self.style().subElementRect(
            QStyle.SubElement.SE_PushButtonContents, option, self
        )
        peintre.drawText(
            zone,
            int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
            self._texte,
        )
        peintre.end()


class ZoneSaisie(QWidget):
    """Le champ et le bouton Envoyer. Ctrl+Entrée envoie, Entrée va à la ligne."""

    envoyer = Signal(str)

    def __init__(self):
        super().__init__()
        self.saisie = ChampSaisie()
        self.saisie.setObjectName("saisie_assistant")
        self.saisie.setPlaceholderText("Écris ton idée. Ctrl+Entrée envoie.")
        self.saisie.setMinimumHeight(140)
        self.saisie.setMaximumHeight(220)
        self.saisie.demande.connect(self.declencher)
        self.bouton = QPushButton("Envoyer")
        self.bouton.setObjectName("envoyer_assistant")
        self.bouton.clicked.connect(self.declencher)
        self.bouton_autres = BoutonLigne("Pose-moi d'autres questions")
        self.bouton_autres.setObjectName("bouton_autres_questions")
        self.bouton_autres.setEnabled(False)
        ligne = QHBoxLayout()
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.addWidget(self.bouton)
        ligne.addWidget(self.bouton_autres)
        ligne.addStretch(1)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(self.saisie)
        disposition.addLayout(ligne)

    def texte(self) -> str:
        return self.saisie.toPlainText().strip()

    def vider(self) -> None:
        self.saisie.clear()

    def declencher(self) -> None:
        texte = self.texte()
        if texte:
            self.envoyer.emit(texte)


def _questions_json(questions) -> list[dict]:
    """Objets complets relus par lire_reponse_assistant."""
    return [
        {
            "id": question.id,
            "sujet": question.sujet,
            "question": question.texte,
            "choix": list(question.choix or []),
            "plusieurs": bool(question.plusieurs),
            "champ": question.champ or "",
        }
        for question in questions
    ]


class PanneauAssistant(QWidget):
    """Discussion affichée. L'envoi et l'application sont décidés par la fenêtre."""

    envoyer = Signal(str)
    ecrire_maintenant = Signal(str)
    demander_autres_questions = Signal(str)
    questions_change = Signal(bool)
    nouvelle = Signal()
    fournisseur_change = Signal(str)
    appliquer = Signal(object)
    ignorer = Signal()
    ouvrir_parametres = Signal()
    lancer_retouche = Signal(object)
    ignorer_retouche = Signal()

    def __init__(self):
        super().__init__()
        self._messages: list[dict] = []
        self._attente: list[QWidget] = []
        self._occupe = False
        self._cartes_a_rendre: list[QFrame] = []
        self.total = QLabel("Discussion : —")
        self.total.setObjectName("discret")
        self.total.setWordWrap(True)
        self.combo = ComboFixe()
        self.combo.setObjectName("fournisseur_assistant")
        self.combo.addItems(list(fournisseurs()))
        self.combo.setCurrentText("DeepSeek")
        self.combo.currentTextChanged.connect(self._maj_note)
        self.combo.currentTextChanged.connect(self.fournisseur_change.emit)
        self.bouton_nouvelle = QPushButton("Nouvelle discussion")
        self.bouton_nouvelle.clicked.connect(self.nouvelle.emit)
        self.zone_saisie = ZoneSaisie()
        self.zone_saisie.envoyer.connect(self._envoyer_libre)
        self.zone_saisie.bouton_autres.clicked.connect(self._demander_autres_questions)
        self.case_questions = CaseCourte("Me poser des questions avant d'écrire")
        self.case_questions.setObjectName("questions_avant_ecrire")
        self.case_questions.setChecked(True)
        self.case_questions.toggled.connect(self.questions_change.emit)
        self.libelle_questions = EtiquetteLigne(
            "Me poser des questions avant d'écrire", self.case_questions
        )
        self.libelle_questions.setObjectName("libelle_questions")
        self._fil = QWidget()
        self._fil.setMinimumWidth(0)
        self._fil.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._fil_layout = QVBoxLayout(self._fil)
        self._fil_layout.setContentsMargins(0, 0, 0, 0)
        self._fil_layout.addStretch(1)
        self.zone = ZoneFil()
        self.zone.setObjectName("discussion_assistant")
        self.zone.setWidgetResizable(True)
        self.zone.setFrameShape(QFrame.Shape.NoFrame)
        self.zone.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.zone.setWidget(self._fil)
        self.zone.setMinimumHeight(80)

        entete = QHBoxLayout()
        libelle_fournisseur = EtiquetteFil("Fournisseur de l'assistant")
        entete.addWidget(libelle_fournisseur, 1)
        entete.addWidget(self.combo, 1)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(self.total)
        disposition.addLayout(entete)
        disposition.addWidget(self.bouton_nouvelle)
        self.separateur_questions = QFrame()
        self.separateur_questions.setObjectName("separateur_questions")
        self.separateur_questions.setFrameShape(QFrame.Shape.HLine)
        self.separateur_questions.setFixedHeight(1)
        self.bandeau_questions = QWidget()
        self.bandeau_questions.setObjectName("bandeau_questions")
        self.bandeau_questions.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        questions = QHBoxLayout(self.bandeau_questions)
        questions.setContentsMargins(8, 6, 8, 6)
        questions.addWidget(self.case_questions, 0)
        questions.addWidget(self.libelle_questions, 1)
        disposition.addWidget(self.zone, 1)
        disposition.addWidget(self.separateur_questions)
        disposition.addWidget(self.bandeau_questions)
        disposition.addWidget(self.zone_saisie)
        self._maj_note()

    def fournisseur(self) -> str:
        return self.combo.currentText() or "DeepSeek"

    def definir_fournisseur(self, nom: str) -> None:
        self.combo.blockSignals(True)
        index = self.combo.findText(nom)
        if index >= 0:
            self.combo.setCurrentIndex(index)
        self.combo.blockSignals(False)
        self._maj_note()

    def definir_occupe(self, occupe: bool) -> None:
        self._occupe = bool(occupe)
        self.zone_saisie.bouton.setEnabled(not occupe)
        self._maj_bouton_autres()
        self.bouton_nouvelle.setEnabled(not occupe)
        self.combo.setEnabled(not occupe)
        self._maj_cartes_questions()

    def questions_avant_ecrire(self) -> bool:
        return self.case_questions.isChecked()

    def definir_questions_avant_ecrire(self, actif: bool) -> None:
        self.case_questions.blockSignals(True)
        self.case_questions.setChecked(bool(actif))
        self.case_questions.blockSignals(False)

    def historique(self) -> list[dict]:
        return [dict(message) for message in self._messages]

    def a_des_messages(self) -> bool:
        return bool(self._messages)

    def vider_saisie(self) -> None:
        self.zone_saisie.vider()

    def vider(self) -> None:
        self._cartes_a_rendre.clear()
        self._messages.clear()
        self._attente.clear()
        while self._fil_layout.count() > 1:
            item = self._fil_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.vider_saisie()
        self._maj_total()
        self._maj_bouton_autres()

    def montrer_attente(self, estime) -> None:
        self.retirer_attente()
        texte = "…"
        if estime is not None:
            texte = f"…  ≈ {formater_cout(estime)}"
        etiquette = self._etiquette(texte, "attente_assistant")
        self._attente.append(etiquette)
        self._poser(etiquette)

    def retirer_attente(self) -> None:
        for widget in self._attente:
            self._fil_layout.removeWidget(widget)
            widget.setParent(None)
            widget.deleteLater()
        self._attente.clear()

    def ajouter_utilisateur(self, texte: str) -> None:
        self._messages.append({"role": "user", "texte": texte, "json_brut": "", "cout_usd": None})
        self._poser(self._etiquette(f"Moi : {texte}", "bulle_utilisateur"))

    def ajouter_reponse(self, resultat, tour_supplementaire: bool = False) -> None:
        self.retirer_attente()
        reponse = resultat.reponse
        detaillees = list(getattr(reponse, "questions_detaillees", None) or [])
        charge = {
            "message": reponse.message,
            "questions": _questions_json(detaillees) if detaillees else list(reponse.questions),
            "proposition": reponse.proposition,
        }
        if detaillees:
            charge["etape"] = str(getattr(reponse, "etape", "") or "")
        if getattr(reponse, "retouche", None) is not None:
            charge["retouche"] = reponse.retouche
        brut = json.dumps(charge, ensure_ascii=False)
        message = {
            "role": "assistant",
            "texte": reponse.message,
            "json_brut": brut,
            "cout_usd": resultat.cout_usd,
            "usage": dict(resultat.usage) if isinstance(resultat.usage, dict) else None,
        }
        if tour_supplementaire:
            message["tour_supplementaire"] = True
        self._messages.append(message)
        if detaillees:
            bulle = self._texte_bulle(reponse.message, [], avec_questions=False)
        else:
            bulle = self._texte_bulle(reponse.message, reponse.questions)
        bulle_widget = self._etiquette(bulle, "bulle_assistant")
        self._poser(bulle_widget)
        if detaillees:
            self._poser(self._creer_carte_questions(detaillees))
        for avertissement in resultat.avertissements or []:
            if avertissement:
                self._poser(self._etiquette(avertissement, "avertissement_assistant"))
        prix = self._prix(resultat.cout_usd, resultat.fournisseur, resultat.modele)
        if prix:
            self._poser(self._etiquette(prix, "cout_message"))
        self._maj_total()
        self._maj_bouton_autres()
        self._maj_cartes_questions()
        self._ancrer_reponse(bulle_widget)

    def ajouter_erreur(self, message: str) -> None:
        self.retirer_attente()
        self._poser(self._etiquette(message or "La réponse n'a pas abouti.", "erreur_assistant"))
        self._poser(LienParametres(self))

    def ajouter_note(self, texte: str) -> None:
        self.retirer_attente()
        if texte:
            self._poser(self._etiquette(texte, "note_assistant"))

    def montrer_carte(self, changements) -> None:
        if not changements:
            return
        carte = QFrame()
        carte.setObjectName("carte_proposition")
        carte.setMinimumWidth(0)
        carte.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        disposition = QVBoxLayout(carte)
        titre = QLabel("Proposition")
        titre.setObjectName("titre_carte")
        titre.setWordWrap(True)
        titre.setMinimumWidth(80)
        disposition.addWidget(titre)
        for changement in changements:
            ligne = QWidget()
            ligne.setObjectName("ligne_proposition")
            ligne.setMinimumWidth(0)
            ligne.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            ligne_disposition = QHBoxLayout(ligne)
            ligne_disposition.setContentsMargins(0, 0, 0, 0)
            case = CaseCourte(changement.libelle)
            case.setChecked(bool(changement.coche))
            case.toggled.connect(lambda coche, cible=changement: setattr(cible, "coche", bool(coche)))
            texte = EtiquetteLigne(changement.libelle, case)
            texte.setObjectName("ligne_changement")
            ligne_disposition.addWidget(case, 0)
            ligne_disposition.addWidget(texte, 1)
            disposition.addWidget(ligne)
        boutons = QHBoxLayout()
        tout = QPushButton("Tout appliquer")
        choix = QPushButton("Appliquer")
        ignorer = QPushButton("Ignorer")
        tout.clicked.connect(lambda: self._tout(changements, carte))
        choix.clicked.connect(lambda: self._choix(changements, carte))
        ignorer.clicked.connect(lambda: self._ignorer(carte))
        for bouton in (tout, choix, ignorer):
            boutons.addWidget(bouton)
        boutons.addStretch(1)
        disposition.addLayout(boutons)
        self._poser(carte)

    def montrer_retouche(self, retouche, texte: str, detail: str = "") -> None:
        """Carte séparée de la proposition. Lancer n'est pas déclenché tout seul."""
        if not isinstance(retouche, dict):
            return
        carte = QFrame()
        carte.setObjectName("carte_retouche")
        disposition = QVBoxLayout(carte)
        titre = QLabel(texte or "Retouche proposée")
        titre.setObjectName("titre_retouche")
        titre.setWordWrap(True)
        disposition.addWidget(titre)
        if str(detail or "").strip():
            ligne = QLabel(str(detail).strip())
            ligne.setObjectName("detail_structure")
            ligne.setWordWrap(True)
            disposition.addWidget(ligne)
        boutons = QHBoxLayout()
        lancer = QPushButton("Lancer")
        ignorer = QPushButton("Ignorer")
        lancer.clicked.connect(lambda: self._lancer_retouche(retouche, carte))
        ignorer.clicked.connect(lambda: self._ignorer_retouche(carte))
        boutons.addWidget(lancer)
        boutons.addWidget(ignorer)
        boutons.addStretch(1)
        disposition.addLayout(boutons)
        self._poser(carte)

    def afficher_discussion(self, data: dict) -> None:
        self.vider()
        messages = data.get("messages") if isinstance(data, dict) else None
        if not isinstance(messages, list):
            self._maj_bouton_autres()
            return
        derniere_carte = None
        dernier_a_une_carte = False
        derniere_bulle = None
        for message in messages:
            if not isinstance(message, dict):
                continue
            role = message.get("role")
            texte = str(message.get("texte") or "")
            if role == "assistant":
                note = {
                    "role": "assistant",
                    "texte": texte,
                    "json_brut": str(message.get("json_brut") or ""),
                    "cout_usd": message.get("cout_usd"),
                    "usage": message.get("usage") if isinstance(message.get("usage"), dict) else None,
                }
                if message.get("tour_supplementaire"):
                    note["tour_supplementaire"] = True
                self._messages.append(note)
                reponse = lire_reponse_assistant(message.get("json_brut") or texte)
                affiche = reponse.message or texte
                detaillees = list(reponse.questions_detaillees or [])
                if detaillees:
                    bulle = self._texte_bulle(affiche, [], avec_questions=False)
                else:
                    bulle = self._texte_bulle(affiche, reponse.questions)
                bulle_widget = self._etiquette(bulle, "bulle_assistant")
                self._poser(bulle_widget)
                derniere_bulle = bulle_widget
                if detaillees:
                    carte = self._creer_carte_questions(detaillees)
                    self._figer_carte_questions(carte)
                    self._poser(carte)
                    derniere_carte = carte
                    dernier_a_une_carte = True
                else:
                    dernier_a_une_carte = False
                prix = self._prix(message.get("cout_usd"), "", "")
                if prix:
                    self._poser(self._etiquette(prix, "cout_message"))
            else:
                self._messages.append(
                    {"role": "user", "texte": texte, "json_brut": "", "cout_usd": None}
                )
                self._poser(self._etiquette(f"Moi : {texte}", "bulle_utilisateur"))
                dernier_a_une_carte = False
        if derniere_carte is not None and dernier_a_une_carte:
            derniere_carte.setProperty("figee", False)
            self._activer_carte(derniere_carte, not self._occupe)
        self._maj_total()
        self._maj_bouton_autres()
        if derniere_bulle is not None:
            self._ancrer_reponse(derniere_bulle)

    def carte(self):
        cartes = [
            widget
            for widget in self.findChildren(QFrame, "carte_proposition")
            if not widget.isHidden()
        ]
        return cartes[-1] if cartes else None

    def _tout(self, changements, carte: QFrame) -> None:
        for case in carte.findChildren(QCheckBox):
            case.setChecked(True)
        self._desactiver(carte)
        self.appliquer.emit(changements)

    def _choix(self, changements, carte: QFrame) -> None:
        self._desactiver(carte)
        self.appliquer.emit(changements)

    def _ignorer(self, carte: QFrame) -> None:
        self._desactiver(carte)
        carte.hide()
        self.ignorer.emit()

    def _lancer_retouche(self, retouche, carte: QFrame) -> None:
        self._desactiver(carte)
        self.lancer_retouche.emit(retouche)

    def _ignorer_retouche(self, carte: QFrame) -> None:
        self._desactiver(carte)
        carte.hide()
        self.ignorer_retouche.emit()

    def _desactiver(self, carte: QFrame) -> None:
        for bouton in carte.findChildren(QPushButton):
            bouton.setEnabled(False)

    def _texte_bulle(self, message: str, questions, avec_questions: bool = True) -> str:
        lignes = [f"Assistant : {message or ''}"]
        if not avec_questions:
            return lignes[0]
        propres = [str(question) for question in (questions or []) if str(question).strip()]
        if propres:
            lignes.append("Questions : " + " · ".join(propres[:3]))
        return "\n".join(lignes)

    def _envoyer_libre(self, texte: str) -> None:
        self.figer_cartes_questions()
        self.envoyer.emit(texte)

    def _demander_autres_questions(self) -> None:
        if self._occupe or not self._a_reponse_assistant():
            return
        self.figer_cartes_questions()
        self.demander_autres_questions.emit(message_autres_questions())

    def _envoyer_reponses(self, carte: QFrame) -> None:
        if carte.property("figee") or self._occupe:
            return
        reponses = [bloc.reponse() for bloc in carte._blocs]
        self._figer_carte_questions(carte, pour_envoi=True)
        self.envoyer.emit(formater_reponses(carte._questions, reponses))

    def _ecrire_depuis_carte(self, carte: QFrame) -> None:
        if carte.property("figee") or self._occupe:
            return
        self._figer_carte_questions(carte, pour_envoi=True)
        self.ecrire_maintenant.emit(message_ecrire_maintenant())

    def figer_cartes_questions(self) -> None:
        for carte in self.findChildren(QFrame, "carte_questions"):
            if not carte.property("figee"):
                self._figer_carte_questions(carte, pour_envoi=True)

    def oublier_gel_des_cartes(self) -> None:
        """L'envoi a lieu : les cartes gelées pour ce clic restent gelées."""
        self._cartes_a_rendre.clear()

    def rendre_cartes_non_envoyees(self) -> None:
        """L'envoi n'a pas eu lieu : seules les cartes de ce clic redeviennent actives."""
        cartes = list(self._cartes_a_rendre)
        self._cartes_a_rendre.clear()
        for carte in cartes:
            try:
                carte.setProperty("figee", False)
            except RuntimeError:
                continue
            self._activer_carte(carte, not self._occupe)

    def _creer_carte_questions(self, questions) -> QFrame:
        carte = QFrame()
        carte.setObjectName("carte_questions")
        carte.setMinimumWidth(0)
        carte.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        carte._questions = list(questions)
        disposition = QVBoxLayout(carte)
        blocs = []
        for numero, question in enumerate(questions, start=1):
            bloc = BlocQuestion(question, numero)
            blocs.append(bloc)
            disposition.addWidget(bloc)
        carte._blocs = blocs
        envoyer = QPushButton("Envoyer mes réponses")
        envoyer.setObjectName("bouton_envoyer_reponses")
        ecrire = QPushButton("Écrire maintenant")
        ecrire.setObjectName("bouton_ecrire_maintenant")
        envoyer.clicked.connect(lambda _coche=False, cible=carte: self._envoyer_reponses(cible))
        ecrire.clicked.connect(lambda _coche=False, cible=carte: self._ecrire_depuis_carte(cible))
        boutons = QVBoxLayout()
        boutons.setContentsMargins(0, 0, 0, 0)
        boutons.addWidget(envoyer)
        boutons.addWidget(ecrire)
        disposition.addLayout(boutons)
        return carte

    def _figer_carte_questions(self, carte: QFrame, *, pour_envoi: bool = False) -> None:
        carte.setProperty("figee", True)
        self._activer_carte(carte, False)
        if pour_envoi:
            self._cartes_a_rendre.append(carte)

    def _activer_carte(self, carte: QFrame, actif: bool) -> None:
        for bouton in carte.findChildren(QAbstractButton):
            bouton.setEnabled(actif)
        for champ in carte.findChildren(QLineEdit):
            champ.setEnabled(actif)

    def _maj_cartes_questions(self) -> None:
        for carte in self.findChildren(QFrame, "carte_questions"):
            if carte.property("figee"):
                self._activer_carte(carte, False)
            else:
                self._activer_carte(carte, not self._occupe)

    def _a_reponse_assistant(self) -> bool:
        return any(message.get("role") == "assistant" for message in self._messages)

    def _maj_bouton_autres(self) -> None:
        self.zone_saisie.bouton_autres.setEnabled(
            (not self._occupe) and self._a_reponse_assistant()
        )

    def _prix(self, cout, fournisseur: str, modele: str) -> str:
        if cout is None:
            return ""
        suite = " ".join(part for part in (fournisseur, modele) if part)
        if suite:
            return f"{formater_cout(cout)} · {suite}"
        return formater_cout(cout)

    def _etiquette(self, texte: str, nom: str) -> EtiquetteFil:
        etiquette = EtiquetteFil(texte)
        etiquette.setObjectName(nom)
        return etiquette

    def _poser(self, widget: QWidget) -> None:
        self._fil_layout.insertWidget(max(0, self._fil_layout.count() - 1), widget)
        barre = self.zone.verticalScrollBar()
        barre.setValue(barre.maximum())

    def _ancrer_reponse(self, bulle: QWidget) -> None:
        """Place le fil au début de la réponse, une fois la mise en page faite."""

        def aller() -> None:
            try:
                if bulle.parentWidget() is None:
                    return
                self._fil_layout.activate()
                self._fil.adjustSize()
                barre = self.zone.verticalScrollBar()
                barre.setValue(max(0, bulle.y()))
            except RuntimeError:
                return

        QTimer.singleShot(0, aller)

    def _maj_total(self) -> None:
        total = None
        for message in self._messages:
            total = ajouter_couts(total, message.get("cout_usd"))
        if total is None:
            self.total.setText("Discussion : —")
        else:
            self.total.setText(f"Discussion : {formater_cout(total)}")

    def _maj_note(self, _nom: str = "") -> None:
        nom = self.fournisseur()
        note = ""
        if nom in fournisseurs():
            try:
                config = obtenir_fournisseur(nom)
            except KeyError:
                config = {}
            morceaux = []
            if config.get("note_prix"):
                morceaux.append(str(config["note_prix"]))
            date = date_tarifs(config)
            if date:
                morceaux.append(f"Tarifs du {date}")
            note = "\n".join(morceaux)
        precision = (
            "Fournisseur de la discussion seulement. "
            "Le morceau est généré avec le fournisseur de la barre du bas."
        )
        note = precision if not note else precision + "\n" + note
        self.combo.setToolTip(note)
        self.total.setToolTip(note)


class LienParametres(QLabel):
    """Lien vers l'onglet Paramètres quand la clé de l'assistant manque."""

    def __init__(self, panneau: PanneauAssistant):
        super().__init__("Ouvrir les paramètres")
        self._panneau = panneau
        self.setObjectName("lien_parametres")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._panneau.ouvrir_parametres.emit()
        super().mouseReleaseEvent(event)
