"""Liaison assistant → structure et voix. Aucun appel d'IA."""

import pytest

from suno_prompt.core.assistant import appliquer_changements, comparer
from suno_prompt.core.modeles import Projet, Section, VoixNommee
from suno_prompt.core.parametres_ia import appliquer_parametres_ia
from suno_prompt.core.prompts import messages_assistant
from suno_prompt.core.structure import (
    aligner_lignes_liste,
    forme_balises_section,
    libelle_alternance,
    precision_repliques,
    relation_des_voix,
)
from suno_prompt.core.voix import repliques_automatiques
from suno_prompt.core.voix_proposition import decrire_repliques

_LISTE_HUIT_UN = [{"voix": "Santa", "lignes": 8}, {"voix": "Groot", "lignes": 1}]
_NOTE_DE_SIX = (
    "Total des répliques : 9 lignes (8 + 1). "
    "Le nombre de lignes passe de 6 à 9."
)
_NOTE_DE_HUIT = (
    "Total des répliques : 9 lignes (8 + 1). "
    "Le nombre de lignes passe de 8 à 9."
)


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _santa():
    return VoixNommee(cle="Santa", nom="Santa", qui="Homme")


def _groot():
    return VoixNommee(cle="Groot", nom="Groot", qui="Homme")


def _appliquer(proposition, projet=None):
    projet = projet or Projet()
    return appliquer_changements(projet, comparer(projet, proposition))


def _coches(editeur):
    from PySide6.QtCore import Qt

    cles = []
    for i in range(editeur.voix.count()):
        item = editeur.voix.item(i)
        if item.checkState() == Qt.CheckState.Checked:
            cles.append(item.data(Qt.ItemDataRole.UserRole))
    return cles


def _textes(editeur):
    return [editeur.liste.item(i).text() for i in range(editeur.liste.count())]


def _fermer(compositeur, qapp):
    compositeur.close()
    qapp.processEvents()


def _montrer(compositeur, qapp, projet):
    compositeur.afficher_projet(projet)
    qapp.processEvents()


