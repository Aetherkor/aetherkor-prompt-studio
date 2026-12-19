"""Plusieurs langues dans une même chanson. Réponses d'IA factices, aucun réseau."""

import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from suno_prompt.core.assistant import appliquer_changements, comparer, lire_reponse_assistant
from suno_prompt.core.catalogues import langue_autre, langues, liste_langues, max_caracteres_style
from suno_prompt.core.langues import (
    LANGUE_PRINCIPALE,
    a_besoin_de_traduction,
    formule_langues_style,
    lire_langue_morceau,
)
from suno_prompt.core.modeles import Section, VoixNommee
from suno_prompt.core.prompts import (
    messages_assistant,
    messages_paroles,
    messages_retouche_paroles,
    messages_style,
    messages_titre,
)
from suno_prompt.core.validation import erreurs_saisie
from suno_prompt.core.voix_proposition import sections_fusionnees
from suno_prompt.providers.generation import generer, regenerer_style, retoucher_paroles
from suno_prompt.storage.prompts import (
    charger_prompt,
    ecrire_prompt,
    projet_depuis_enregistrement,
)
from suno_prompt.storage.reglages import projet_depuis_donnees, projet_vers_donnees
from suno_prompt.ui.compositeur import Compositeur
from suno_prompt.ui.structure_editeur import EditeurStructure

from tests.fakes import FauxTransport, client_pour, projet_valide


@pytest.fixture
def qapp():
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _client(transport):
    return client_pour("DeepSeek", transport)


def test_une_seule_langue_garde_la_phrase_historique():
    systeme = messages_paroles(
        projet_valide(langue="Anglais", structure=[Section(nom="Verse")]),
        "dark pop",
    )[0]["content"]
    assert "Écris les paroles uniquement en Anglais." in systeme
    utilisateur = messages_paroles(projet_valide(langue="Anglais"))[1]["content"]
    assert "Langue des paroles : Anglais" in utilisateur
    titre = messages_titre(projet_valide(langue="Anglais"))[0]["content"]
    assert "Écris le titre uniquement en Anglais." in titre


def test_titre_multilingue_laisse_choisir_une_langue_ou_les_deux():
    titre = messages_titre(projet_valide(langue="Anglais et Français"))[0]["content"]
    assert "Écris le titre uniquement en Anglais et Français." not in titre
    assert "Le morceau mêle Anglais et Français." in titre
    assert "une seule de ces langues, ou les deux" in titre
    assert "<" not in titre


def test_ancienne_section_sans_langue_reste_vide(tmp_path):
    brut = {"nom": "Verse", "lignes": 4, "voix": ["Femme"]}
    section = Section.depuis(brut)
    assert section.langue == ""
    assert section.vers_dict()["langue"] == ""
    assert "langue" not in brut

    ancien = {
        "titre": "Vieux",
        "theme": "la mer",
        "style_musical": "Pop",
        "structure": [dict(brut)],
        "langue": "Français",
        "paroles": "[Verse]\nbonjour",
        "prompt_style": "pop",
    }
    nom = "20240102_030405_000099.json"
    ecrire_prompt(tmp_path, nom, ancien)
    chemin = tmp_path / nom
    octets = chemin.read_bytes()
    relu = charger_prompt(tmp_path, nom)
    assert "langue" not in relu["structure"][0]
    assert chemin.read_bytes() == octets
    charge = projet_depuis_enregistrement(relu)
    assert charge.structure[0].langue == ""

    session = {"theme": "la mer", "styles": ["Pop"], "structure": [dict(brut)]}
    copie = dict(session["structure"][0])
    projet, _brief = projet_depuis_donnees(session)
    assert session["structure"][0] == copie
    assert projet.structure[0].langue == ""


def _regions_et_langues(selecteur):
    regions = []
    noms = []
    for i in range(selecteur.arbre.topLevelItemCount()):
        parent = selecteur.arbre.topLevelItem(i)
        regions.append(str(parent.data(0, Qt.ItemDataRole.UserRole) or parent.text(0)))
        for j in range(parent.childCount()):
            noms.append(parent.child(j).text(0))
    return regions, noms


def _cocher_langue(selecteur, nom):
    for i in range(selecteur.arbre.topLevelItemCount()):
        parent = selecteur.arbre.topLevelItem(i)
        for j in range(parent.childCount()):
            enfant = parent.child(j)
            if enfant.text(0) == nom:
                enfant.setCheckState(0, Qt.CheckState.Checked)
                return
    raise AssertionError(nom)


def test_langue_de_section_enregistree_et_editee(qapp, tmp_path):
    projet = projet_valide(structure=[Section(nom="Verse", langue="Anglais")])
    donnees = projet_vers_donnees(projet, "")
    assert donnees["structure"][0]["langue"] == "Anglais"
    relu, _brief = projet_depuis_donnees(donnees)
    assert relu.structure[0].langue == "Anglais"

    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    assert "Langue" in [label.text() for label in editeur.findChildren(QLabel)]
    assert editeur.langue_principale.text() == LANGUE_PRINCIPALE
    assert editeur.langues_section.libre_coche.text() == langue_autre()
    regions, noms = _regions_et_langues(editeur.langues_section)
    for nom in liste_langues():
        assert nom in noms
    for region in langues():
        assert region in regions
    editeur.definir([Section(nom="Verse", lignes=4)])
    qapp.processEvents()
    assert editeur.langue_principale.isChecked()
    assert editeur.langues_section.valeurs() == []
    _cocher_langue(editeur.langues_section, "Espagnol")
    qapp.processEvents()
    assert editeur.sections()[0].langue == "Espagnol"
    editeur.langue_principale.setChecked(True)
    qapp.processEvents()
    assert editeur.sections()[0].langue == ""
    editeur.langues_section.libre_coche.setChecked(True)
    editeur.langue_libre.setText("latin")
    qapp.processEvents()
    assert editeur.sections()[0].langue == "latin"


