"""Qualité des paroles et du style. Aucun appel payant : transport factice seulement."""

import pytest

from suno_prompt.core.modeles import ResultatGeneration, Section
from suno_prompt.core.parametres_ia import assainir_parametres
from suno_prompt.core.prompts import (
    PRINCIPE_BALISE_AUDIBLE,
    PRINCIPE_DUO,
    PRINCIPE_PHRASES_CITEES,
    PRINCIPE_CONTRAINTE_REMPLACEE,
    PRINCIPE_STYLE_COURT,
    PRINCIPE_THEME_CONTRAINTES,
    messages_assistant,
    messages_compression_style,
    messages_parametres,
    messages_paroles,
    messages_structure_instrumentale,
    messages_style,
    messages_traduction,
)
from suno_prompt.core.sortie import retirer_segments_exclus, synonymes_a_citer
from suno_prompt.core.structure import construire_ligne_structure, construire_tags_section, sections_qui_citent
from suno_prompt.core.texte import (
    avertir_phrases_absentes,
    balises_contiennent_du_francais,
    contient_francais,
    indication_anglaise_courte,
    phrases_citees,
)
from suno_prompt.providers.generation import generer, regenerer_style
from suno_prompt.providers.secrets import CoffreMemoire

from tests.fakes import FauxTransport, client_pour, projet_valide


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


def _systeme(requete) -> str:
    return requete.messages[0]["content"]


def _disposition_de(disposition, widget):
    if disposition is None:
        return None
    for index in range(disposition.count()):
        item = disposition.itemAt(index)
        if item.widget() is widget:
            return disposition
        trouve = _disposition_de(item.layout(), widget)
        if trouve is not None:
            return trouve
    return None


def _decocher(selecteur, nom: str) -> None:
    from PySide6.QtCore import Qt

    for i in range(selecteur.arbre.topLevelItemCount()):
        parent = selecteur.arbre.topLevelItem(i)
        for j in range(parent.childCount()):
            enfant = parent.child(j)
            if enfant.text(0) == nom:
                enfant.setCheckState(0, Qt.CheckState.Unchecked)
                return
    raise AssertionError(nom)


class _TransportRaison(FauxTransport):
    def envoyer(self, requete):
        brute = super().envoyer(requete)
        brute.reasoning_tokens = 42
        return brute


def test_les_phrases_citees_sont_extraites_telles_quelles():
    assert phrases_citees('Il dit « bonjour la nuit » puis "salut" et “ciao”.') == [
        "bonjour la nuit",
        "salut",
        "ciao",
    ]
    assert phrases_citees("rien") == []
    assert avertir_phrases_absentes('Dis « bonjour ».', "") == []
    assert avertir_phrases_absentes('Dis « bonjour ».', "[Verse]\nbonjour") == []
    assert avertir_phrases_absentes('Dis « bonjour ».', "[Verse]\nau revoir") == [
        "La phrase citée « bonjour » n'apparaît pas telle quelle dans les paroles."
    ]


def test_une_phrase_absente_avertit_sans_nouvel_appel():
    transport = FauxTransport().preparer("night, soft").preparer("[Verse]\nau revoir")
    projet = projet_valide(theme='Il répète « bonjour la nuit » à chaque ligne.')
    resultat = generer(projet, client_pour("OpenAI", transport))
    assert len(transport.requetes) == 2
    assert any(
        "bonjour la nuit" in message and "telle quelle" in message
        for message in resultat.avertissements
    )


def test_une_phrase_presente_ou_un_style_seul_reste_silencieux():
    transport = FauxTransport().preparer("night, soft").preparer("[Verse]\nbonjour la nuit")
    projet = projet_valide(theme='Il répète « bonjour la nuit ».')
    resultat = generer(projet, client_pour("OpenAI", transport))
    assert not any("telle quelle" in message for message in resultat.avertissements)

    style = FauxTransport().preparer("night, soft")
    seul = regenerer_style(
        projet_valide(theme='Il dit « bonjour la nuit ».'),
        client_pour("OpenAI", style),
    )
    assert len(style.requetes) == 1
    assert not any("telle quelle" in message for message in seul.avertissements)


def test_les_consignes_citees_passent_avant_le_reste():
    paroles = messages_paroles(projet_valide())[0]["content"]
    assert PRINCIPE_PHRASES_CITEES in paroles
    assert PRINCIPE_BALISE_AUDIBLE in paroles
    assert PRINCIPE_DUO in paroles
    assert paroles.index(PRINCIPE_PHRASES_CITEES) < paroles.index("Boîte à outils Suno")

    assistant = messages_assistant([], projet_valide(), "une ballade")[0]["content"]
    assert PRINCIPE_PHRASES_CITEES in assistant
    assert PRINCIPE_THEME_CONTRAINTES in assistant
    assert assistant.index(PRINCIPE_PHRASES_CITEES) < assistant.index("Réponds en français")