def test_une_proposition_affiche_le_mode_et_les_voix(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    proposition = {
        "personnages": [
            {"nom": "Santa", "qui": "Homme"},
            {"nom": "Groot", "qui": "Femme"},
        ],
        "structure": [
            {"nom": "Verse", "cite": ["Santa"], "repliques": "une voix"},
            {"nom": "Chorus", "cite": ["Santa", "Groot"], "repliques": "ensemble"},
            {
                "nom": "Bridge",
                "cite": ["Santa", "Groot"],
                "repliques": {"mode": "alterner", "lignes": 3},
            },
            {
                "nom": "Outro",
                "cite": ["Santa", "Groot"],
                "repliques": {"mode": "alterner", "lignes": 1},
            },
        ],
    }
    projet = _appliquer(proposition)
    assert [section.repliques for section in projet.structure] == [
        "une voix",
        "ensemble",
        {"mode": "alterner", "lignes": 3},
        {"mode": "alterner", "lignes": 1},
    ]
    compositeur = Compositeur(tmp_path)
    _montrer(compositeur, qapp, projet)
    structure = compositeur.structure
    assert _textes(structure) == [
        "Couplet (Verse) — Une voix · Santa",
        "Refrain (Chorus) — Un ensemble · Santa, Groot",
        "Pont (Bridge) — Une alternance · Santa, Groot",
        "Fin (Outro) — Une alternance · Santa, Groot",
    ]
    structure.liste.setCurrentRow(0)
    qapp.processEvents()
    assert structure.mode_une.isChecked()
    assert _coches(structure) == ["Santa"]
    structure.liste.setCurrentRow(1)
    qapp.processEvents()
    assert structure.mode_ensemble.isChecked()
    assert _coches(structure) == ["Santa", "Groot"]
    structure.liste.setCurrentRow(2)
    qapp.processEvents()
    assert structure.mode_alterner.isChecked()
    assert structure.spin_alterner.value() == 3
    assert structure.note_chaque_ligne.isHidden()
    assert _coches(structure) == ["Santa", "Groot"]
    structure.liste.setCurrentRow(3)
    qapp.processEvents()
    assert structure.mode_alterner.isChecked()
    assert structure.spin_alterner.value() == 1
    assert structure.note_chaque_ligne.isHidden() is False
    assert structure.note_chaque_ligne.text() == "à chaque ligne"
    _fermer(compositeur, qapp)


def test_une_section_sans_voix_garde_son_nom_seul(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    _montrer(
        compositeur,
        qapp,
        Projet(structure=[Section(nom="Verse"), Section(nom="Chorus", repliques="une voix")]),
    )
    assert _textes(compositeur.structure) == [
        "Couplet (Verse)",
        "Refrain (Chorus)",
    ]
    _fermer(compositeur, qapp)


def test_deux_voix_sans_mode_deviennent_un_ensemble(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    proposition = {
        "personnages": [
            {"nom": "Santa", "qui": "Homme"},
            {"nom": "Groot", "qui": "Femme"},
        ],
        "structure": [{"nom": "Verse", "cite": ["Santa", "Groot"]}],
    }
    projet = _appliquer(proposition)
    assert projet.structure[0].voix_citees == ["Santa", "Groot"]
    assert projet.structure[0].repliques == "ensemble"
    compositeur = Compositeur(tmp_path)
    _montrer(compositeur, qapp, projet)
    structure = compositeur.structure
    assert structure.mode_ensemble.isChecked()
    assert structure.mode_une.isChecked() is False
    assert _coches(structure) == ["Santa", "Groot"]
    assert _textes(structure) == ["Couplet (Verse) — Un ensemble · Santa, Groot"]
    _fermer(compositeur, qapp)


def test_une_voix_explicite_reste_une_voix_meme_a_deux():
    projet = _appliquer(
        {
            "personnages": [
                {"nom": "Santa", "qui": "Homme"},
                {"nom": "Groot", "qui": "Femme"},
            ],
            "structure": [
                {"nom": "Verse", "cite": ["Santa", "Groot"], "repliques": "une voix"},
            ],
        }
    )
    assert projet.structure[0].voix_citees == ["Santa", "Groot"]
    assert projet.structure[0].repliques == "une voix"
    prefill = Projet()
    appliquer_parametres_ia(
        prefill,
        {
            "personnages": [
                {"nom": "Santa", "qui": "Homme"},
                {"nom": "Groot", "qui": "Femme"},
            ],
            "structure": [
                {"nom": "Verse", "cite": ["Santa", "Groot"], "repliques": "une voix"},
            ],
        },
    )
    assert prefill.structure[0].repliques == "une voix"


def test_le_preremplissage_devine_l_ensemble_sans_mode():
    projet = Projet()
    appliquer_parametres_ia(
        projet,
        {
            "personnages": [
                {"nom": "Santa", "qui": "Homme"},
                {"nom": "Groot", "qui": "Femme"},
            ],
            "structure": [{"nom": "Chorus", "cite": ["Santa", "Groot"]}],
        },
    )
    assert projet.structure[0].voix_citees == ["Santa", "Groot"]
    assert projet.structure[0].repliques == "ensemble"


def test_une_voix_de_groupe_devient_un_ensemble():
    choeur = VoixNommee(cle="choeur", effectif="plusieurs")
    assert repliques_automatiques("une voix", ["choeur"], [choeur], []) == "ensemble"
    assert (
        repliques_automatiques(
            {"mode": "alterner", "lignes": 2},
            ["choeur"],
            [choeur],
            [],
        )
        == {"mode": "alterner", "lignes": 2}
    )
    projet = _appliquer(
        {
            "personnages": [{"nom": "Choeur", "effectif": "plusieurs"}],
            "structure": [{"nom": "Chorus", "cite": ["Choeur"]}],
        }
    )
    assert projet.structure[0].voix_citees == ["choeur"]
    assert projet.structure[0].repliques == "ensemble"


def test_une_liste_ou_une_alternance_deja_la_n_est_pas_aplatie():
    projet = Projet(
        voix=[_santa(), _groot()],
        structure=[
            Section(
                nom="Verse",
                lignes=8,
                voix_citees=["Santa"],
                repliques={"mode": "alterner", "lignes": 4},
            ),
            Section(
                nom="Chorus",
                lignes=4,
                voix_citees=["Santa"],
                repliques=[{"voix": "Santa", "lignes": 2}],
            ),
        ],
    )
    applique = _appliquer(
        {
            "structure": [
                {"nom": "Verse", "lignes": 8, "cite": ["Santa", "Groot"]},
                {"nom": "Chorus", "lignes": 4, "cite": ["Santa", "Groot"]},
            ]
        },
        projet,
    )
    assert applique.structure[0].repliques == {"mode": "alterner", "lignes": 4}
    assert applique.structure[0].lignes == 8
    assert applique.structure[0].voix_citees == ["Santa", "Groot"]
    assert applique.structure[1].repliques == [{"voix": "Santa", "lignes": 2}]
    assert applique.structure[1].lignes == 4


def test_la_somme_des_repliques_manuelles_devient_le_nombre_de_lignes():
    section = Section(
        nom="Verse",
        lignes=6,
        voix_citees=["Santa", "Groot"],
        repliques=list(_LISTE_HUIT_UN),
    )
    assert aligner_lignes_liste(section) == _NOTE_DE_SIX
    assert section.lignes == 9

    au_choix = Section(nom="Verse", repliques=list(_LISTE_HUIT_UN))
    note = aligner_lignes_liste(au_choix)
    assert au_choix.lignes == 9
    assert "au choix" in note
    assert "passe à 9" in note

    deja = Section(nom="Verse", lignes=9, repliques=list(_LISTE_HUIT_UN))
    assert aligner_lignes_liste(deja) == ""
    assert deja.lignes == 9

    alternance = Section(
        nom="Verse",
        lignes=6,
        repliques={"mode": "alterner", "lignes": 1},
    )
    assert aligner_lignes_liste(alternance) == ""
    assert alternance.lignes == 6

    vide = Section(nom="Verse", lignes=6, repliques=[])
    assert aligner_lignes_liste(vide) == ""
    assert vide.lignes == 6

    instrumental = Section(
        nom="Verse",
        lignes=6,
        paroles="instrumental",
        repliques=list(_LISTE_HUIT_UN),
    )
    assert aligner_lignes_liste(instrumental) == ""
    assert instrumental.lignes == 6


def test_le_preremplissage_aligne_une_liste_ecrite():
    projet = Projet()
    appliquer_parametres_ia(
        projet,
        {
            "personnages": [
                {"nom": "Santa", "qui": "Homme"},
                {"nom": "Groot", "qui": "Femme"},
            ],
            "structure": [
                {
                    "nom": "Verse",
                    "lignes": 6,
                    "cite": ["Santa", "Groot"],
                    "repliques": list(_LISTE_HUIT_UN),
                }
            ],
        },
    )
    assert projet.structure[0].repliques == _LISTE_HUIT_UN
    assert projet.structure[0].lignes == 9


def test_l_onglet_aligne_le_total_quand_on_saisit_les_repliques(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.editeur_voix.ajouter_voix(nom="Groot", qui="Femme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse", lignes=6)])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    compositeur.structure.cocher_voix("Groot")
    qapp.processEvents()
    compositeur.structure.choisir_repliques("alterner")
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].lignes == 6
    compositeur.structure.choisir_repliques("liste")
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].lignes == 6
    assert compositeur.structure.note_total_lignes.text() == ""
    compositeur.structure.ajouter_ligne_replique("Santa", 8)
    compositeur.structure.ajouter_ligne_replique("Groot", 1)
    qapp.processEvents()
    section = compositeur.lire_projet().structure[0]
    assert section.lignes == 9
    assert section.repliques == _LISTE_HUIT_UN
    assert "8 + 1" in compositeur.structure.note_total_lignes.text()
    assert compositeur.structure.note_total_lignes.isHidden() is False
    assert compositeur.structure.lignes.value() == 9
    _fermer(compositeur, qapp)