def test_langue_de_section_deja_enregistree_se_reaffiche(qapp, tmp_path):
    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    editeur.definir([Section(nom="Verse", langue="espagnol")])
    qapp.processEvents()
    assert not editeur.langue_principale.isChecked()
    assert editeur.langues_section.valeurs() == ["Espagnol"]
    assert editeur.sections()[0].langue == "Espagnol"

    editeur.definir([Section(nom="Verse", langue="Latin")])
    qapp.processEvents()
    assert editeur.langues_section.libre_coche.isChecked()
    assert editeur.langue_libre.text() == "Latin"
    assert editeur.sections()[0].langue == "Latin"

    donnees = projet_vers_donnees(
        projet_valide(structure=[Section(nom="Chorus", langue="Latin")]),
        "",
    )
    relu, _brief = projet_depuis_donnees(donnees)
    editeur.definir(relu.structure)
    qapp.processEvents()
    assert editeur.langues_section.libre_coche.isChecked()
    assert editeur.langue_libre.text() == "Latin"


def test_repartition_par_section_et_demande_du_theme():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Anglais"),
            Section(nom="Chorus"),
        ]
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "Langue principale : Français" in systeme
    assert "[Verse] en Anglais" in systeme
    assert "langue : Anglais" in systeme
    assert "uniquement en" not in systeme
    assert "Langue principale : Français" in messages_paroles(projet)[1]["content"]

    melange = projet_valide(theme="couplets dans une langue, refrain dans une autre")
    texte = messages_paroles(melange)[0]["content"]
    assert "uniquement en" not in texte
    assert "Cette demande passe avant la langue par défaut" in texte
    assert "Langue principale : Français" in texte
    assert "dans une langue" in messages_paroles(melange)[1]["content"]


def test_assistant_accepte_une_combinaison_et_une_langue_par_section():
    texte = json.dumps(
        {
            "message": "voilà",
            "questions": [],
            "proposition": {
                "langue": "anglais et français",
                "structure": [
                    {"nom": "Verse", "langue": "Anglais"},
                    {"nom": "Chorus", "langue": "français"},
                    {"nom": "Bridge", "langue": "Klingon"},
                ],
            },
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(texte)
    assert lu.proposition["langue"] == "Anglais et Français"
    langues_lues = [section["langue"] for section in lu.proposition["structure"]]
    assert langues_lues == ["Anglais", "Français", "Klingon"]

    refus = lire_reponse_assistant(
        json.dumps(
            {
                "message": "voilà",
                "questions": [],
                "proposition": {"langue": "Français et Klingon", "theme": "brume"},
            },
            ensure_ascii=False,
        )
    )
    assert refus.proposition["langue"] == "Français et Klingon"
    assert refus.proposition["theme"] == "brume"

    projet = projet_valide()
    changements = comparer(projet, lu.proposition)
    assert "langue" in {changement.champ for changement in changements}
    structure = next(changement for changement in changements if changement.champ == "structure")
    assert "hors liste : Klingon" in structure.libelle
    tout = appliquer_changements(projet, changements)
    assert tout.langue == "Anglais et Français"
    assert tout.langue_personnalisee is True
    assert [section.langue for section in tout.structure] == ["Anglais", "Français", "Klingon"]
    assert projet.langue == "Français"
    assert projet.structure == []


def test_traduction_recopie_les_sections_francaises():
    paroles = "[Verse] [soft]\nbonjour le quai\n\n[Chorus] [soft]\nhello night"
    transport = (
        FauxTransport()
        .preparer("dark pop, female vocal")
        .preparer(paroles)
        .preparer("[Chorus] [soft]\nsalut la nuit")
    )
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Français"),
            Section(nom="Chorus", langue="Anglais"),
        ]
    )
    resultat = generer(projet, _client(transport))
    assert len(transport.requetes) == 3
    demande = transport.requetes[2].messages[-1]["content"]
    assert "hello night" in demande
    assert "bonjour le quai" not in demande
    assert "bonjour le quai" in resultat.traduction
    assert "salut la nuit" in resultat.traduction
    assert "[Verse] [soft]" in resultat.traduction
    assert "French and English lyrics" in resultat.prompt_style
    assert len(resultat.prompt_style) <= max_caracteres_style()