def test_ambiance_courte_est_gardee_et_une_longue_coupe_a_la_phrase():
    courte = assainir_parametres(
        {"structure": [{"nom": "Verse", "ambiance": "pluie froide sur le quai de la gare"}]}
    )
    assert courte["structure"][0]["ambiance"] == "pluie froide sur le quai de la gare"

    avec_point = assainir_parametres(
        {"structure": [{"nom": "Verse", "ambiance": "Il pleut. " + " ".join(["mot"] * 30)}]}
    )
    assert avec_point["structure"][0]["ambiance"] == "Il pleut."

    avec_virgule = assainir_parametres(
        {"structure": [{"nom": "Verse", "ambiance": "Un quai vide, " + " ".join(["mot"] * 30)}]}
    )
    assert avec_virgule["structure"][0]["ambiance"] == "Un quai vide"

    voix = assainir_parametres(
        {
            "structure": [
                {
                    "nom": "Verse",
                    "voix_libre": "soft vocal, " + " ".join(["word"] * 20),
                }
            ]
        }
    )
    assert voix["structure"][0]["voix_libre"] == "soft vocal"

    systeme = messages_parametres("ballade", "pluie")[0]["content"]
    assistant = messages_assistant([], projet_valide(), "bonjour")[0]["content"]
    assert "vingtaine de mots" in systeme
    assert "douzaine de mots" in systeme
    assert "vingtaine de mots" in assistant
    assert "douzaine de mots" in assistant
    assert "3 mots au plus" not in assistant


def test_l_ambiance_francaise_guide_les_paroles_sans_entrer_dans_les_balises():
    francais = Section(
        nom="Verse",
        ambiance="pluie froide sur le quai",
        intensite="douce",
        vocal="chuchoté",
        voix=["Femme"],
        interpretation="distant horn",
    )
    assert "pluie froide sur le quai" not in construire_tags_section(francais)
    assert construire_tags_section(francais)[-1] == "distant horn"
    assert "ambiance : pluie froide sur le quai" in construire_ligne_structure([francais])

    anglais = Section(
        nom="Verse",
        ambiance="Melancholic",
        intensite="douce",
        vocal="chuchoté",
        voix=["Femme"],
    )
    assert construire_tags_section(anglais) == ["Female Vocal", "Whisper", "Soft", "Melancholic"]


def test_le_style_vise_une_fourchette_courte_du_catalogue():
    from suno_prompt.core.catalogues import cible_caracteres_style

    assert cible_caracteres_style() == (300, 500)
    systeme = messages_style(projet_valide(references_artistes=False, tempo_bpm=150))[0]["content"]
    assert PRINCIPE_STYLE_COURT in systeme
    assert "300" in systeme and "500" in systeme
    assert "1000" in systeme
    assert "20 à 30" not in systeme
    assert "dense et enrichi" not in systeme
    assert "12. production / mix / texture." in systeme
    assert "N'inclus aucune référence" in systeme
    assert "retire d'abord l'époque et le groove" in systeme

    avec = messages_style(projet_valide(references_artistes=True))[0]["content"]
    assert "traits sonores" in avec
    assert "sous la forme « in the style of X »" not in avec
    assert "N'inclus aucune référence" not in avec

    compression = messages_compression_style("a, b")[0]["content"]
    assert "300" in compression and "500" in compression
    assert "Tu n'inventes aucun tag" in compression
    assert "une seule ligne" in compression.lower()


def test_la_mise_en_page_est_decrite_sans_chevrons():
    projet = projet_valide()
    textes = [
        messages_paroles(projet)[0]["content"],
        messages_paroles(projet_valide(longueur="Courte"))[0]["content"],
        messages_paroles(projet_valide(voix_sans_paroles=True))[0]["content"],
        messages_style(projet)[0]["content"],
        messages_structure_instrumentale(projet_valide(instrumental=True))[0]["content"],
        messages_traduction("[Verse]\nhello")[0]["content"],
        messages_parametres("ballade", "pluie")[0]["content"],
        messages_assistant([], projet, "bonjour")[0]["content"],
    ]
    for texte in textes:
        assert "<" not in texte and ">" not in texte
    assert "chevrons" in messages_paroles(projet)[0]["content"]
    assert "chevrons" in messages_style(projet)[0]["content"]


def test_une_relance_note_son_motif_et_garde_le_raisonnement_a_part(tmp_path):
    from suno_prompt.storage.journal import journaliser, lire_journal

    transport = (
        _TransportRaison()
        .preparer("night, soft")
        .preparer("[Verse]\n<ligne chantée>\nbonjour")
        .preparer("[Verse]\nbonjour")
    )
    client = client_pour("xAI", transport)
    client.carnet = lambda message: journaliser(tmp_path, message)
    resultat = generer(projet_valide(), client)
    assert all(requete.raisonnement == "low" for requete in transport.requetes)
    assert resultat.usage["reasoning_tokens"] == 42 * len(transport.requetes)
    journal = lire_journal(tmp_path)
    assert "Relance (exclusion)" in journal
    assert "passage entre chevrons" in journal

    style = FauxTransport().preparer("la nuit douce").preparer("night, soft").preparer("[Verse]\nbonjour")
    notes = []
    client_style = client_pour("OpenAI", style)
    client_style.carnet = notes.append
    generer(projet_valide(), client_style)
    assert any("style anglais" in note for note in notes)

    balises = (
        FauxTransport()
        .preparer("night, soft")
        .preparer("[Verse] [Voix douce]\nbonjour")
        .preparer("[Verse] [Soft Vocal]\nbonjour")
    )
    notes_balises = []
    client_balises = client_pour("OpenAI", balises)
    client_balises.carnet = notes_balises.append
    generer(projet_valide(), client_balises)
    assert any("balises anglaises" in note for note in notes_balises)
    assert not any("exclusion" in note for note in notes_balises)