def test_l_onglet_dit_le_passage_de_huit_a_neuf(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    compositeur = Compositeur(tmp_path)
    compositeur.editeur_voix.ajouter_voix(nom="Santa", qui="Homme")
    compositeur.editeur_voix.ajouter_voix(nom="Groot", qui="Femme")
    qapp.processEvents()
    compositeur.structure.definir([Section(nom="Verse", lignes=8)])
    qapp.processEvents()
    compositeur.structure.cocher_voix("Santa")
    compositeur.structure.cocher_voix("Groot")
    compositeur.structure.choisir_repliques("liste")
    compositeur.structure.ajouter_ligne_replique("Santa", 8)
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].lignes == 8
    assert compositeur.structure.note_total_lignes.text() == ""
    compositeur.structure.ajouter_ligne_replique("Groot", 1)
    qapp.processEvents()
    assert compositeur.lire_projet().structure[0].lignes == 9
    assert compositeur.structure.note_total_lignes.text() == _NOTE_DE_HUIT
    _fermer(compositeur, qapp)


def test_ouvrir_un_ecart_deja_enregistre_ne_le_corrige_pas(qapp, tmp_path):
    from suno_prompt.ui.bilan import blocs_bilan
    from suno_prompt.ui.compositeur import Compositeur

    projet = Projet(
        theme="une note",
        styles=["Pop"],
        voix=[_santa(), _groot()],
        structure=[
            Section(
                nom="Verse",
                lignes=6,
                voix_citees=["Santa", "Groot"],
                repliques=list(_LISTE_HUIT_UN),
            )
        ],
    )
    compositeur = Compositeur(tmp_path)
    _montrer(compositeur, qapp, projet)
    assert projet.structure[0].lignes == 6
    assert compositeur.lire_projet().structure[0].lignes == 6
    assert compositeur.structure.note_total_lignes.text() == ""
    texte = "\n".join(
        ligne.texte for bloc in blocs_bilan(projet, cle_presente=True) for ligne in bloc.lignes
    )
    assert "écart : 9 lignes dans les répliques, 6 indiquées" in texte
    assert projet.structure[0].lignes == 6
    _fermer(compositeur, qapp)