def test_retouche_garde_la_langue_de_chaque_section():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Français"),
            Section(nom="Chorus", langue="Anglais"),
        ]
    )
    paroles = "[Verse]\nbonjour le quai\n[Chorus]\nhello night"
    systeme = messages_retouche_paroles(
        projet, paroles, ["Verse", "Chorus"], "plus court"
    )[0]["content"]
    assert "Garde la langue de chaque section" in systeme
    assert "[Verse] en Français" in systeme
    assert "[Chorus] en Anglais" in systeme
    assert "uniquement en" not in systeme

    refrain = messages_retouche_paroles(projet, paroles, ["Chorus"], "plus court")[0]["content"]
    assert "Écris les paroles uniquement en Anglais." in refrain

    vocalises = messages_retouche_paroles(
        projet_valide(
            structure=[
                Section(nom="Verse", langue="Français"),
                Section(nom="Chorus", langue="Anglais", paroles="vocalises", voix=["Femme"]),
            ]
        ),
        "[Chorus] [Female Vocal]\nah ah",
        ["Chorus"],
        "plus aérien",
    )[0]["content"]
    assert "uniquement en" not in vocalises

    transport = (
        FauxTransport()
        .preparer("[Chorus]\nhello the night")
        .preparer("[Chorus]\nsalut la nuit")
    )
    resultat = retoucher_paroles(
        projet, _client(transport), paroles, ["Chorus"], "plus court", "dark pop"
    )
    assert len(transport.requetes) == 2
    assert "bonjour le quai" not in transport.requetes[1].messages[-1]["content"]
    assert "bonjour le quai" in resultat.paroles
    assert "hello the night" in resultat.paroles
    assert "bonjour le quai" in resultat.traduction
    assert "salut la nuit" in resultat.traduction
    assert projet.structure[0].langue == "Français"
    assert projet.structure[1].langue == "Anglais"


def test_formule_anglaise_compte_dans_la_limite():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Français"),
            Section(nom="Chorus", langue="Anglais"),
        ]
    )
    messages = messages_style(projet)
    assert "French and English lyrics" in messages[0]["content"]
    assert "French and English lyrics" in messages[1]["content"]
    assert "compte dans la limite" in messages[1]["content"]
    assert "instrumental, no vocals" not in messages[1]["content"]

    court = regenerer_style(projet, _client(FauxTransport().preparer("dark pop, slow")))
    assert court.prompt_style == "dark pop, slow, French and English lyrics"
    assert len(court.prompt_style) <= max_caracteres_style()

    limite = max_caracteres_style()
    long = regenerer_style(
        projet, _client(FauxTransport().preparer("a" * (limite - 10)))
    )
    assert "French and English lyrics" in long.prompt_style
    assert len(long.prompt_style) <= limite
    assert any("1000" in note for note in long.avertissements)


@pytest.mark.parametrize(
    "theme",
    ["dans une autre vie", "un soldat anglais", "apprendre une autre langue"],
)
def test_expression_courante_garde_une_seule_langue(theme):
    projet = projet_valide(theme=theme)
    systeme = messages_paroles(projet)[0]["content"]
    assert "Écris les paroles uniquement en Français." in systeme
    assert "Cette demande passe avant" not in systeme
    assert "Langue des paroles : Français" in messages_paroles(projet)[1]["content"]
    assert formule_langues_style(projet) == ""
    assert not a_besoin_de_traduction(projet)


@pytest.mark.parametrize(
    "theme",
    ["couplets en français, refrain en anglais", "chanson bilingue"],
)
def test_demande_claire_donne_la_consigne_de_repartition(theme):
    systeme = messages_paroles(projet_valide(theme=theme))[0]["content"]
    assert "Cette demande passe avant la langue par défaut" in systeme
    assert "uniquement en" not in systeme


def test_theme_nomme_les_langues_du_style_et_de_la_traduction():
    projet = projet_valide(
        theme="couplets en français, refrain en anglais",
        structure=[Section(nom="Verse"), Section(nom="Chorus")],
    )
    assert formule_langues_style(projet) == "French and English lyrics"
    assert "French and English lyrics" in messages_style(projet)[1]["content"]
    assert a_besoin_de_traduction(projet)
    transport = (
        FauxTransport()
        .preparer("dark pop, night")
        .preparer("[Verse]\nbonjour\n\n[Chorus]\nhello")
        .preparer("[Verse]\nbonjour\n\n[Chorus]\nsalut")
    )
    resultat = generer(projet, _client(transport))
    assert len(transport.requetes) == 3
    demande = transport.requetes[2].messages[-1]["content"]
    assert "Paroles à traduire" in demande
    assert "bonjour" in demande
    assert "hello" in demande
    assert "French and English lyrics" in resultat.prompt_style