def test_generer_un_titre_est_propose_avec_le_bouton(qapp, tmp_path):
    from PySide6.QtWidgets import QCheckBox

    from suno_prompt.ui.fenetre import FenetrePrincipale

    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=CoffreMemoire())
    fenetre.show()
    qapp.processEvents()
    compositeur = fenetre.compositeur
    assert "Générer les prompts" in compositeur.generer_titre.toolTip()
    assert _disposition_de(compositeur.layout(), compositeur.generer_titre) is _disposition_de(
        compositeur.layout(), compositeur.bouton_generer
    )
    page_theme = compositeur.onglets_forme.widget(1).widget()
    assert compositeur.generer_titre not in page_theme.findChildren(QCheckBox)
    fenetre.close()
    qapp.processEvents()


def test_chaque_nouvelle_sauvegarde_auto_prend_sa_propre_heure(qapp, tmp_path):
    from suno_prompt.ui.fenetre import FenetrePrincipale

    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=CoffreMemoire())
    ancien = "Auto - une nuit d'été - 1999-01-01 00:00:00"
    fenetre.compositeur.resultats.titre_sauvegarde.setText(ancien)
    fenetre._titre_sauvegarde_auto = ancien
    projet = projet_valide()
    resultat = ResultatGeneration(theme=projet.theme)
    titre = fenetre._choisir_titre_sauvegarde(resultat, projet, nouveau_fichier=True)
    assert titre.startswith("Auto - une nuit d'été - ")
    assert titre != ancien
    assert "1999-01-01" not in titre

    fenetre.compositeur.resultats.titre_sauvegarde.setText("Ma nuit")
    assert fenetre._choisir_titre_sauvegarde(resultat, projet, nouveau_fichier=True) == "Ma nuit"

    fenetre.compositeur.resultats.titre_sauvegarde.setText(ancien)
    fenetre._titre_sauvegarde_auto = ancien
    assert fenetre._choisir_titre_sauvegarde(resultat, projet, nouveau_fichier=False) == ancien

    resultat.titre_chanson = "Nuit salée"
    fenetre.compositeur.resultats.titre_sauvegarde.setText(ancien)
    fenetre._titre_sauvegarde_auto = ancien
    assert fenetre._choisir_titre_sauvegarde(resultat, projet, nouveau_fichier=True) == "Nuit salée"
    fenetre.close()
    qapp.processEvents()


def test_sections_qui_citent_un_instrument():
    structure = [
        Section(nom="Verse", ambiance="un piano lointain"),
        Section(nom="Chorus", ambiance="pluie"),
        Section(nom="Bridge", ambiance="Le Piano revient"),
    ]
    assert sections_qui_citent(structure, "Piano") == ["Verse", "Bridge"]
    assert sections_qui_citent(structure, "Guitare") == []
    assert sections_qui_citent(structure, " ") == []


def test_retirer_un_instrument_signale_l_ambiance_sans_le_faire_au_chargement(qapp, tmp_path):
    from suno_prompt.ui.fenetre import FenetrePrincipale

    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=CoffreMemoire())
    fenetre.show()
    qapp.processEvents()
    compositeur = fenetre.compositeur
    compositeur.afficher_projet(
        projet_valide(
            instruments=["Piano"],
            structure=[Section(nom="Verse", ambiance="un piano lointain")],
        )
    )
    qapp.processEvents()
    assert compositeur.note_instruments.isHidden()

    _decocher(compositeur.instruments, "Piano")
    qapp.processEvents()
    assert not compositeur.note_instruments.isHidden()
    assert "« Piano » est encore cité dans l'ambiance de : Verse." in compositeur.note_instruments.text()

    compositeur.afficher_projet(
        projet_valide(
            instruments=[],
            structure=[Section(nom="Verse", ambiance="un piano lointain")],
        )
    )
    qapp.processEvents()
    assert compositeur.note_instruments.isHidden()
    fenetre.close()
    qapp.processEvents()


_PHRASE_LIGNES = (
    "Le nombre de lignes indiqué est la cible. "
    "Une ligne peut être la réplique imposée, répétée. "
    "Quand les mots du refrain sont fixés par l'utilisateur, le refrain, ce sont ces mots."
)

_GROOT_HORS_BALISES = (
    "Père Noël, autoritaire mais bienveillant",
    "Santa asks Groot to help deliver",
    "Noël mystique, nappes celtiques",
    "cornemuse seule, un instant",
    "hard techno celtique",
)


