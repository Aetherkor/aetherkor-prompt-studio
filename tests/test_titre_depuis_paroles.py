"""Le titre peut reprendre les paroles. Aucun appel IA réel."""

import threading

from suno_prompt.core.estimation import appels_estimes_retouche
from suno_prompt.core.prompts import PRINCIPE_TITRE_DES_PAROLES, messages_titre
from suno_prompt.providers.generation import generer, generer_progressif, retoucher_titre
from suno_prompt.providers.transport import ReponseBrute
from suno_prompt.ui.apercu import formater_messages, texte_apercu
from tests.fakes import FauxTransport, client_pour, projet_valide

_PAROLES = "[Chorus]\nJe reste ici jusqu'au matin\n[Verse]\nla rue s'éteint"


def _titre(requetes):
    trouves = [
        requete
        for requete in requetes
        if "Tu écris un seul titre" in requete.messages[0]["content"]
    ]
    assert len(trouves) == 1
    return trouves[0]


def test_sans_paroles_le_message_est_identique():
    projet = projet_valide()
    attendu = messages_titre(projet)
    assert messages_titre(projet, "") == attendu
    assert messages_titre(projet, "", "") == attendu
    assert messages_titre(projet, "", "   ") == attendu
    assert messages_titre(projet, "plus court")[0]["content"] == attendu[0]["content"]
    assert PRINCIPE_TITRE_DES_PAROLES not in attendu[0]["content"]
    assert "Paroles :" not in attendu[1]["content"]


def test_les_paroles_entrent_dans_le_titre():
    projet = projet_valide()
    messages = messages_titre(projet, "plus court", _PAROLES)
    systeme = messages[0]["content"]
    utilisateur = messages[1]["content"]
    assert PRINCIPE_TITRE_DES_PAROLES in systeme
    assert "uniquement en Français" in systeme
    assert "2 à 6 mots" in systeme
    assert "Je reste ici jusqu'au matin" in utilisateur
    assert "Paroles :" in utilisateur
    assert "Consigne de retouche : plus court" in utilisateur
    assert utilisateur.index("Paroles :") < utilisateur.index("Consigne de retouche")


def test_instrumental_et_vocalises_ignorent_le_texte():
    instrumental = projet_valide(instrumental=True)
    assert messages_titre(instrumental, "", _PAROLES) == messages_titre(instrumental)
    vocalises = projet_valide(voix_sans_paroles=True)
    assert messages_titre(vocalises, "", "ooh ooh ooh") == messages_titre(vocalises)
    assert PRINCIPE_TITRE_DES_PAROLES not in messages_titre(vocalises)[0]["content"]


def test_la_generation_envoie_les_paroles_au_titre():
    paroles = "[Chorus]\nJe reste ici jusqu'au matin"
    transport = FauxTransport().preparer("style tags").preparer(paroles).preparer("Matin clair")
    resultat = generer(
        projet_valide(generer_titre=True),
        client_pour("OpenAI", transport),
    )
    assert resultat.titre_chanson == "Matin clair"
    titre = _titre(transport.requetes)
    assert PRINCIPE_TITRE_DES_PAROLES in titre.messages[0]["content"]
    assert resultat.paroles in titre.messages[1]["content"]


def test_un_morceau_sans_mots_garde_le_titre_du_theme():
    structure = "[Intro] [warm pads]\n[Outro] [fade]"
    transport = (
        FauxTransport()
        .preparer("instrumental, no vocals")
        .preparer(structure)
        .preparer("Nuit claire")
    )
    projet = projet_valide(instrumental=True, generer_titre=True)
    generer(projet, client_pour("OpenAI", transport))
    titre = _titre(transport.requetes)
    assert titre.messages == messages_titre(projet)
    assert structure not in titre.messages[1]["content"]

    lignes = "[Chorus]\nooh ah ooh"
    vocal = FauxTransport().preparer("wordless").preparer(lignes).preparer("Brume")
    sans_mots = projet_valide(voix_sans_paroles=True, generer_titre=True)
    generer(sans_mots, client_pour("OpenAI", vocal))
    titre_vocal = _titre(vocal.requetes)
    assert titre_vocal.messages == messages_titre(sans_mots)
    assert "ooh ah ooh" not in titre_vocal.messages[1]["content"]


def test_la_retouche_envoie_les_paroles_affichees():
    transport = FauxTransport().preparer("Matin clair")
    resultat = retoucher_titre(
        projet_valide(),
        client_pour("OpenAI", transport),
        "plus court",
        paroles=_PAROLES,
    )
    assert resultat.paroles == ""
    assert resultat.titre_chanson == "Matin clair"
    titre = _titre(transport.requetes)
    assert PRINCIPE_TITRE_DES_PAROLES in titre.messages[0]["content"]
    assert _PAROLES in titre.messages[1]["content"]


def test_le_titre_en_parallele_recoit_les_paroles():
    paroles = "[Verse]\nsummer night"
    requetes = []
    verrou = threading.Lock()

    class Transport:
        def envoyer(self, requete):
            with verrou:
                requetes.append(requete)
            contenu = requete.messages[-1]["content"]
            if "Propose un titre" in contenu:
                texte = "Nuit d'été"
            elif "Paroles à traduire" in contenu:
                texte = "bonjour"
            elif "Écris les paroles" in contenu:
                texte = paroles
            else:
                texte = "hardstyle, night"
            return ReponseBrute(
                texte=texte,
                prompt_tokens=10,
                completion_tokens=4,
                total_tokens=14,
                finish_reason="stop",
                usage_present=True,
            )

    resultat = generer_progressif(
        projet_valide(langue="Anglais", generer_titre=True),
        client_pour("OpenAI", Transport()),
        parallele=True,
    )
    assert resultat.paroles == paroles
    titre = _titre(requetes)
    assert PRINCIPE_TITRE_DES_PAROLES in titre.messages[0]["content"]
    assert paroles in titre.messages[1]["content"]


def test_estimation_et_apercu_suivent_le_meme_message():
    projet = projet_valide()
    appels = appels_estimes_retouche(
        projet,
        {"cible": "titre", "consigne": "plus court"},
        _PAROLES,
        "",
    )
    assert appels[0][0] == messages_titre(projet, "plus court", _PAROLES)
    assert texte_apercu(projet, "titre", "", _PAROLES) == formater_messages(
        messages_titre(projet, "", _PAROLES)
    )
    assert texte_apercu(projet, "titre") == formater_messages(messages_titre(projet))