@pytest.mark.parametrize(
    "theme",
    [
        "une chanson sur un soldat anglais",
        "le refrain d'un marin anglais",
        "un couplet au sujet d'un lord anglais",
        "une chanson sur un français",
    ],
)
def test_nationalite_separee_de_la_chanson_reste_une_langue(theme):
    projet = projet_valide(
        theme=theme,
        structure=[Section(nom="Verse"), Section(nom="Chorus")],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "Écris les paroles uniquement en Français." in systeme
    assert "Cette demande passe avant" not in systeme
    assert formule_langues_style(projet) == ""
    assert not a_besoin_de_traduction(projet)


def test_in_language_compte_pour_le_style_et_la_traduction():
    projet = projet_valide(
        theme="chorus in English",
        structure=[Section(nom="Verse"), Section(nom="Chorus")],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "Cette demande passe avant la langue par défaut" in systeme
    assert "uniquement en" not in systeme
    assert formule_langues_style(projet) == "French and English lyrics"
    assert a_besoin_de_traduction(projet)


def test_assistant_fixe_la_langue_de_chaque_section(qapp, tmp_path):
    projet = projet_valide(structure=[Section(nom="Verse"), Section(nom="Chorus")])
    proposition = {
        "structure": [
            {"nom": "Verse", "langue": "English"},
            {"nom": "Chorus", "langue": "Français"},
        ]
    }
    applique = appliquer_changements(projet, comparer(projet, proposition))
    assert [section.langue for section in applique.structure] == ["Anglais", "Français"]

    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    editeur.definir(applique.structure)
    qapp.processEvents()
    editeur.liste.setCurrentRow(0)
    qapp.processEvents()
    assert editeur.langues_section.valeurs() == ["Anglais"]
    editeur.liste.setCurrentRow(1)
    qapp.processEvents()
    assert editeur.langues_section.valeurs() == ["Français"]

    consigne = messages_assistant([], projet, "couplet en anglais")[0]["content"]
    assert "vide signifie la langue principale du morceau" not in consigne
    assert "Une langue de section absente ou vide laisse la langue déjà choisie." in consigne
    assert "écris « Langue principale »" in consigne
    assert "plusieurs langues" in consigne
    assert "Langue de la section" in consigne
    assert "<" not in consigne


def test_structure_sans_langue_garde_la_langue_deja_choisie():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Anglais"),
            Section(nom="Chorus", langue="Français"),
        ]
    )
    proposition = {"structure": [{"nom": "Verse", "lignes": 6}, {"nom": "Chorus", "lignes": 4}]}
    changements = comparer(projet, proposition)
    applique = appliquer_changements(projet, changements)
    assert [section.langue for section in applique.structure] == ["Anglais", "Français"]

    fusion = sections_fusionnees(
        projet.structure,
        [{"nom": "Verse", "langue": ""}, {"nom": "Chorus"}],
        projet=projet,
    )
    assert [section.langue for section in fusion] == ["Anglais", "Français"]


def test_langue_vide_dans_la_proposition_nefface_pas_la_langue():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Anglais"),
            Section(nom="Chorus", langue="Français"),
        ]
    )
    proposition = {
        "structure": [
            {"nom": "Verse", "langue": ""},
            {"nom": "Chorus", "langue": ""},
        ]
    }
    applique = appliquer_changements(projet, comparer(projet, proposition))
    assert [section.langue for section in applique.structure] == ["Anglais", "Français"]

    paroles = "[Verse]\nhello\n[Chorus]\nbonjour"
    resultat = retoucher_paroles(
        projet,
        _client(FauxTransport()),
        paroles,
        [],
        "garde la forme",
        "dark pop",
        structure=[
            {"nom": "Verse", "langue": ""},
            {"nom": "Chorus", "langue": ""},
        ],
    )
    assert [section.langue for section in projet.structure] == ["Anglais", "Français"]
    assert "hello" in resultat.paroles


def test_langue_principale_dans_la_proposition_vide_la_langue_enregistree():
    projet = projet_valide(structure=[Section(nom="Verse", langue="Anglais")])
    proposition = {"structure": [{"nom": "Verse", "langue": "Langue principale"}]}
    applique = appliquer_changements(projet, comparer(projet, proposition))
    assert applique.structure[0].langue == ""
    structure = next(
        changement
        for changement in comparer(projet, proposition)
        if changement.champ == "structure"
    )
    assert "langue Verse : Anglais → langue principale" in structure.libelle
    assert "Langue principale" not in (applique.structure[0].langue or "")


def test_retouche_de_structure_sans_langue_garde_la_langue():
    projet = projet_valide(
        structure=[
            Section(nom="Verse", langue="Anglais"),
            Section(nom="Chorus", langue="Français"),
        ]
    )
    paroles = "[Verse]\nhello\n[Chorus]\nbonjour"
    retoucher_paroles(
        projet,
        _client(FauxTransport()),
        paroles,
        [],
        "garde la forme",
        "dark pop",
        structure=[{"nom": "Verse"}, {"nom": "Chorus"}],
    )
    assert [section.langue for section in projet.structure] == ["Anglais", "Français"]


def test_langue_du_morceau_anglaise_ou_en_liste_est_appliquee():
    projet = projet_valide()
    for valeur, attendu in (
        ("English", "Anglais"),
        ("English and French", "Anglais et Français"),
        (["Français", "Anglais"], "Français et Anglais"),
    ):
        lu = lire_reponse_assistant(
            json.dumps(
                {"message": "voilà", "questions": [], "proposition": {"langue": valeur}},
                ensure_ascii=False,
            )
        )
        assert lu.proposition["langue"] == attendu
        applique = appliquer_changements(projet, comparer(projet, lu.proposition))
        assert applique.langue == attendu

    latin = lire_reponse_assistant(
        json.dumps(
            {"message": "voilà", "questions": [], "proposition": {"langue": "Latin"}},
            ensure_ascii=False,
        )
    )
    ligne = next(
        changement
        for changement in comparer(projet, latin.proposition)
        if changement.champ == "langue"
    )
    assert "hors liste : Latin" in ligne.libelle
    assert appliquer_changements(projet, [ligne]).langue == "Latin"

    ecartee = lire_reponse_assistant(
        json.dumps(
            {"message": "voilà", "questions": [], "proposition": {"langue": 12, "theme": "brume"}},
            ensure_ascii=False,
        )
    )
    changements = comparer(projet, ecartee.proposition)
    assert any("non appliquée" in changement.libelle for changement in changements)
    assert appliquer_changements(projet, changements).langue == "Français"