def test_les_exemples_groot_guident_les_paroles_sans_entrer_dans_les_balises():
    for texte in _GROOT_HORS_BALISES:
        for champ in ("ambiance", "interpretation"):
            section = Section(nom="Verse", voix=["Femme"], **{champ: texte})
            assert texte not in construire_tags_section(section)
            assert texte in construire_ligne_structure([section])

    chant = Section(nom="Verse", ambiance="full duo chant")
    assert construire_tags_section(chant) == ["full duo chant"]
    assert "ambiance : full duo chant" in construire_ligne_structure([chant])
    chant_interpretation = Section(nom="Verse", interpretation="full duo chant")
    assert construire_tags_section(chant_interpretation) == ["full duo chant"]
    assert "interprétation : full duo chant" in construire_ligne_structure([chant_interpretation])

    anglais = Section(
        nom="Verse",
        ambiance="Melancholic",
        intensite="douce",
        vocal="chuchoté",
        voix=["Femme"],
        interpretation="distant horn",
    )
    assert construire_tags_section(anglais) == [
        "Female Vocal",
        "Whisper",
        "Soft",
        "Melancholic",
        "distant horn",
    ]

    systeme = messages_paroles(
        projet_valide(
            structure=[
                Section(nom="Verse", voix=["Femme"], vocal="chuchoté", intensite="douce")
            ]
        )
    )[0]["content"]
    assert "Les voix, le débit et l'intensité viennent en premier" in systeme
    assert "Traduis-les toi-même en une balise courte et audible" in systeme
    assert "les balises prévues viennent en premier" not in systeme


def test_le_nombre_de_lignes_indique_est_la_cible():
    avec = messages_paroles(
        projet_valide(structure=[Section(nom="Chorus", lignes=4)])
    )[0]["content"]
    assert _PHRASE_LIGNES in avec

    sans = messages_paroles(
        projet_valide(structure=[Section(nom="Chorus")])
    )[0]["content"]
    assert _PHRASE_LIGNES not in sans

    vocalises = messages_paroles(
        projet_valide(
            voix_sans_paroles=True,
            structure=[Section(nom="Chorus", lignes=2)],
        )
    )[0]["content"]
    assert _PHRASE_LIGNES in vocalises


def test_les_citations_ignorent_la_forme_et_lisent_l_assistant():
    assert avertir_phrases_absentes("« N’oublie  PAS ».", "[Verse]\nn'oublie pas") == []
    assert avertir_phrases_absentes(
        'Dis « dis "salut" ».',
        "[Verse]\nDIS  «  salut  »",
    ) == []
    assert avertir_phrases_absentes(
        "thème sans citation",
        "[Verse]\nau revoir",
        "Garde « bonjour la nuit ».",
    ) == [
        "La phrase citée « bonjour la nuit » n'apparaît pas telle quelle dans les paroles."
    ]
    assert avertir_phrases_absentes("« Bonjour ».", "rien", 'aussi "bonjour"') == [
        "La phrase citée « Bonjour » n'apparaît pas telle quelle dans les paroles."
    ]

    transport = FauxTransport().preparer("night, soft").preparer("[Verse]\nn'oublie pas")
    projet = projet_valide(theme="une nuit sans guillemets")
    projet.consigne_assistant = "Il faut écrire « N’oublie pas »."
    resultat = generer(projet, client_pour("OpenAI", transport))
    assert len(transport.requetes) == 2
    assert not any("telle quelle" in message for message in resultat.avertissements)

    manque = FauxTransport().preparer("night, soft").preparer("[Verse]\nau revoir")
    autre = projet_valide(theme="une nuit sans guillemets")
    autre.consigne_assistant = "Garde « bonjour la nuit »."
    resultat_manque = generer(autre, client_pour("OpenAI", manque))
    assert len(manque.requetes) == 2
    assert any(
        "bonjour la nuit" in message and "telle quelle" in message
        for message in resultat_manque.avertissements
    )


def test_la_fenetre_retient_le_dernier_message_utilisateur(qapp, tmp_path):
    from suno_prompt.ui.fenetre import FenetrePrincipale

    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=CoffreMemoire())
    fenetre.show()
    qapp.processEvents()
    assistant = fenetre.compositeur.assistant
    assistant.ajouter_utilisateur("ancienne « alpha »")
    assistant.ajouter_utilisateur("garde « bonjour la nuit »")
    assistant._messages.append(
        {"role": "assistant", "texte": "ok", "json_brut": "", "cout_usd": None}
    )
    assert fenetre._consigne_assistant() == "garde « bonjour la nuit »"
    projet = fenetre.compositeur.lire_projet()
    fenetre._poser_consigne_assistant(projet)
    assert projet.consigne_assistant == "garde « bonjour la nuit »"
    fenetre.close()
    qapp.processEvents()


