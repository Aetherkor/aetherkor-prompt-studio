"""Thème sombre (défaut) et thème clair. Couleurs du compteur de style."""

from __future__ import annotations

COULEUR_OK = "#3cba7a"
COULEUR_ATTENTION = "#e0a84a"
COULEUR_DEPASSEMENT = "#e15b64"


def couleur_compteur(nombre: int, limite: int = 1000) -> str:
    """Vert sous 85 %, orange jusqu'à la limite, rouge au-delà."""
    if nombre > limite:
        return COULEUR_DEPASSEMENT
    if nombre >= int(limite * 0.85):
        return COULEUR_ATTENTION
    return COULEUR_OK


def _feuille(
    fond,
    panneau,
    texte,
    discret,
    champ,
    bord,
    accent,
    accent_texte,
    bandeau_ok,
    texte_ok,
    bandeau_erreur,
    texte_erreur,
    bandeau_attention,
    texte_attention,
    surbrillance,
) -> str:
    return f"""
    QWidget {{
        background: {fond};
        color: {texte};
        font-size: 13px;
    }}
    QMainWindow, QScrollArea, QScrollArea > QWidget > QWidget {{
        background: {fond};
    }}
    QGroupBox {{
        background: {panneau};
        border: 1px solid {bord};
        border-radius: 8px;
        margin-top: 14px;
        padding: 10px 8px 8px 8px;
        font-weight: 400;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 4px;
        font-weight: 600;
    }}
    QGroupBox[section="true"] {{
        margin-top: 4px;
        padding-top: 8px;
    }}
    QGroupBox[section="true"]::title {{
        height: 0px;
        width: 0px;
        padding: 0px;
        color: transparent;
    }}
    QLabel#titre_section {{
        background: transparent;
        font-size: 15px;
        font-weight: 600;
    }}
    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background: {champ};
        color: {texte};
        border: 1px solid {bord};
        border-radius: 6px;
        padding: 4px 6px;
        selection-background-color: {accent};
        selection-color: {accent_texte};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}
    QPushButton {{
        background: {panneau};
        color: {texte};
        border: 1px solid {bord};
        border-radius: 6px;
        padding: 6px 12px;
    }}
    QPushButton:hover {{
        border-color: {accent};
    }}
    QPushButton:disabled {{
        color: {discret};
    }}
    QPushButton#principal {{
        background: {accent};
        color: {accent_texte};
        border: none;
        font-weight: 600;
    }}
    QTreeWidget, QListWidget {{
        background: {champ};
        color: {texte};
        border: 1px solid {bord};
        border-radius: 6px;
    }}
    QTreeWidget::item, QListWidget::item {{
        padding: 3px 4px;
    }}
    QTreeWidget::indicator,
    QListWidget::indicator,
    QAbstractItemView::indicator,
    QTreeWidget::indicator:unchecked,
    QListWidget::indicator:unchecked,
    QAbstractItemView::indicator:unchecked,
    QTreeWidget::indicator:unchecked:selected,
    QListWidget::indicator:unchecked:selected,
    QAbstractItemView::indicator:unchecked:selected {{
        width: 16px;
        height: 16px;
        border: 1px solid {bord};
        border-radius: 3px;
        background: {champ};
    }}
    QTreeWidget::indicator:checked,
    QListWidget::indicator:checked,
    QAbstractItemView::indicator:checked,
    QTreeWidget::indicator:checked:selected,
    QListWidget::indicator:checked:selected,
    QAbstractItemView::indicator:checked:selected {{
        width: 16px;
        height: 16px;
        border: 1px solid {accent};
        border-radius: 3px;
        background: {accent};
    }}
    QHeaderView::section {{
        background: {panneau};
        color: {texte};
        border: none;
    }}
    QTabWidget::pane {{
        border: 1px solid {bord};
        border-radius: 8px;
        background: {fond};
    }}
    QTabBar::tab {{
        background: {panneau};
        color: {texte};
        border: 1px solid {bord};
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        padding: 6px 14px;
        margin-right: 2px;
    }}
    QTabBar::tab:selected {{
        background: {accent};
        color: {accent_texte};
    }}
    QStatusBar {{
        background: {panneau};
        color: {discret};
    }}
    QLabel#discret {{
        color: {discret};
    }}
    QLabel#banniere {{
        border-radius: 6px;
        padding: 8px;
    }}
    QLabel#banniere[genre="ok"] {{
        background: {bandeau_ok};
        color: {texte_ok};
    }}
    QLabel#banniere[genre="erreur"] {{
        background: {bandeau_erreur};
        color: {texte_erreur};
    }}
    QLabel#banniere[genre="attention"] {{
        background: {bandeau_attention};
        color: {texte_attention};
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {bord};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        width: 14px;
        margin: -6px 0;
        background: {accent};
        border-radius: 7px;
    }}
    QCheckBox, QRadioButton {{
        background: transparent;
        spacing: 6px;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border: 1px solid {bord};
        border-radius: 3px;
        background: {champ};
    }}
    QCheckBox::indicator:checked {{
        background: {accent};
        border-color: {accent};
    }}
    QRadioButton::indicator {{
        width: 16px;
        height: 16px;
        border: 1px solid {bord};
        border-radius: 8px;
        background: {champ};
    }}
    QRadioButton::indicator:checked {{
        background: {accent};
        border-color: {accent};
    }}
    QLabel#bulle_utilisateur {{
        background: {champ};
        color: {texte};
        border: 1px solid {bord};
        border-radius: 8px;
        padding: 6px 8px;
    }}
    QLabel#bulle_assistant {{
        background: {panneau};
        color: {texte};
        border: 1px solid {bord};
        border-left: 4px solid {accent};
        border-radius: 8px;
        padding: 6px 8px;
    }}
    QFrame#separateur_questions {{
        background: {bord};
        border: none;
        min-height: 1px;
        max-height: 1px;
        margin-top: 8px;
    }}
    QWidget#bandeau_questions {{
        background: {panneau};
        border: 1px solid {bord};
        border-radius: 8px;
    }}
    QWidget#ligne_choix[coche="true"] {{
        background: {surbrillance};
        border-radius: 6px;
    }}
    """


def feuille(nom: str) -> str:
    if nom == "clair":
        return _feuille(
            "#f4f1eb",
            "#fffcf8",
            "#1d1b22",
            "#6d6875",
            "#ffffff",
            "#ddd6cc",
            "#5b4cdb",
            "#ffffff",
            "#e5f6ec",
            "#145c38",
            "#fde8ea",
            "#8c1d28",
            "#fff4d6",
            "#6d4a00",
            "#e4dffc",
        )
    return _feuille(
        "#1c1b22",
        "#26252e",
        "#f3efe8",
        "#b7b2c2",
        "#15141a",
        "#3c3948",
        "#7c6af7",
        "#ffffff",
        "#1c3d2e",
        "#b6f0d0",
        "#3d2226",
        "#ffc1c6",
        "#3d3420",
        "#ffe2a8",
        "#3a3268",
    )


def appliquer_theme(application, nom: str) -> None:
    if application is None:
        return
    feuille_voulue = feuille(nom)
    if application.styleSheet() == feuille_voulue:
        return
    application.setStyleSheet(feuille_voulue)