def _decocher_langue(selecteur, nom):
    for i in range(selecteur.arbre.topLevelItemCount()):
        parent = selecteur.arbre.topLevelItem(i)
        for j in range(parent.childCount()):
            enfant = parent.child(j)
            if enfant.text(0) == nom:
                enfant.setCheckState(0, Qt.CheckState.Unchecked)
                return
    raise AssertionError(nom)


def test_theme_et_section_acceptent_plusieurs_langues(qapp, tmp_path):
    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    _cocher_langue(compositeur.langues, "Anglais")
    qapp.processEvents()
    projet = compositeur.lire_projet()
    assert projet.langue == "Français et Anglais"

    compositeur.langues.vider()
    compositeur.langues.libre_coche.setChecked(True)
    compositeur.langues.libre.setText("Latin, Klingon")
    qapp.processEvents()
    assert compositeur.lire_projet().langue == "Latin et Klingon"

    compositeur.structure.definir([Section(nom="Verse", lignes=4)])
    qapp.processEvents()
    _cocher_langue(compositeur.structure.langues_section, "Espagnol")
    _cocher_langue(compositeur.structure.langues_section, "Italien")
    qapp.processEvents()
    assert compositeur.structure.sections()[0].langue == "Espagnol et Italien"

    compositeur.structure.langue_principale.setChecked(True)
    compositeur.structure.langues_section.libre_coche.setChecked(True)
    compositeur.structure.langue_libre.setText("Latin, Klingon")
    qapp.processEvents()
    assert compositeur.structure.sections()[0].langue == "Latin et Klingon"
    compositeur.close()
    qapp.processEvents()


def test_langues_deja_enregistrees_se_recochent(qapp, tmp_path):
    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    compositeur.afficher_projet(projet_valide(langue="English"))
    qapp.processEvents()
    assert compositeur.langues.valeurs() == ["Anglais"]

    compositeur.afficher_projet(projet_valide(langue="Français et Anglais"))
    qapp.processEvents()
    assert compositeur.langues.valeurs() == ["Français", "Anglais"]

    compositeur.afficher_projet(projet_valide(langue="Latin"))
    qapp.processEvents()
    assert compositeur.langues.libre_coche.isChecked()
    assert compositeur.langues.libre.text() == "Latin"

    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    editeur.definir([Section(nom="Verse", langue="English")])
    qapp.processEvents()
    assert editeur.langues_section.valeurs() == ["Anglais"]
    editeur.definir([Section(nom="Verse", langue="Anglais et Français")])
    qapp.processEvents()
    assert editeur.langues_section.valeurs() == ["Français", "Anglais"]
    compositeur.close()
    qapp.processEvents()


def test_assistant_accepte_plusieurs_langues_de_section():
    projet = projet_valide(structure=[Section(nom="Verse"), Section(nom="Chorus"), Section(nom="Bridge")])
    for valeur in ("Anglais et Français", "Anglais, Français", ["Anglais", "Français"]):
        proposition = {"structure": [{"nom": "Verse", "langue": valeur}]}
        applique = appliquer_changements(projet, comparer(projet, proposition))
        assert applique.structure[0].langue == "Anglais et Français"


def test_voix_une_langue_enregistree_et_vide_suit_la_section(qapp, tmp_path):
    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    compositeur.editeur_voix.ajouter_voix(nom="Marie", qui="Femme")
    qapp.processEvents()
    carte = compositeur.editeur_voix._cartes[0]
    _cocher_langue(carte.langue, "Anglais")
    qapp.processEvents()
    voix = compositeur.lire_projet().voix[0]
    assert voix.langue == "Anglais"

    donnees = projet_vers_donnees(compositeur.lire_projet(), "")
    relu, _brief = projet_depuis_donnees(donnees)
    compositeur.afficher_projet(relu)
    qapp.processEvents()
    carte = compositeur.editeur_voix._cartes[0]
    assert carte.langue.valeurs() == ["Anglais"]
    assert compositeur.lire_projet().voix[0].langue == "Anglais"

    _decocher_langue(carte.langue, "Anglais")
    qapp.processEvents()
    assert compositeur.lire_projet().voix[0].langue == ""
    compositeur.close()
    qapp.processEvents()


def test_assistant_langue_de_voix_et_retour_a_la_section():
    projet = projet_valide(
        voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme")],
        structure=[Section(nom="Verse")],
    )
    changements = comparer(
        projet,
        {"personnages": [{"nom": "Marie", "langue": "English"}]},
    )
    ligne = next(item for item in changements if item.champ == "voix_modifiee")
    assert "langue Anglais" in ligne.libelle
    applique = appliquer_changements(projet, changements)
    assert applique.voix[0].langue == "Anglais"

    vide = comparer(applique, {"personnages": [{"nom": "Marie", "langue": ""}]})
    assert not any(item.champ == "voix_modifiee" for item in vide)
    assert appliquer_changements(applique, vide).voix[0].langue == "Anglais"

    retour = comparer(
        applique,
        {"personnages": [{"nom": "Marie", "langue": "Langue de la section"}]},
    )
    ligne_retour = next(item for item in retour if item.champ == "voix_modifiee")
    assert "langue de la section" in ligne_retour.libelle
    assert appliquer_changements(applique, retour).voix[0].langue == ""