def test_le_style_choisit_parmi_les_dimensions_et_decrit_la_forme():
    systeme = messages_style(projet_valide())[0]["content"]
    assert "Couvre, dans cet ordre, toutes ces dimensions" not in systeme
    assert "Ces douze dimensions sont des repères parmi lesquels tu choisis." in systeme
    assert "Garde toujours le genre, le mood, la voix, les instruments et le tempo" in systeme
    assert "12. production / mix / texture." in systeme
    assert "qualité suivie de la voix" in systeme
    assert "breathy female vocal" not in systeme
    assert "dusty piano" not in systeme

    parametres = messages_parametres("ballade", "pluie")[0]["content"]
    assert "qualité suivie de la voix" in parametres
    assert "breathy female vocal" not in parametres
    assert "dusty piano" not in parametres


def test_l_interpretation_cite_l_instrument_et_son_nom_anglais_du_catalogue():
    from suno_prompt.core.catalogues import nom_anglais_instrument

    assert nom_anglais_instrument("Cornemuse") == "bagpipes"
    assert nom_anglais_instrument("Piano") == "piano"
    assert nom_anglais_instrument("Slide guitar") == "slide guitar"
    assert sections_qui_citent(
        [Section(nom="Intro", interpretation="cornemuse seule, un instant")],
        "Cornemuse",
    ) == ["Intro"]
    assert sections_qui_citent(
        [Section(nom="Solo", interpretation="a distant slide guitar")],
        "Slide guitar",
    ) == ["Solo"]
    assert sections_qui_citent(
        [Section(nom="Solo", interpretation="bagpipes")],
        "Cornemuse",
    ) == ["Solo"]
    assert sections_qui_citent(
        [
            Section(nom="Verse", ambiance="un piano lointain"),
            Section(nom="Bridge", interpretation="le piano revient"),
        ],
        "Piano",
    ) == ["Verse", "Bridge"]


def test_retirer_un_instrument_signale_l_interpretation(qapp, tmp_path):
    from suno_prompt.ui.fenetre import FenetrePrincipale

    fenetre = FenetrePrincipale(dossier=tmp_path, coffre=CoffreMemoire())
    fenetre.show()
    qapp.processEvents()
    compositeur = fenetre.compositeur
    compositeur.afficher_projet(
        projet_valide(
            instruments=["Cornemuse"],
            structure=[
                Section(nom="Intro", interpretation="cornemuse seule, un instant")
            ],
        )
    )
    qapp.processEvents()
    assert compositeur.note_instruments.isHidden()

    _decocher(compositeur.instruments, "Cornemuse")
    qapp.processEvents()
    assert not compositeur.note_instruments.isHidden()
    assert (
        "« Cornemuse » est encore cité dans l'interprétation de : Intro."
        in compositeur.note_instruments.text()
    )
    assert "dans l'ambiance" not in compositeur.note_instruments.text()
    fenetre.close()
    qapp.processEvents()


def test_un_mot_sur_ne_compte_pas_comme_francais_dans_une_ligne_de_balises():
    assert (
        balises_contiennent_du_francais(
            "[Final Chorus] [full duo chant, Explosive]\nJe s'appelle Groot"
        )
        is False
    )
    assert contient_francais("full duo chant") is True
    assert (
        balises_contiennent_du_francais("[Couplet] [voix douce]\nbonjour la nuit")
        is True
    )
    assert (
        balises_contiennent_du_francais("[Refrain] [voix douce]\nbonjour la nuit")
        is True
    )

    transport = (
        FauxTransport()
        .preparer("euphoric hardstyle, female vocal")
        .preparer("[Final Chorus] [full duo chant, Explosive]\nJe s'appelle Groot")
    )
    resultat = generer(projet_valide(), client_pour("OpenAI", transport))
    assert len(transport.requetes) == 2
    assert resultat.paroles == (
        "[Final Chorus]\n[full duo chant, Explosive]\nJe s'appelle Groot"
    )
    assert not any("français" in note.lower() for note in resultat.avertissements)


_BALISES_SUNO = (
    "Rap",
    "Spoken Word",
    "Backing Vocals",
    "Harmonies",
    "Intense",
    "Explosive",
    "Energetic",
    "Upbeat",
    "Catchy",
    "Euphoric",
    "Hard Techno",
    "Hardstyle",
    "Sleigh Bells",
    "Fiddle",
    "Accordion",
    "Saxophone",
    "Trumpet",
    "808",
    "Sub Bass",
    "Uilleann Pipes",
    "Lo-fi",
    "Build-up",
    "Fade Out",
    "hi-hats",
    "ad-libs",
    "auto-tune",
    "k-pop",
    "909",
    "Female Vocal",
    "Mezzo-soprano",
    "Head Voice",
    "Vocal Fry",
    "Drum and bass",
    "Slide guitar",
    "Upright bass",
    "R&B",
)


def test_les_balises_suno_courantes_passent_et_les_consignes_groot_restent_dehors():
    for balise in _BALISES_SUNO:
        assert indication_anglaise_courte(balise), balise
        assert construire_tags_section(Section(nom="Verse", ambiance=balise)) == [balise]

    for texte in _GROOT_HORS_BALISES:
        assert not indication_anglaise_courte(texte), texte
        for champ in ("ambiance", "interpretation"):
            section = Section(nom="Verse", **{champ: texte})
            assert texte not in construire_tags_section(section)