def test_une_ligne_se_dit_a_chaque_ligne():
    assert libelle_alternance(1) == "à chaque ligne"
    assert libelle_alternance(2) == "alternance toutes les 2 lignes"
    une = {"mode": "alterner", "lignes": 1}
    deux = {"mode": "alterner", "lignes": 2}
    assert decrire_repliques(une) == "à chaque ligne"
    assert decrire_repliques(deux) == "alternance toutes les 2 lignes"
    assert "toutes les 1" not in decrire_repliques(une)
    projet = Projet(
        voix=[_santa(), _groot()],
        structure=[
            Section(nom="Verse", voix_citees=["Santa", "Groot"], repliques=une),
            Section(nom="Chorus", voix_citees=["Santa", "Groot"], repliques=deux),
        ],
    )
    precision = precision_repliques(projet.structure[0], projet)
    assert "à chaque ligne" in precision
    assert "toutes les 1" not in precision
    assert "alternance toutes les 2 lignes" in precision_repliques(projet.structure[1], projet)
    relation = relation_des_voix(projet)
    assert "Verse : à chaque ligne" in relation
    assert "Chorus : alternance toutes les 2 lignes" in relation
    forme = forme_balises_section(projet.structure[0], projet)
    assert forme.endswith("À chaque ligne.")
    assert "toutes les 1" not in forme
    forme_deux = forme_balises_section(projet.structure[1], projet)
    assert forme_deux.endswith("Alternance toutes les 2 lignes.")


def test_l_assistant_exige_cite_et_repliques_des_qu_il_y_a_plusieurs_voix():
    projet = Projet(
        theme="une note",
        voix=[_santa(), _groot()],
        structure=[Section(nom="Verse"), Section(nom="Chorus")],
    )
    systeme = messages_assistant([], projet, "propose un duo")[0]["content"]
    assert "chaque section chantée" in systeme
    assert "« cite »" in systeme
    assert "« repliques »" in systeme
    assert "« une voix »" in systeme
    assert "« ensemble »" in systeme
    assert '{"mode": "alterner", "lignes": N}' in systeme
    assert "Une section instrumentale garde « cite » vide" in systeme
    assert "nom, lignes, rimes, ambiance, intensite, vocal, paroles, voix, cite, repliques," in systeme


def _choeur():
    return VoixNommee(
        cle="choeur",
        nom="Choeur",
        qui="Choeur / Chorale",
        effectif="plusieurs",
    )