def test_deux_langues_sur_une_voix_garde_la_premiere():
    projet = projet_valide(
        voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme")],
    )
    for valeur in ("Anglais et Français", "Anglais, Français", ["Anglais", "Français"]):
        changements = comparer(projet, {"personnages": [{"nom": "Marie", "langue": valeur}]})
        ligne = next(item for item in changements if item.champ == "voix_modifiee")
        assert "Anglais" in ligne.libelle
        assert "Français non appliquée" in ligne.libelle
        applique = appliquer_changements(projet, changements)
        assert applique.voix[0].langue == "Anglais"


def test_consigne_paroles_dit_les_langues_des_sections_et_des_voix():
    projet = projet_valide(
        structure=[Section(nom="Verse", langue="Anglais et Français")],
        voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Italien")],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "[Verse] en Anglais et Français" in systeme
    assert "Marie chante en Italien" in systeme
    assert "Une voix sans langue suit la langue de la section" in systeme


def test_demande_du_theme_garde_les_langues_deja_choisies():
    projet = projet_valide(
        theme="couplets en français, refrain en anglais",
        structure=[
            Section(nom="Verse", langue="Espagnol"),
            Section(nom="Chorus"),
        ],
        voix=[VoixNommee(cle="Luca", nom="Luca", qui="Homme", langue="Italien")],
    )
    systeme = messages_paroles(projet)[0]["content"]
    assert "Cette demande passe avant la langue par défaut" in systeme
    assert "[Verse] en Espagnol" in systeme
    assert "Luca chante en Italien" in systeme
    assert "Ces choix déjà faits passent avant la demande du thème" in systeme


def test_formule_style_liste_chaque_langue_une_fois():
    projet = projet_valide(
        structure=[Section(nom="Verse", langue="Anglais et Français")],
    )
    formule = formule_langues_style(projet)
    assert formule == "French and English lyrics"
    assert "Anglais et Français lyrics" not in formule
    style = messages_style(projet)[0]["content"]
    assert "French and English lyrics" in style
    assert "French and Anglais et Français lyrics" not in style


def test_titre_suit_les_langues_d_une_section_ou_d_une_voix():
    projet = projet_valide(
        structure=[Section(nom="Verse", langue="Anglais")],
        voix=[VoixNommee(cle="Marie", nom="Marie", langue="Espagnol")],
    )
    titre = messages_titre(projet)[0]["content"]
    assert "Écris le titre uniquement en Français." not in titre
    assert "Le morceau mêle" in titre
    assert "ou plusieurs" in titre
    assert "Français" in titre and "Anglais" in titre and "Espagnol" in titre


def test_traduction_mixte_garde_les_lignes_d_une_voix_francaise():
    paroles = "[Verse]\n[Marie]\nbonjour le quai\n[John]\nhello night"
    projet = projet_valide(
        voix=[
            VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Français"),
            VoixNommee(cle="John", nom="John", qui="Homme", langue="Anglais"),
        ],
        structure=[Section(nom="Verse", voix_citees=["Marie", "John"])],
    )
    transport = (
        FauxTransport()
        .preparer("dark pop")
        .preparer(paroles)
        .preparer("[Verse]\n[John]\nsalut la nuit")
    )
    resultat = generer(projet, _client(transport))
    demande = transport.requetes[2].messages[-1]["content"]
    assert "hello night" in demande
    assert "bonjour le quai" not in demande
    assert "bonjour le quai" in resultat.traduction
    assert "salut la nuit" in resultat.traduction
    assert len(transport.requetes) == 3


def test_traduction_indecise_envoie_les_lignes_et_previent():
    paroles = "[Verse]\nhello night"
    projet = projet_valide(
        structure=[Section(nom="Verse", langue="Français et Anglais")],
        voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme")],
    )
    transport = (
        FauxTransport()
        .preparer("dark pop")
        .preparer(paroles)
        .preparer("[Verse]\nsalut la nuit")
    )
    resultat = generer(projet, _client(transport))
    demande = transport.requetes[2].messages[-1]["content"]
    assert "hello night" in demande
    assert any("envoyées à la traduction" in note for note in resultat.avertissements)
    assert any("Relis la traduction" in note for note in resultat.avertissements)

    ensemble = "[Verse]\n[Marie & John]\nhello together"
    projet_duo = projet_valide(
        voix=[
            VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Français"),
            VoixNommee(cle="John", nom="John", qui="Homme", langue="Anglais"),
        ],
        structure=[Section(nom="Verse", voix_citees=["Marie", "John"])],
    )
    transport_duo = (
        FauxTransport()
        .preparer("dark pop")
        .preparer(ensemble)
        .preparer("[Verse]\n[Marie & John]\nsalut ensemble")
    )
    resultat_duo = generer(projet_duo, _client(transport_duo))
    assert "hello together" in transport_duo.requetes[2].messages[-1]["content"]
    assert any("envoyées à la traduction" in note for note in resultat_duo.avertissements)


def test_langue_de_section_inutilisable_est_signalee_sans_autre_changement():
    projet = projet_valide(structure=[Section(nom="Verse", langue="Anglais", lignes=4)])
    proposition = {"structure": [{"nom": "Verse", "langue": 12, "lignes": 4}]}
    changements = comparer(projet, proposition)
    structure = next(item for item in changements if item.champ == "structure")
    assert "langue Verse non appliquée" in structure.libelle
    applique = appliquer_changements(projet, changements)
    assert applique.structure[0].langue == "Anglais"


def test_langue_du_morceau_vide_ne_cree_aucune_ligne():
    projet = projet_valide()
    for valeur in ("", "…", [], [""], None):
        langue, hors, ecartee = lire_langue_morceau(valeur)
        assert langue == ""
        assert hors == []
        assert ecartee == ""
        lu = lire_reponse_assistant(
            json.dumps(
                {"message": "voilà", "questions": [], "proposition": {"langue": valeur, "theme": "brume"}},
                ensure_ascii=False,
            )
        )
        changements = comparer(projet, lu.proposition)
        assert not any(item.champ in {"langue", "langue_ecartee"} for item in changements)

    encore = lire_reponse_assistant(
        json.dumps(
            {"message": "voilà", "questions": [], "proposition": {"langue": 12, "theme": "brume"}},
            ensure_ascii=False,
        )
    )
    changements = comparer(projet, encore.proposition)
    assert any("la valeur n'est pas une langue" in item.libelle for item in changements)


def test_langue_principale_et_vide_gardent_ou_rendent_la_langue():
    projet = projet_valide(structure=[Section(nom="Verse", langue="Anglais et Français")])
    garde = appliquer_changements(
        projet,
        comparer(projet, {"structure": [{"nom": "Verse", "langue": ""}]}),
    )
    assert garde.structure[0].langue == "Anglais et Français"
    principale = appliquer_changements(
        projet,
        comparer(projet, {"structure": [{"nom": "Verse", "langue": "Langue principale"}]}),
    )
    assert principale.structure[0].langue == ""


def test_assistant_voix_ignore_points_et_nombres_melanges():
    projet = projet_valide(voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Anglais")])
    for valeur in ("…, Français", ["…", "Français"], [12, "Français"]):
        changements = comparer(projet, {"personnages": [{"nom": "Marie", "langue": valeur}]})
        ligne = next(item for item in changements if item.champ == "voix_modifiee")
        assert "langue Français" in ligne.libelle
        assert "langue …" not in ligne.libelle
        assert "langue 12" not in ligne.libelle
        applique = appliquer_changements(projet, changements)
        assert applique.voix[0].langue == "Français"

    seul = comparer(projet, {"personnages": [{"nom": "Marie", "langue": "12"}]})
    ligne = next(item for item in seul if item.champ == "voix_modifiee")
    assert "langue non appliquée" in ligne.libelle
    assert appliquer_changements(projet, seul).voix[0].langue == "Anglais"


def test_assistant_voix_ignore_signes_et_garde_hors_liste():
    projet = projet_valide(voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Anglais")])
    for valeur in ("??, Français", "---, Français", "12.5, Français"):
        changements = comparer(projet, {"personnages": [{"nom": "Marie", "langue": valeur}]})
        applique = appliquer_changements(projet, changements)
        assert applique.voix[0].langue == "Français"

    seul = comparer(projet, {"personnages": [{"nom": "Marie", "langue": "-12"}]})
    ligne = next(item for item in seul if item.champ == "voix_modifiee")
    assert "langue non appliquée" in ligne.libelle
    assert appliquer_changements(projet, seul).voix[0].langue == "Anglais"

    for valeur in ("Latin", "Klingon"):
        changements = comparer(projet, {"personnages": [{"nom": "Marie", "langue": valeur}]})
        assert appliquer_changements(projet, changements).voix[0].langue == valeur


def test_assistant_section_ignore_valeur_sans_lettre():
    projet = projet_valide(structure=[Section(nom="Verse", langue="Anglais", lignes=4)])
    seul = comparer(projet, {"structure": [{"nom": "Verse", "langue": "12", "lignes": 4}]})
    structure = next(item for item in seul if item.champ == "structure")
    assert "langue Verse non appliquée" in structure.libelle
    assert appliquer_changements(projet, seul).structure[0].langue == "Anglais"

    melange = appliquer_changements(
        projet,
        comparer(projet, {"structure": [{"nom": "Verse", "langue": "…, Français"}]}),
    )
    assert melange.structure[0].langue == "Français"


def test_assistant_morceau_ignore_valeur_sans_lettre():
    projet = projet_valide()
    seul = lire_reponse_assistant(
        json.dumps(
            {"message": "voilà", "questions": [], "proposition": {"langue": "12", "theme": "brume"}},
            ensure_ascii=False,
        )
    )
    changements = comparer(projet, seul.proposition)
    assert any("la valeur n'est pas une langue" in item.libelle for item in changements)
    assert appliquer_changements(projet, changements).langue == "Français"

    melange = lire_reponse_assistant(
        json.dumps(
            {"message": "voilà", "questions": [], "proposition": {"langue": "…, Français"}},
            ensure_ascii=False,
        )
    )
    assert melange.proposition["langue"] == "Français"
    assert appliquer_changements(projet, comparer(projet, melange.proposition)).langue == "Français"


def test_theme_sans_langue_cochee_demande_une_langue(qapp, tmp_path):
    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    compositeur.champ_theme.setPlainText("une nuit")
    compositeur.styles.definir(["Pop"])
    _decocher_langue(compositeur.langues, "Français")
    qapp.processEvents()
    projet = compositeur.lire_projet()
    assert projet.langue == ""
    assert projet.langue_personnalisee is False
    assert "Cochez au moins une langue des paroles." in erreurs_saisie(projet)
    assert "Renseignez la langue personnalisée des paroles." not in erreurs_saisie(projet)
    compositeur.close()
    qapp.processEvents()


def test_voix_autre_refuse_une_valeur_sans_lettre(qapp, tmp_path):
    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    compositeur.editeur_voix.ajouter_voix(nom="Marie", qui="Femme")
    qapp.processEvents()
    carte = compositeur.editeur_voix._cartes[0]
    carte.langue.libre_coche.setChecked(True)
    carte.langue.libre.setText("12")
    qapp.processEvents()
    assert compositeur.lire_projet().voix[0].langue == ""
    compositeur.close()
    qapp.processEvents()


def test_section_langue_principale_se_reaffiche(qapp, tmp_path):
    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    editeur.definir([Section(nom="Verse", langue="Langue principale")])
    qapp.processEvents()
    assert editeur.langue_principale.isChecked()
    assert editeur.langues_section.valeurs() == []
    assert not editeur.langues_section.libre_coche.isChecked()
    assert editeur.sections()[0].langue == ""


def test_theme_autre_ignore_valeur_sans_lettre(qapp, tmp_path):
    compositeur = Compositeur(tmp_path)
    qapp.processEvents()
    _decocher_langue(compositeur.langues, "Français")
    compositeur.langues.libre_coche.setChecked(True)
    compositeur.langues.libre.setText("12")
    qapp.processEvents()
    assert compositeur.lire_projet().langue == ""

    compositeur.langues.libre.setText("??")
    qapp.processEvents()
    assert compositeur.lire_projet().langue == ""

    compositeur.langues.libre.setText("…, Français")
    qapp.processEvents()
    assert compositeur.lire_projet().langue == "Français"

    compositeur.langues.libre.setText("12")
    qapp.processEvents()
    projet = compositeur.lire_projet()
    assert projet.langue == ""
    compositeur.close()
    qapp.processEvents()


def test_assistant_applique_la_langue_filtree_d_une_voix():
    ajout = projet_valide()
    changements = comparer(
        ajout,
        {"personnages": [{"nom": "Marie", "qui": "Femme", "langue": "…, Français"}]},
    )
    applique = appliquer_changements(ajout, changements)
    assert applique.voix[0].langue == "Français"

    projet = projet_valide(voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Anglais")])
    modifications = comparer(
        projet,
        {"personnages": [{"nom": "Marie", "langue": "…, Français"}]},
    )
    assert appliquer_changements(projet, modifications).voix[0].langue == "Français"


def test_structure_autre_ignore_valeur_sans_lettre(qapp, tmp_path):
    editeur = EditeurStructure(tmp_path)
    qapp.processEvents()
    editeur.definir([Section(nom="Verse", lignes=4)])
    qapp.processEvents()
    editeur.langues_section.libre_coche.setChecked(True)
    editeur.langue_libre.setText("12")
    qapp.processEvents()
    assert editeur.sections()[0].langue == ""

    editeur.langue_libre.setText("…, Français")
    qapp.processEvents()
    assert editeur.sections()[0].langue == "Français"


def _proposition_reelle(proposition: dict):
    return lire_reponse_assistant(
        json.dumps(
            {"message": "voilà", "questions": [], "proposition": proposition},
            ensure_ascii=False,
        )
    )


def test_parcours_reel_voix_revient_a_la_langue_de_la_section():
    projet = projet_valide(
        voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Anglais")],
        structure=[Section(nom="Verse")],
    )
    lu = _proposition_reelle(
        {"personnages": [{"nom": "Marie", "langue": "Langue de la section"}], "theme": "brume"}
    )
    changements = comparer(projet, lu.proposition)
    ligne = next(item for item in changements if item.champ == "voix_modifiee")
    assert "langue de la section" in ligne.libelle
    assert appliquer_changements(projet, changements).voix[0].langue == ""


def test_parcours_reel_deux_langues_voix_signale_la_seconde():
    projet = projet_valide(
        voix=[VoixNommee(cle="Marie", nom="Marie", qui="Femme", langue="Anglais")],
    )
    lu = _proposition_reelle(
        {"personnages": [{"nom": "Marie", "langue": "Anglais, Français"}], "theme": "brume"}
    )
    changements = comparer(projet, lu.proposition)
    ligne = next(item for item in changements if item.champ == "voix_modifiee")
    assert "Français non appliquée" in ligne.libelle
    assert appliquer_changements(projet, changements).voix[0].langue == "Anglais"


def test_parcours_reel_voix_ajoutee_signale_la_seconde_langue():
    projet = projet_valide()
    lu = _proposition_reelle(
        {
            "personnages": [{"nom": "John", "qui": "Homme", "langue": "Anglais, Français"}],
            "theme": "brume",
        }
    )
    changements = comparer(projet, lu.proposition)
    ligne = next(item for item in changements if item.champ == "voix_ajoutee")
    assert "langue Anglais" in ligne.libelle
    assert "Français non appliquée" in ligne.libelle
    applique = appliquer_changements(projet, changements)
    ajoutee = next(voix for voix in applique.voix if voix.nom == "John")
    assert ajoutee.langue == "Anglais"