def test_une_section_instrumentale_ignore_lignes_rimes_et_voix():
    section = Section(
        nom="Instrumental Break",
        lignes=8,
        rimes="AABB",
        paroles="instrumental",
        voix=["Baryton"],
        ambiance="soft pads",
    )
    ligne = construire_ligne_structure([section])
    assert "8 lignes" not in ligne
    assert "rimes" not in ligne
    assert "chanté par" not in ligne
    assert "instrumental (sans paroles)" in ligne

    propre = assainir_parametres(
        {
            "structure": [
                {
                    "nom": "Instrumental Break",
                    "lignes": 8,
                    "rimes": "AABB",
                    "paroles": "instrumental",
                }
            ]
        }
    )
    assert propre["structure"][0]["lignes"] == 0
    assert propre["structure"][0]["rimes"] == ""
    principe = (
        "Une section instrumentale est décrite par une seule balise de ce qu'on entend. "
        "Le nombre de lignes ne concerne que les sections chantées."
    )
    assert principe in messages_paroles(projet_valide())[0]["content"]


def test_un_nom_de_voix_francais_dans_une_balise_est_du_francais():
    assert balises_contiennent_du_francais("[Baryton, Old raspy baritone]") is True
    assert balises_contiennent_du_francais("[Baritone, warm rap]") is False
    ligne = construire_ligne_structure(
        [Section(nom="Verse", voix=["Baryton"], paroles="paroles")]
    )
    assert "chanté par : Baritone" in ligne
    assert "Baryton" not in ligne


def test_une_indication_se_termine_sur_un_mot():
    propre = assainir_parametres(
        {
            "structure": [
                {
                    "nom": "Verse",
                    "ambiance": "Clochettes froides, violon celtique, kick qui monte, ",
                }
            ]
        }
    )
    assert propre["structure"][0]["ambiance"] == (
        "Clochettes froides, violon celtique, kick qui monte"
    )
    for texte in (
        messages_parametres("ballade", "pluie")[0]["content"],
        messages_assistant([], projet_valide(), "bonjour")[0]["content"],
    ):
        assert "qui se termine sur un mot" in texte
        assert "coupée à la fin d'une phrase ou à une virgule" not in texte
        assert "vingtaine de mots" in texte
        assert "douzaine de mots" in texte


def test_l_interpretation_coupe_au_segment_et_finit_sur_un_mot():
    mots = (
        "alpha bravo charlie delta echo foxtrot, "
        "golf hotel india juliet kilo lima mike november"
    )
    assert len(mots.split()) == 14
    propre = assainir_parametres(
        {"structure": [{"nom": "Verse", "interpretation": mots}]}
    )
    interpretation = propre["structure"][0]["interpretation"]
    assert interpretation == "alpha bravo charlie delta echo foxtrot"
    assert interpretation.split()[-1].isalpha()


def test_le_theme_propose_ne_coupe_pas_une_citation():
    def trop_long(citation: str) -> str:
        return " ".join(["mot."] * 110) + " " + citation

    citations = (
        'Il dit "Je s\'appelle Groot et la suite depasse largement la limite prevue ici."',
        "Il dit « Je s'appelle Groot et la suite depasse largement la limite prevue ici. »",
    )
    for citation in citations:
        brut = trop_long(citation)
        assert len(brut.split()) > 80
        resultat = assainir_parametres({"theme": brut})["theme"]
        assert resultat.count('"') % 2 == 0
        assert resultat.count("«") == resultat.count("»")
        assert "Je s'appelle Groot" not in resultat


def test_un_segment_qui_nomme_un_exclu_est_retire():
    propre = assainir_parametres(
        {
            "exclude": "Cornemuse",
            "structure": [
                {
                    "nom": "Break",
                    "ambiance": "soft pads, bagpipes drone",
                    "voix_libre": "warm voice, bagpipe drone",
                    "interpretation": "Quiet Celtic break, no bagpipes",
                }
            ],
        }
    )
    section = propre["structure"][0]
    assert section["interpretation"] == "Quiet Celtic break"
    assert section["ambiance"] == "soft pads"
    assert section["voix_libre"] == "warm voice"
    assistant = messages_assistant([], projet_valide(), "bonjour")[0]["content"]
    assert "Un élément exclu se règle uniquement dans « exclude »" in assistant
    assert "décrivent seulement ce qu'on entend" in assistant


def test_un_theme_sans_phrase_complete_reste_non_vide():
    mots = ["alphabet"] * 59 + ['"suite'] + ["alphabet"] * 35
    texte = " ".join(mots)
    assert len(texte.split()) == 95
    assert "." not in texte
    assert len(texte) > 600
    resultat = assainir_parametres({"theme": texte})["theme"]
    assert resultat
    assert resultat.split()[-1][-1].isalpha()
    assert resultat.count('"') % 2 == 0
    assert resultat.count("«") == resultat.count("»")
    assert '"' not in resultat