def test_un_ensemble_sans_cite_coche_la_voix_de_groupe(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    projet = Projet(
        voix=[_santa(), _choeur()],
        structure=[Section(nom="Chorus")],
    )
    applique = _appliquer(
        {"structure": [{"nom": "Chorus", "cite": [], "repliques": "ensemble"}]},
        projet,
    )
    assert applique.structure[0].voix_citees == ["choeur"]
    assert applique.structure[0].repliques == "ensemble"
    compositeur = Compositeur(tmp_path)
    _montrer(compositeur, qapp, applique)
    structure = compositeur.structure
    structure.liste.setCurrentRow(0)
    qapp.processEvents()
    assert structure.mode_ensemble.isChecked()
    assert _coches(structure) == ["choeur"]
    _fermer(compositeur, qapp)


def test_un_ensemble_sans_cite_coche_le_duo(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    projet = Projet(
        voix=[_santa(), _groot()],
        structure=[Section(nom="Chorus")],
    )
    applique = _appliquer(
        {"structure": [{"nom": "Chorus", "cite": [], "repliques": "ensemble"}]},
        projet,
    )
    assert applique.structure[0].voix_citees == ["Santa", "Groot"]
    assert applique.structure[0].repliques == "ensemble"
    compositeur = Compositeur(tmp_path)
    _montrer(compositeur, qapp, applique)
    structure = compositeur.structure
    structure.liste.setCurrentRow(0)
    qapp.processEvents()
    assert structure.mode_ensemble.isChecked()
    assert _coches(structure) == ["Santa", "Groot"]
    _fermer(compositeur, qapp)


def test_une_seule_voix_solo_n_est_pas_cochee_pour_un_ensemble():
    projet = Projet(voix=[_santa()], structure=[Section(nom="Chorus")])
    applique = _appliquer(
        {"structure": [{"nom": "Chorus", "cite": [], "repliques": "ensemble"}]},
        projet,
    )
    assert applique.structure[0].voix_citees == []
    assert applique.structure[0].repliques == "ensemble"


def test_une_alternance_sans_cite_coche_les_voix_du_projet(qapp, tmp_path):
    from suno_prompt.ui.compositeur import Compositeur

    projet = Projet(
        voix=[_santa(), _groot()],
        structure=[Section(nom="Verse")],
    )
    applique = _appliquer(
        {
            "structure": [
                {
                    "nom": "Verse",
                    "voix_citees": [],
                    "repliques": {"mode": "alterner", "lignes": 2},
                }
            ]
        },
        projet,
    )
    assert applique.structure[0].voix_citees == ["Santa", "Groot"]
    assert applique.structure[0].repliques == {"mode": "alterner", "lignes": 2}
    compositeur = Compositeur(tmp_path)
    _montrer(compositeur, qapp, applique)
    structure = compositeur.structure
    structure.liste.setCurrentRow(0)
    qapp.processEvents()
    assert structure.mode_alterner.isChecked()
    assert structure.spin_alterner.value() == 2
    assert _coches(structure) == ["Santa", "Groot"]
    _fermer(compositeur, qapp)


def test_une_section_instrumentale_sans_cite_ne_recoit_pas_de_voix():
    projet = Projet(
        voix=[_santa(), _groot()],
        structure=[Section(nom="Break", paroles="instrumental")],
    )
    applique = _appliquer(
        {
            "structure": [
                {
                    "nom": "Break",
                    "paroles": "instrumental",
                    "cite": [],
                    "repliques": "ensemble",
                }
            ]
        },
        projet,
    )
    assert applique.structure[0].paroles == "instrumental"
    assert applique.structure[0].voix_citees == []


def test_une_citation_deja_la_n_est_pas_remplacee_quand_cite_est_vide():
    projet = Projet(
        voix=[_santa(), _groot(), _choeur()],
        structure=[Section(nom="Chorus", voix_citees=["Santa"], repliques="une voix")],
    )
    applique = _appliquer(
        {"structure": [{"nom": "Chorus", "cite": [], "repliques": "ensemble"}]},
        projet,
    )
    assert applique.structure[0].voix_citees == ["Santa"]
    assert applique.structure[0].repliques == "ensemble"


def test_le_preremplissage_complete_l_ensemble_sans_cite():
    projet = Projet(voix=[_santa(), _groot()])
    appliquer_parametres_ia(
        projet,
        {"structure": [{"nom": "Chorus", "cite": [], "repliques": "ensemble"}]},
    )
    assert projet.structure[0].nom == "Chorus"
    assert projet.structure[0].voix_citees == ["Santa", "Groot"]
    assert projet.structure[0].repliques == "ensemble"
