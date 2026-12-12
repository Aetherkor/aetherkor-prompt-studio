"""Techniques, effets et thème clair proposés par l'assistant. Aucun appel d'IA."""

import json

from suno_prompt.core.assistant import appliquer_changements, comparer, lire_reponse_assistant
from suno_prompt.core.catalogues import aplatir, effets, techniques
from suno_prompt.core.modeles import Projet, VoixNommee
from suno_prompt.core.prompts import (
    PRINCIPE_TECHNIQUES_EFFETS,
    PRINCIPE_THEME_CLAIR,
    messages_assistant,
)
from suno_prompt.core.voix_proposition import assainir_personnages
from tests.fakes import projet_valide


def test_techniques_et_effets_s_alignent_sur_les_catalogues():
    cartes = assainir_personnages(
        [
            {
                "nom": "Lina",
                "qui": "Femme",
                "techniques": ["legato", "Legato", "hors technique"],
                "effets": ["reverb", "brume dorée"],
            }
        ]
    )
    assert len(cartes) == 1
    assert cartes[0]["techniques"] == ["Legato", "hors technique"]
    assert cartes[0]["effets"] == ["Reverb", "brume dorée"]
    assert "Legato" in aplatir(techniques())
    assert "Reverb" in aplatir(effets())


def test_une_carte_qui_n_a_que_des_techniques_est_gardee():
    cartes = assainir_personnages([{"techniques": ["staccato"]}])
    assert cartes == [
        {
            "nom": "",
            "balise": "",
            "qui": "",
            "facon": [],
            "timbres": [],
            "techniques": ["Staccato"],
            "effets": [],
        }
    ]


def test_l_apercu_signale_une_technique_hors_catalogue_et_l_applique():
    projet = Projet()
    changements = comparer(
        projet,
        {
            "personnages": [
                {
                    "nom": "Lina",
                    "qui": "Femme",
                    "techniques": ["legato", "hors technique"],
                    "effets": ["reverb"],
                }
            ]
        },
    )
    assert [changement.champ for changement in changements] == ["voix_ajoutee"]
    libelle = changements[0].libelle
    assert "Lina" in libelle
    assert "Legato" in libelle
    assert "Reverb" in libelle
    assert "hors catalogue : hors technique" in libelle
    applique = appliquer_changements(projet, changements)
    voix = applique.voix[0]
    assert voix.nom == "Lina"
    assert voix.qui == "Femme"
    assert voix.techniques == ["Legato", "hors technique"]
    assert voix.effets == ["Reverb"]


def test_une_voix_deja_la_recoit_techniques_et_effets_sans_perdre_le_reste():
    projet = Projet(
        voix=[
            VoixNommee(
                cle="Lina",
                nom="Lina",
                qui="Femme",
                facon=["Rap"],
                timbres=["Rauque"],
                techniques=["growl"],
                effets=["reverb"],
            )
        ]
    )
    changements = comparer(
        projet,
        {"personnages": [{"nom": "Lina", "techniques": ["Melisma"], "effets": ["Delay"]}]},
    )
    assert [changement.champ for changement in changements] == ["voix_modifiee"]
    assert "Melisma" in changements[0].libelle
    assert "Delay" in changements[0].libelle
    applique = appliquer_changements(projet, changements)
    voix = applique.voix[0]
    assert voix.qui == "Femme"
    assert voix.facon == ["Rap"]
    assert voix.timbres == ["Rauque"]
    assert voix.techniques == ["Melisma"]
    assert voix.effets == ["Delay"]


def test_une_liste_vide_ne_retire_pas_les_techniques_deja_posees():
    projet = Projet(
        voix=[
            VoixNommee(
                cle="Lina",
                nom="Lina",
                qui="Femme",
                techniques=["Legato"],
                effets=["Reverb"],
            )
        ]
    )
    changements = comparer(
        projet,
        {
            "personnages": [
                {"nom": "Lina", "qui": "Homme", "techniques": [], "effets": []}
            ]
        },
    )
    assert [changement.champ for changement in changements] == ["voix_modifiee"]
    assert "techniques" not in changements[0].nouveau
    assert "effets" not in changements[0].nouveau
    applique = appliquer_changements(projet, changements)
    voix = applique.voix[0]
    assert voix.qui == "Homme"
    assert voix.techniques == ["Legato"]
    assert voix.effets == ["Reverb"]


def test_la_consigne_assistant_connait_techniques_effets_et_le_theme_clair():
    systeme = messages_assistant([], projet_valide(), "une idée")[0]["content"]
    assert PRINCIPE_TECHNIQUES_EFFETS in systeme
    assert PRINCIPE_THEME_CLAIR in systeme
    assert "techniques, effets" in systeme
    assert "Choix conseillés — techniques : " in systeme
    assert "Legato" in systeme
    assert "Choix conseillés — effets : " in systeme
    assert "Reverb" in systeme
    assert "Call and response" in systeme
    assert "Vocal chorus" in systeme


def test_un_theme_corrige_reste_fidele_et_garde_la_phrase_citee():
    refrain = "bonjour la nuit"
    theme = 'une nuit d ete sur le quai.\nRefrain : "' + refrain + '"'
    projet = projet_valide(theme=theme)
    brut = json.dumps(
        {
            "message": "Je clarifie l'idée.",
            "questions": [],
            "proposition": {"theme": "Une nuit d'été sur le quai."},
        },
        ensure_ascii=False,
    )
    lu = lire_reponse_assistant(brut, "", theme)
    assert lu.proposition is not None
    assert "Une nuit d'été sur le quai." in lu.proposition["theme"]
    assert refrain in lu.proposition["theme"]

    changements = comparer(projet, {"theme": "Une nuit d'été sur le quai."})
    theme_change = next(changement for changement in changements if changement.champ == "theme")
    assert theme_change.coche is True
    assert refrain in theme_change.nouveau
    applique = appliquer_changements(projet, changements)
    assert applique.theme == theme_change.nouveau
    assert "Une nuit d'été sur le quai." in applique.theme
    assert refrain in applique.theme