def test_un_theme_de_81_mots_et_518_caracteres_reste_intact():
    fin = 'Consigne : "Garde cette indication telle quelle jusqu au bout."'
    theme = " ".join(["alpha"] * 42 + ["alphas"] * 29) + " " + fin
    assert len(theme.split()) == 81
    assert len(theme) == 518
    assert assainir_parametres({"theme": theme})["theme"] == theme


def test_belt_nest_pas_compte_comme_du_francais():
    assert balises_contiennent_du_francais("[Belt, Powerful Female Vocal]") is False
    assert balises_contiennent_du_francais("[Baryton]") is True


def test_la_boite_a_outils_decrit_une_seule_balise_instrumentale():
    systeme = messages_paroles(projet_valide())[0]["content"]
    assert "Boîte à outils Suno" in systeme
    assert "Sections instrumentales : une seule balise de ce qu'on entend." in systeme
    assert "elles peuvent accueillir quelques ad-libs" not in systeme
    assert "une seule balise de ce qu'on entend" in systeme.split("Boîte à outils Suno", 1)[1]


def test_un_theme_long_saisi_arrive_entier_dans_le_prompt():
    from suno_prompt.core.assistant import resumer_projet
    from suno_prompt.core.prompts import messages_titre

    mots = [f"m{index}" for index in range(400)]
    theme = "\n".join(" ".join(mots[index : index + 10]) for index in range(0, 400, 10))
    assert len(theme.split()) == 400
    assert theme.count("\n") >= 2
    projet = projet_valide(theme=theme)
    for construire in (
        messages_paroles,
        messages_style,
        messages_titre,
        messages_structure_instrumentale,
    ):
        assert theme in construire(projet)[1]["content"]
    assert theme in resumer_projet(projet)
    assert theme in messages_assistant([], projet, "propose")[0]["content"]


def test_un_refrain_cite_reste_mot_pour_mot_dans_la_proposition():
    import json

    from suno_prompt.core.assistant import lire_reponse_assistant

    refrain = "Je reste ici jusqu au matin clair"
    theme = 'Une histoire courte.\nRefrain : "' + refrain + '"'
    projet = projet_valide(theme=theme)
    brut = json.dumps(
        {
            "message": "Voici une piste.",
            "questions": [],
            "proposition": {"theme": "Une histoire courte sans les paroles."},
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(brut, "", theme)
    assert lu.proposition is not None
    assert refrain in lu.proposition["theme"]
    systeme = messages_assistant([], projet, "propose")[0]["content"]
    assert refrain in systeme
    assert "reprises telles quelles" in systeme
    assert "jamais résumés ni tronqués" in systeme
    assert "à l'endroit voulu" in messages_paroles(projet)[0]["content"]


def test_un_refrain_de_trois_lignes_revient_a_l_identique():
    import json

    from suno_prompt.core.assistant import lire_reponse_assistant

    bloc = "Refrain :\n«ligne un\nligne deux\nligne trois»"
    theme = "Une histoire.\n" + bloc
    brut = json.dumps(
        {
            "message": "Voici une piste.",
            "questions": [],
            "proposition": {"theme": "Un   résumé\ncourt.  "},
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(brut, "", theme)
    assert lu.proposition is not None
    assert bloc in lu.proposition["theme"]
    assert "Un résumé\ncourt." in lu.proposition["theme"]
    assert "Un   résumé" not in lu.proposition["theme"]


def test_une_contrainte_remplacee_ne_garde_que_la_version_actuelle():
    import json

    from suno_prompt.core.assistant import lire_reponse_assistant

    formules = (
        "Pas de alpha : beta à la place.",
        "Pas de alpha, beta à la place.",
        "sans alpha : beta a la place.",
        "remplace alpha par beta.",
        "alpha remplacé par beta.",
    )
    for formule in formules:
        propre = assainir_parametres(
            {
                "theme": "Une histoire courte. " + formule,
                "structure": [
                    {
                        "nom": "Verse",
                        "ambiance": "soft room without alpha",
                        "voix_libre": "warm voice without alpha",
                        "interpretation": "quiet phrase without alpha",
                    }
                ],
            }
        )
        assert "alpha" not in propre["theme"].casefold()
        assert "beta" in propre["theme"].casefold()
        assert "la place" not in propre["theme"].casefold()
        section = propre["structure"][0]
        assert section["ambiance"] == "soft room"
        assert section["voix_libre"] == "warm voice"
        assert section["interpretation"] == "quiet phrase"
        assert propre == assainir_parametres(propre)

    avec_retour = assainir_parametres(
        {"theme": "Une histoire courte.\nPas de alpha : beta à la place."}
    )["theme"]
    assert avec_retour == "Une histoire courte.\nbeta."

    protegee = assainir_parametres(
        {
            "theme": "Une histoire courte. Pas de alpha : alpha beta à la place.",
            "structure": [{"nom": "Verse", "voix_libre": "warm voice without alpha"}],
        }
    )
    assert protegee["theme"] == "Une histoire courte. alpha beta."
    assert protegee["structure"][0]["voix_libre"] == "warm voice"

    negatif = assainir_parametres(
        {
            "theme": "Une histoire courte. Pas de gamma.",
            "structure": [{"nom": "Verse", "voix_libre": "warm voice without gamma"}],
        }
    )
    assert negatif["theme"] == "Une histoire courte. Pas de gamma."
    assert negatif["structure"][0]["voix_libre"] == "warm voice without gamma"

    theme = "Une histoire courte. Pas de alpha : beta à la place."
    deja = json.dumps(
        {
            "message": "Voici une piste.",
            "questions": [],
            "proposition": {
                "theme": "Une histoire courte autour de beta.",
                "structure": [
                    {
                        "nom": "Verse",
                        "ambiance": "soft room without alpha",
                        "voix_libre": "warm voice without alpha",
                        "interpretation": "quiet phrase without alpha",
                    }
                ],
            },
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(deja, "", theme)
    assert lu.proposition is not None
    assert lu.proposition["theme"] == "Une histoire courte autour de beta."
    assert lu.proposition["structure"][0]["voix_libre"] == "warm voice"
    assert lu.proposition["structure"][0]["ambiance"] == "soft room"
    assert lu.proposition["structure"][0]["interpretation"] == "quiet phrase"

    cite = 'Note. "alpha reste ici". Pas de alpha : beta à la place.'
    brut = json.dumps(
        {
            "message": "Voici une piste.",
            "questions": [],
            "proposition": {"theme": cite},
        },
        ensure_ascii=False,
    )
    relu = lire_reponse_assistant(brut, "", cite)
    assert relu.proposition is not None
    propose = relu.proposition["theme"]
    assert '"alpha reste ici"' in propose
    assert propose.count("alpha") == 1
    assert "beta" in propose
    assert "à la place" not in propose
    assert '" reste ici"' not in propose

    for construire in (
        messages_assistant,
        messages_style,
        messages_paroles,
        messages_parametres,
    ):
        if construire is messages_assistant:
            systeme = construire([], projet_valide(), "bonjour")[0]["content"]
        elif construire is messages_parametres:
            systeme = construire("brief", "theme")[0]["content"]
        else:
            systeme = construire(projet_valide())[0]["content"]
        assert PRINCIPE_CONTRAINTE_REMPLACEE in systeme
    assert PRINCIPE_CONTRAINTE_REMPLACEE in messages_paroles(
        projet_valide(voix_sans_paroles=True)
    )[0]["content"]
    assert "<" not in PRINCIPE_CONTRAINTE_REMPLACEE
    assert "neon" not in PRINCIPE_CONTRAINTE_REMPLACEE.casefold()


def test_exclure_voix_chuchotee_retire_whispered():
    reste = retirer_segments_exclus(
        "whispered vocals, warm whisper, bright room",
        "Voix chuchotée",
    )
    assert "whispered" not in reste.casefold()
    assert "whisper" not in reste.casefold()
    assert "bright room" in reste
    parle = [forme.casefold() for forme in synonymes_a_citer("Voix parlée")]
    assert "spokened" not in parle
    assert "spokening" not in parle
    growl = retirer_segments_exclus("growled vocals, warm pad", "Growl")
    assert "growled" not in growl.casefold()
    assert "warm pad" in growl


def test_un_exclu_pris_dans_un_libelle_couvre_ses_mots():
    formes = [forme.casefold() for forme in synonymes_a_citer("Vocoder")]
    assert "voix robotique" in formes
    assert "robotique" in formes
    assert "voix" not in formes
    assert "voice" not in formes
    assert synonymes_a_citer("Cornemuse") == ("bagpipes", "bagpipe")
    couverts = " ".join(synonymes_a_citer("batterie")).casefold()
    assert "acoustique" not in couverts
    assert "acoustic" not in couverts

    projet = projet_valide(exclude="Vocoder")
    for construire in (messages_style, messages_paroles):
        systeme = construire(projet)[0]["content"]
        assert "Termes couverts" in systeme
        assert "Voix robotique" in systeme
        assert "robotique" in systeme

    propre = assainir_parametres(
        {
            "exclude": "Vocoder",
            "structure": [
                {
                    "nom": "Verse",
                    "ambiance": "soft pads, voix robotique pulse",
                    "voix_libre": "warm tone, robotique color",
                    "interpretation": "quiet room, vocoder wash",
                }
            ],
        }
    )
    section = propre["structure"][0]
    assert section["ambiance"] == "soft pads"
    assert section["voix_libre"] == "warm tone"
    assert section["interpretation"] == "quiet room"
    assert retirer_segments_exclus("soft pads without robotique", "Vocoder") == "soft pads"


def test_une_description_garde_le_reste_utile():
    propre = assainir_parametres(
        {
            "exclude": "Vocoder",
            "structure": [
                {
                    "nom": "Verse",
                    "ambiance": "soft pads without vocoder",
                    "voix_libre": "warm raspy baritone without vocoder",
                    "interpretation": "quiet close phrase without vocoder",
                }
            ],
        }
    )
    section = propre["structure"][0]
    assert section["ambiance"] == "soft pads"
    assert section["voix_libre"] == "warm raspy baritone"
    assert section["interpretation"] == "quiet close phrase"
    assert retirer_segments_exclus("without vocoder", "Vocoder") == ""
