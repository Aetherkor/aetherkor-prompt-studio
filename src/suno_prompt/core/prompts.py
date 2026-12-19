"""Textes envoyés à l'IA. Repris de l'application Streamlit, sans l'appel réseau."""

from __future__ import annotations

from .catalogues import (
    aplatir,
    cible_caracteres_style,
    instruments,
    liste_langues,
    longueurs,
    max_caracteres_style,
    musique,
    structure_catalogue,
    effets,
    styles,
    techniques,
    timbres,
    voix_types,
)
from .langues import (
    consigne_paroles,
    description_langue_utilisateur,
    formule_langues_style,
    langue_de_morceau,
    langues_du_morceau,
    parties_langues,
    texte_langues,
)
from .modeles import niveau_audace
from .sortie import exclusions_du_projet, synonymes_a_citer
from .voix import categories_facon, categories_qui
from .structure import (
    construire_contexte_musical,
    construire_ligne_structure,
    construire_ligne_tags,
    caracteriser_personnages,
    consigne_forme_voix,
    deroule_des_voix,
    consigne_indications_audibles,
    contexte_du_projet,
    decrire_liste,
    decrire_tempo,
    decrire_tonalite,
    decrire_voix,
    morceau_sans_mots,
    relation_des_voix,
)
from .texte import cle_section

FORMULE_VOIX_SANS_PAROLES = "wordless vocals"
PRINCIPE_VOIX_SANS_PAROLES = (
    "La voix est un instrument mélodique. Elle chante des sons, pas des mots. "
    "Choisis des sonorités qui vont avec le morceau et avec la voix demandée."
)
PRINCIPE_BALISES_ANGLAISES = (
    "Toutes les balises entre crochets sont en anglais, "
    "quelle que soit la langue des paroles et de la saisie."
)
PRINCIPE_PHRASES_CITEES = (
    "Une phrase que l'utilisateur cite entre guillemets est reprise mot pour mot. "
    "Quand un personnage n'a qu'une réplique, chacune de ses lignes est cette réplique. "
    "Si un nombre de lignes ne peut être rempli qu'en contredisant la demande, "
    "la demande l'emporte : la réplique se répète, ou la musique prend la place."
)
PRINCIPE_THEME_CONTRAINTES = (
    "Le thème garde mot pour mot les contraintes de l'utilisateur "
    "(phrases citées, qui dit quoi, où), et le nombre de lignes de chaque section "
    "suit ces contraintes."
)
PRINCIPE_CONTRAINTE_REMPLACEE = (
    "Quand l'utilisateur remplace une contrainte, le thème proposé et les champs liés "
    "portent seulement la version actuelle. L'ancienne formulation ne reste pas à côté "
    "de la nouvelle, ni dans le thème, ni dans les descriptions de voix."
)
PRINCIPE_BALISE_AUDIBLE = (
    "Une balise décrit ce que Suno peut faire entendre (qui chante, voix, énergie, "
    "instrument, effet), en quelques mots anglais ; l'histoire de la section guide les paroles."
)
PRINCIPE_BRUITAGES = (
    "Un bruit ou une ambiance sonore devient "
    "des instruments, des rythmes et des textures que Suno sait jouer. "
    "Ce principe vaut pour le style, pour le tag de section "
    "et pour la balise de ce qu'on entend, dans tous les genres."
)
PRINCIPE_INDICATIONS_AUDIBLES = (
    "Chaque voix libre, chaque interprétation et chaque indication libre d'une voix "
    "s'entendent dans le morceau, traduites en anglais audible. "
    "L'atmosphère et l'énergie rejoignent le tag de section. "
    "La façon de chanter rejoint la balise de voix. "
    "Si l'utilisateur demande des ad-libs, elles sont écrites entre parenthèses "
    "dans les paroles de cette section. "
    "Dans une section chantée, une balise seule sur sa ligne est la balise de voix : "
    "l'ambiance reste dans le tag de section."
)
PRINCIPE_DUO = (
    "Le nom des personnages vit dans les balises ; les lignes chantées ne contiennent "
    "que ce qu'on entend."
)
PRINCIPE_STYLE_COURT = (
    "Un style efficace est court et concret : genre, mood, voix, instruments demandés, "
    "tempo, tonalité, un ou deux tags de production. Chaque tag correspond à quelque chose "
    "d'audible. Le mood vient du thème, l'histoire reste dans les paroles."
)
PRINCIPES_STYLE = (
    "- Un son signature : un élément sonore marquant, propre à ce morceau, "
    "le rend reconnaissable. Il s'accorde avec le genre, le thème et les choix "
    "de l'utilisateur.\n"
    "- La cohérence : les tags vont ensemble et restent d'accord entre eux. "
    "Les plus importants pour ce morceau viennent en premier.\n"
)
PRINCIPE_SECTION_INSTRUMENTALE = (
    "Une section instrumentale est décrite par une seule balise de ce qu'on entend. "
    "Le nombre de lignes ne concerne que les sections chantées."
)
PRINCIPE_INDICATION = "Une indication complète, qui se termine sur un mot."
PRINCIPE_EXCLUDE_CHAMPS = (
    "Un élément exclu se règle uniquement dans « exclude ». "
    "L'ambiance, la voix libre et l'interprétation décrivent seulement ce qu'on entend."
)
PRINCIPE_PAROLES_DU_THEME = (
    "Des paroles écrites par l'utilisateur dans le thème sont reprises telles quelles "
    "à l'endroit voulu (refrain, couplet), comme une phrase imposée."
)
PRINCIPE_THEME_PROPOSE = (
    "Quand un nouveau thème est proposé, les passages de paroles écrits par "
    "l'utilisateur sont repris mot pour mot ou laissés tels quels, jamais résumés ni tronqués."
)
PRINCIPE_THEME_CLAIR = (
    "Quand l'idée est écrite vite ou avec des fautes, propose « theme » : "
    "la même idée, les mêmes faits et le même sujet, dans un français clair "
    "et en quelques phrases. Une idée déjà nette peut rester sans nouvelle clé « theme ». "
    "Les phrases entre guillemets et les paroles déjà écrites dans le thème restent mot pour mot."
)
PRINCIPE_TECHNIQUES_EFFETS = (
    "Une technique ou un effet entre sur une voix quand il la rend plus juste "
    "pour ce morceau. Quelques valeurs suffisent. Une voix peut n'en avoir aucun."
)
PRINCIPE_NATURE_QUI = (
    "qui précise toujours la nature de la voix (homme, femme, enfant, un registre, "
    "ou une autre valeur de la liste qui). Le nom de la carte peut porter le rôle "
    "dans l'histoire. Si l'idée ne donne pas cette nature, pose la question ou "
    "choisis clairement un profil vocal adapté. Le chant et la voix se règlent "
    "dans les cartes de voix. La liste instruments décrit les instruments."
)


def _couple(systeme: str, utilisateur: str) -> list[dict]:
    return [
        {"role": "system", "content": systeme},
        {"role": "user", "content": utilisateur},
    ]


def regles_choix_utilisateur(structure_reglee: bool) -> str:
    """Les voix et les exclusions priment. La forme n'est figée que si elle est réglée."""
    if structure_reglee:
        forme = "- La structure, l'ordre des sections et la langue sont ceux demandés.\n"
    else:
        forme = "- La langue est celle demandée.\n"
    return (
        "Les réglages de l'utilisateur passent avant tes idées :\n"
        "- Garde les voix qu'il a choisies : tes balises les précisent, elles ne les "
        "remplacent pas. Les voix d'appui que tu ajoutes restent cohérentes avec elles.\n"
        "- Les éléments à exclure restent absents partout : paroles, ad-libs et balises.\n"
        + forme
    )

REGLES_SUNO_PAROLES = (
    "Boîte à outils Suno (c'est toi qui choisis) :\n"
    "- Ton but : que ce morceau-là sonne au mieux dans Suno, dans l'esprit de son "
    "genre. Choisis parmi ces outils ceux qui le servent. Tu peux en proposer que "
    "l'utilisateur n'a pas demandés, quand ils apportent quelque chose.\n"
    "- Balises d'interprétation : en anglais, des mots qui s'entendent. "
    "L'atmosphère et l'énergie vont dans le tag de section. "
    "La façon de chanter va dans le crochet de la voix "
    "(type, façons, timbre, technique). "
    "Un instrument mis en avant sur une section chantée rejoint l'atmosphère "
    "du tag de section.\n"
    "- Ad-libs et voix d'appui : de courtes interventions entre parenthèses, sur "
    "leur propre ligne ou en fin de ligne chantée (écho d'un mot, souffle, harmonie, "
    "onomatopée), dans la langue des paroles.\n"
    "- Questions-réponses : une voix lance une phrase, une autre lui répond entre "
    "parenthèses.\n"
    "- Nuances et progression : fais vivre l'énergie d'une section à l'autre, à la "
    "manière du genre (retenue, montée, contraste, dépouillement, explosion).\n"
    "- Sections instrumentales : une seule balise de ce qu'on entend.\n"
    "- Une idée bien placée vaut mieux que beaucoup d'effets : chaque outil a une "
    "raison d'être dans ce morceau.\n"
    "Format à respecter :\n"
    "- Le tag de section porte le nom de la section et son ambiance. "
    "L'ambiance se traduit en mots anglais courts qui s'entendent dans la musique, "
    "autant que cette ambiance en demande, sans remplissage. "
    "Sans ambiance, le tag est le nom seul.\n"
    "- Chaque réplique, la première comprise, commence par une balise de voix "
    "sur sa propre ligne : nom du personnage s'il existe, type, façons, timbres "
    "et techniques, en anglais, dans un seul crochet. "
    "Une seule voix a aussi cette balise en tête de chaque section chantée. "
    "Les lignes qui suivent une balise de voix sont chantées.\n"
    "- Une interprétation, une fois traduite en anglais audible, reste dans le morceau. "
    "Si elle décrit l'atmosphère ou l'énergie, elle rejoint le tag de section. "
    "Si elle décrit la façon de chanter, elle rejoint la balise de voix.\n"
    "- Une balise contient quelques mots anglais séparés par des virgules, sans nom "
    "d'artiste.\n"
    "- Écris le refrain en entier à chaque Chorus, avec les mêmes mots ; le Final "
    "Chorus peut l'enrichir. Suno ne comprend pas les raccourcis comme "
    "« (même refrain) », « (x2) » ou « Repeat » : écris toujours le texte complet.\n"
    "Mise en page, décrite sans signe inférieur ni supérieur : "
    "la ligne du tag de section commence par le nom de section entre crochets. "
    "L'ambiance, s'il y en a, s'écrit dans le même crochet, après les deux-points. "
    "La balise de voix ouvre la ligne suivante, un seul crochet. "
    "Une ligne vide sépare deux sections et deux changements de voix. "
    "La première ligne chantée suit sa balise de voix sans ligne vide. "
    "Une ad-lib se place entre parenthèses, en fin de ligne chantée ou sur sa propre ligne. "
    "Une section instrumentale a le tag de section avec son ambiance, "
    "puis une balise de ce qu'on entend, sans balise de voix.\n"
    "- N'écris aucun passage entre chevrons. "
    "Ces marques appartiennent aux consignes et ne font jamais partie de la réponse.\n"
)

REGLE_CHEVRONS = (
    "- N'écris aucun passage entre chevrons. "
    "Ces marques appartiennent aux consignes et ne font jamais partie de la réponse.\n"
)

PRINCIPE_IMAGES = (
    "- Les images, les métaphores et le vocabulaire sont propres à ce morceau : "
    "ils viennent de son thème, de son genre et de son ambiance. "
    "Évite les images toutes faites qui iraient aussi bien dans n'importe quelle "
    "autre chanson.\n"
)

PRINCIPES_PAROLIER = (
    "- Avant d'écrire, l'IA fixe en interne une intention : l'idée centrale, "
    "l'émotion, et le point de vue (qui parle, à qui). "
    "Cette intention guide les paroles et reste hors du résultat.\n"
    "- Chaque section apporte du neuf : les couplets font avancer l'histoire, "
    "le refrain porte le cœur du message, le pont change le regard.\n"
    "- Des images concrètes et des détails sensoriels donnent corps à l'idée.\n"
    "- Des lignes chantables : dans une même section, des lignes "
    "de longueur régulière, des rimes ou des sonorités qui reviennent, "
    "un rythme adapté à l'énergie et au tempo du morceau.\n"
    "- Le refrain repose sur une phrase courte et mémorable, assez forte "
    "pour pouvoir donner son titre au morceau.\n"
)

PRINCIPES_ARRANGEUR = (
    "- Avant de poser les sections, pense le voyage du morceau : "
    "le départ, la montée, le sommet et la fin. "
    "L'intensité varie d'une section à l'autre au lieu de rester plate.\n"
    "- Chaque section a un rôle : l'intro accroche, le couplet installe, "
    "la montée crée l'attente, le refrain ou le drop libère, "
    "le pont ou le break apporte un contraste, l'outro referme.\n"
    "- Le morceau a du contraste et au moins un moment qui surprend : "
    "un passage plus calme avant le sommet, un break, "
    "ou un dernier refrain ou drop plus grand que les autres.\n"
    "- Le premier moment fort arrive assez tôt pour retenir l'auditeur, "
    "au moment qui convient au genre.\n"
    "- Les ambiances des sections forment une progression liée au thème, "
    "pas des descriptions isolées.\n"
)

PRINCIPES_VOCALISES = (
    "- Un motif mélodique, une suite de sons reconnaissable, revient comme un refrain "
    "et se transforme un peu au fil du morceau.\n"
    "- Les syllabes sont choisies pour leur couleur : douces et ouvertes "
    "pour les passages calmes, plus percutantes pour les passages intenses, "
    "toujours en accord avec l'ambiance de la section.\n"
)

RAPPEL_IMAGES = (
    "- Choisis des images et un vocabulaire propres à ce morceau, tirés de son "
    "thème, de son genre et de son ambiance.\n"
)

RAPPEL_IMAGES_TITRE = (
    "- Le titre s'appuie sur le thème de ce morceau, sans image toute faite "
    "qui irait à n'importe quelle chanson.\n"
)

PRINCIPE_TITRE_DES_PAROLES = (
    "- Le titre vient de la phrase du refrain ou de l'image la plus forte du texte. "
    "Il peut reprendre ces mots tels quels ou les condenser. "
    "Il reste dans la ou les langues retenues pour le titre.\n"
)


def _afficher_exclusions(exclude: str) -> str:
    return ", ".join(part.strip() for part in (exclude or "").splitlines() if part.strip())


def regle_exclusion(exclude: str) -> str:
    """Le terme exclu, ses synonymes et ses traductions, partout."""
    texte = _afficher_exclusions(exclude)
    if not texte:
        return ""
    elargis = synonymes_a_citer(exclude or "")
    precisions = ""
    if elargis:
        precisions = " Termes couverts : " + ", ".join(elargis) + "."
    return (
        "- Évite et exclus précisément les éléments suivants : "
        + texte
        + ". Le terme, ses synonymes et ses traductions restent absents partout "
        "(style, balises, paroles et titre), dans toutes les langues."
        + precisions
        + "\n"
    )

PHRASES_AUDACE = {
    "paroles": {
        "sobre": "Niveau d'audace : sobre. Reste dépouillé, bien plus simple "
                 "qu'un niveau équilibré : forme simple, peu d'ad-libs, peu de "
                 "balises d'effet. N'ajoute un outil que s'il est nécessaire "
                 "au morceau.\n",
        "équilibrée": "Niveau d'audace : équilibrée. Suis les réglages et ajoute "
                      "quelques idées personnelles (une balise, un ad-lib, une nuance) "
                      "là où elles enrichissent vraiment le morceau.\n",
        "inventive": "Niveau d'audace : inventive. Les réglages restent la base, mais "
                     "ose des idées marquantes et inattendues (contrastes, voix d'appui, "
                     "questions-réponses, ruptures), tant que le morceau reste cohérent "
                     "avec son genre.\n",
    },
    "style": {
        "sobre": "- Niveau d'audace : sobre. Reste dépouillé : peu de tags, "
                 "seulement ceux qui définissent le morceau. Pas de détail "
                 "d'effet en plus.\n",
        "équilibrée": "- Niveau d'audace : équilibrée. Reste fidèle au genre, avec "
                      "un ou deux détails sonores originaux.\n",
        "inventive": "- Niveau d'audace : inventive. Ose des textures, des fusions et "
                     "des détails sonores inattendus, en gardant le genre principal.\n",
    },
    "assistant": {
        "sobre": "Niveau d'audace : sobre. Propose une forme simple et des "
                 "réglages dépouillés : peu de sections, peu de voix, peu "
                 "d'instruments au-delà du nécessaire.\n",
        "équilibrée": "Niveau d'audace : équilibrée. Propose des réglages fidèles au "
                      "genre, avec une ou deux idées personnelles.\n",
        "inventive": "Niveau d'audace : inventive. Propose volontiers des idées "
                     "originales (structure, voix, instruments, contrastes) et "
                     "explique chacune en une phrase.\n",
    },
}
PHRASES_AUDACE["parametres"] = PHRASES_AUDACE["assistant"]


def phrase_audace_niveau(niveau: str, cible: str) -> str:
    return PHRASES_AUDACE[cible][niveau_audace(niveau)]


def phrase_audace(projet, cible: str) -> str:
    return phrase_audace_niveau(getattr(projet, "audace", ""), cible)


_CIBLE_LIGNES = (
    "Le nombre de lignes indiqué est la cible. "
    "Une ligne peut être la réplique imposée, répétée. "
    "Quand les mots du refrain sont fixés par l'utilisateur, le refrain, ce sont ces mots. "
)


def _cible_lignes(structure) -> str:
    """La priorité n'est écrite que lorsqu'un nombre de lignes est indiqué."""
    if any(int(getattr(section, "lignes", 0) or 0) > 0 for section in structure or []):
        return _CIBLE_LIGNES
    return ""


def _messages_vocalises(projet, style_prompt: str = "") -> list[dict]:
    """Lignes vocales sans mots. Même mise en page que des lignes chantées."""
    structure_reglee = bool(projet.structure)
    ligne_structure = construire_ligne_structure(
        projet.structure, voix_sans_paroles=True, projet=projet
    )
    ligne_tags = construire_ligne_tags(projet.structure)
    if structure_reglee:
        regle_structure = (
            "- Respecte exactement cet ordre et ces noms de sections. "
            "Recopie chaque tag tel quel, en anglais, entre crochets, seul au début "
            "de sa ligne. N'écris jamais une traduction du tag.\n"
            "- Les précisions entre parenthèses sont des contraintes. "
            "Si un nombre de lignes est indiqué, écris exactement ce nombre de lignes "
            "vocales. "
            + _cible_lignes(projet.structure)
            + "Ces précisions ne sont pas recopiées dans la réponse.\n"
            "Sections : " + ligne_structure + ".\n"
        )
    else:
        regle_structure = (
            "- Propose une forme adaptée au genre. Les tags de section sont en anglais, "
            "entre crochets, seuls au début de leur ligne.\n"
            + PRINCIPES_ARRANGEUR
        )
    if ligne_tags:
        regle_tags = (
            "- Pour chaque section qui a des balises prévues, le tag de section "
            "porte son ambiance, et la balise de voix est sur la ligne suivante, "
            "dans un seul crochet, en anglais, dans l'ordre donné. "
            "Les lignes vocales commencent ensuite. "
            "La liste sépare ces deux balises par une barre : dans le morceau, "
            "la barre disparaît et la voix passe à la ligne.\n"
            "Balises prévues : " + ligne_tags + ".\n"
            "- Les voix, le débit et l'intensité viennent en premier : ce sont les "
            "choix de l'utilisateur. L'intensité et l'ambiance vont dans le tag "
            "de section. La voix et le débit vont dans la balise de voix. "
            "L'ambiance et l'interprétation entre parenthèses guident les lignes. "
            "Traduis-les en mots anglais courts qui s'entendent, autant que "
            "l'indication en demande, sans remplissage. "
            "Une interprétation traduite reste : l'atmosphère et l'énergie "
            "rejoignent le tag de section, la façon de chanter rejoint la balise de voix.\n"
        )
    else:
        regle_tags = (
            "- Place la balise de voix sur sa propre ligne, juste sous le tag "
            "de section. Les lignes suivantes sont des lignes vocales. "
            "Les noms de voix s'écrivent en anglais.\n"
        )
    forme = consigne_forme_voix(projet)
    if forme:
        regle_tags += forme
    exclude = exclusions_du_projet(projet)
    systeme = (
        "Tu écris les lignes vocales d'un morceau pour l'application Suno. "
        "Il y a une voix, elle chante, et elle ne dit pas de mots.\n"
        "Règles à respecter :\n"
        f"- {PRINCIPE_PHRASES_CITEES}\n"
        f"- {PRINCIPE_PAROLES_DU_THEME}\n"
        f"- {PRINCIPE_CONTRAINTE_REMPLACEE}\n"
        f"- {PRINCIPE_BALISE_AUDIBLE}\n"
        f"- {PRINCIPE_DUO}\n"
        f"- {PRINCIPE_VOIX_SANS_PAROLES}\n"
        "- Chaque ligne vocale a la même mise en page qu'une ligne chantée : "
        "des syllabes et des sons, placés sur la mélodie.\n"
        + PRINCIPES_VOCALISES
        + regle_structure
        + regle_tags
        + regle_exclusion(exclude)
        + regles_choix_utilisateur(structure_reglee)
        + phrase_audace(projet, "paroles")
        + "- Reprends le refrain avec les mêmes sons à chaque Chorus.\n"
        + REGLE_CHEVRONS
        + f"- {PRINCIPE_BALISES_ANGLAISES}\n"
        +         "Mise en page, décrite sans signe inférieur ni supérieur : "
        "la ligne du tag de section commence par le nom de section entre crochets, "
        "l'ambiance après les deux-points s'il y en a. "
        "La balise de voix ouvre la ligne suivante. "
        "Une ligne vide sépare deux sections et deux changements de voix. "
        "La première ligne vocale suit sa balise de voix sans ligne vide.\n"
        "- La réponse commence par le premier tag [Section]. "
        "Pas de titre, pas de préambule, pas de numérotation, pas de guillemets, "
        "pas de bloc Markdown."
    )
    utilisateur = (
        f"Thème : {projet.theme}\n"
        f"Style musical : {projet.style_musical()}\n"
        + (f"Univers sonore : {style_prompt}\n" if style_prompt else "")
        + (f"Éléments à exclure : {_afficher_exclusions(exclude)}\n" if exclude else "")
        + "\nÉcris les lignes vocales complètes. Commence par le premier tag de section."
    )
    return _couple(systeme, utilisateur)


def messages_paroles(projet, style_prompt: str = "") -> list[dict]:
    if morceau_sans_mots(projet):
        return _messages_vocalises(projet, style_prompt)
    structure_reglee = bool(projet.structure)
    ligne_structure = construire_ligne_structure(projet.structure, projet=projet)
    ligne_tags = construire_ligne_tags(projet.structure)
    if structure_reglee:
        regle_structure = (
            "- Respecte exactement cet ordre et ces noms de sections. "
            "Recopie chaque tag tel quel, en anglais, entre crochets, seul au début "
            "de sa ligne. N'écris jamais une traduction du tag.\n"
            "- Les précisions entre parenthèses sont des contraintes "
            "(nombre de lignes, schéma de rimes, ambiance, interprétation, intensité, débit, voix). "
            "Si un nombre de lignes est indiqué, écris exactement ce nombre de lignes "
            "chantées. "
            + _cible_lignes(projet.structure)
            + "Ces précisions entre parenthèses sont pour toi : la chanson ne les "
            "reprend pas. Dans la chanson, les parenthèses servent aux ad-libs et aux voix "
            "d'appui (voir « Boîte à outils Suno »).\n"
            "Sections : " + ligne_structure + ".\n"
        )
    else:
        regle_structure = (
            "- Propose une forme adaptée au genre. Les tags de section sont en anglais, "
            "entre crochets, seuls au début de leur ligne. Selon le genre, cette forme "
            "peut inclure des sections comme Build-up, Drop, Break ou Post-chorus.\n"
            + PRINCIPES_ARRANGEUR
        )
    regle_instrumental = (
        "- Certaines sections peuvent être marquées « instrumental (sans "
        "paroles) ». "
        + PRINCIPE_SECTION_INSTRUMENTALE
        + " N'écris aucune parole : le tag de la section "
        "est suivi de cette balise "
        "(instrument et nuance, en anglais, entre crochets). "
        + PRINCIPE_BRUITAGES
        + "\n"
        "- Les sections marquées « avec paroles » doivent impérativement "
        "contenir des paroles chantées.\n"
    )
    if any(section.paroles == "vocalises" for section in projet.structure):
        regle_instrumental += (
            "- Les sections marquées « voix sans paroles » : "
            f"{PRINCIPE_VOIX_SANS_PAROLES} "
            "Écris des lignes de syllabes et de sons, avec la même mise en page "
            "que des lignes chantées. Les voix réglées restent dans les balises.\n"
            "- Les autres sections gardent des mots chantés.\n"
        )
    if ligne_tags:
        regle_tags = (
            "- Pour chaque section qui a des balises prévues, le tag de section "
            "porte son ambiance, et la balise de voix est sur la ligne suivante, "
            "dans un seul crochet. Les paroles commencent ensuite.\n"
            "- La liste sépare le tag de section et la balise de voix par une barre. "
            "Dans la chanson, la barre disparaît : la balise de voix passe à la ligne. "
            "Traduis une indication libre en mots anglais qui s'entendent.\n"
            "Balises prévues : " + ligne_tags + ".\n"
            "- Les voix, le débit et l'intensité viennent en premier, dans l'ordre donné : "
            "ce sont les choix de l'utilisateur. L'intensité et l'ambiance vont dans "
            "le tag de section. La voix, le débit, les timbres et les techniques "
            "vont dans la balise de voix. L'ambiance et l'interprétation entre "
            "parenthèses guident les paroles. "
            "Traduis-les toi-même en une balise courte et audible, en anglais, "
            "avec autant de mots que l'indication en demande, sans remplissage. "
            "Chaque mot doit s'entendre dans la musique. "
            "Une interprétation traduite ne disparaît pas : l'atmosphère et l'énergie "
            "rejoignent le tag de section, la façon de chanter rejoint la balise de voix. "
            "Tu peux ajouter une balise d'interprétation quand elle sert la section, "
            "en restant cohérent avec les voix, le débit et l'intensité. "
            "Une section instrumentale reçoit le tag de section avec son ambiance, "
            "puis une balise de ce qu'on entend, sans balise de voix "
            "(instrument et nuance, en anglais, entre crochets).\n"
            "- N'écris pas le nom français de la voix : la balise anglaise prévue suffit.\n"
            "Mise en page de la sortie, décrite sans signe inférieur ni supérieur : "
            "une ligne de tag de section, l'ambiance après les deux-points s'il y en a, "
            "puis la balise de voix sur la ligne suivante, puis les lignes chantées, "
            "sans ligne vide entre la balise de voix et la première. "
            "Une ligne vide sépare deux sections et deux changements de voix.\n"
        )
    else:
        regle_tags = (
            "- Place la balise de voix sur sa propre ligne, juste sous le tag de section. "
            "Les lignes suivantes sont chantées. "
            "Les noms de voix s'écrivent en anglais.\n"
        )
    forme = consigne_forme_voix(projet)
    if forme:
        interdit = (
            "- N'écris pas le nom français de la voix : la balise anglaise prévue suffit.\n"
        )
        if interdit in regle_tags:
            regle_tags = regle_tags.replace(interdit, forme, 1)
        else:
            regle_tags += forme

    duree = (musique()["longueurs"].get(projet.longueur) or {}).get("duree", "")
    if structure_reglee:
        if projet.longueur == "Courte":
            densite = "Écris peu de lignes dans les sections déjà prévues."
        elif projet.longueur == "Longue":
            densite = "Développe les sections déjà prévues."
        else:
            densite = "Garde une densité moyenne dans les sections déjà prévues."
        regle_longueur = (
            f"- Durée visée : {duree or 'celle du format choisi'}. {densite} "
            "N'ajoute, ne retire et ne fusionne aucune section de la liste.\n"
        )
    else:
        if projet.longueur == "Courte":
            densite = "Propose peu de sections et peu de lignes."
        elif projet.longueur == "Longue":
            densite = "La forme peut être plus développée."
        else:
            densite = "Garde une forme de longueur moyenne."
        regle_longueur = f"- Durée visée : {duree or 'celle du format choisi'}. {densite}\n"

    contexte = contexte_du_projet(projet)
    if contexte:
        regle_contexte = (
            "- Contexte musical de la chanson : " + contexte + ".\n"
            "- Adapte le choix des mots, la prosodie et l'ambiance des paroles "
            "à ce contexte (voix, instruments, tempo, tonalité).\n"
        )
    else:
        regle_contexte = ""

    if style_prompt:
        regle_style_prompt = (
            "- Univers sonore de référence : « " + style_prompt + " ».\n"
            "- Adapte le vocabulaire, les images et le rythme des phrases à cet univers.\n"
            "- N'écris jamais ces tags de style dans les lignes chantées : "
            f"{consigne_paroles(projet)} Les tags entre crochets restent en anglais.\n"
        )
        if not ligne_tags:
            regle_style_prompt += (
                "- Tu peux ajouter une balise cohérente avec cet univers "
                "(nuance ou instrument, en anglais, entre crochets) : "
                "l'atmosphère dans le tag de section, la façon de chanter "
                "dans la balise de voix.\n"
            )
    else:
        regle_style_prompt = ""

    exclude = exclusions_du_projet(projet)
    regle_exclure = regle_exclusion(exclude)

    systeme = (
        "Tu es un parolier expert pour l'application Suno. Écris "
        "des paroles de chanson complètes, naturelles "
        "et chantables.\n"
        "Règles à respecter :\n"
        + f"- {PRINCIPE_PHRASES_CITEES}\n"
        + f"- {PRINCIPE_PAROLES_DU_THEME}\n"
        + f"- {PRINCIPE_CONTRAINTE_REMPLACEE}\n"
        + f"- {PRINCIPE_BALISE_AUDIBLE}\n"
        + f"- {PRINCIPE_DUO}\n"
        + PRINCIPE_IMAGES
        + PRINCIPES_PAROLIER
        + regle_structure
        + regle_instrumental
        + regle_tags
        + consigne_indications_audibles(projet)
        + f"- {PRINCIPE_INDICATIONS_AUDIBLES}\n"
        + f"- {PRINCIPE_BRUITAGES}\n"
        + regle_longueur
        + regle_contexte
        + regle_style_prompt
        + regle_exclure
        + regles_choix_utilisateur(structure_reglee)
        + REGLES_SUNO_PAROLES
        + phrase_audace(projet, "paroles")
        + "- Le refrain (Chorus) doit être accrocheur, concret et facile à retenir.\n"
        "- Reprends le refrain avec les mêmes mots à chaque Chorus, "
        "sauf si une section demande explicitement une variante.\n"
        "- Adapte le ton au style musical demandé.\n"
        f"- {consigne_paroles(projet)}\n"
        f"- {PRINCIPE_BALISES_ANGLAISES}\n"
        "- La réponse commence par le premier tag [Section]. "
        "Pas de titre, pas de préambule, pas de numérotation, pas de guillemets, "
        "pas de bloc Markdown. Uniquement les paroles et leurs tags."
    )
    utilisateur = (
        f"Thème : {projet.theme}\n"
        f"Style musical : {projet.style_musical()}\n"
        f"Langue des paroles : {description_langue_utilisateur(projet)}\n"
        + (f"Éléments à exclure : {_afficher_exclusions(exclude)}\n" if exclude else "")
        + "\nÉcris les paroles complètes. Commence par le premier tag de section."
    )
    return _couple(systeme, utilisateur)


def messages_structure_instrumentale(projet, style_prompt: str = "") -> list[dict]:
    """Structure balisée d'un morceau sans chant. Pas de ligne chantée."""
    ligne_structure = construire_ligne_structure(projet.structure)
    structure_reglee = bool(projet.structure)
    if structure_reglee:
        regle_forme = (
            "- Respecte exactement cet ordre et ces noms de sections. "
            "Recopie chaque tag tel quel, en anglais, entre crochets, seul au début "
            "de sa ligne. N'ajoute, ne retire et ne fusionne aucune section.\n"
            "Sections : " + ligne_structure + ".\n"
        )
    else:
        regle_forme = (
            "- Propose une forme adaptée au genre, avec des tags de sections "
            "anglais, de préférence pris dans le catalogue de l'application. "
            "Chaque section a un caractère clair. Un morceau long peut en avoir "
            "beaucoup si chacune se distingue.\n"
            + PRINCIPES_ARRANGEUR
        )
    exclude = exclusions_du_projet(projet)
    regle_exclure = regle_exclusion(exclude)
    systeme = (
        "Tu écris la structure d'un morceau instrumental pour l'application Suno. "
        "Il n'y a pas de chant : tu décris ce qu'on entend, section par section.\n"
        "Règles à respecter :\n"
        + f"- {PRINCIPE_BALISE_AUDIBLE}\n"
        + f"- {PRINCIPE_DUO}\n"
        + regle_forme
        + (regles_choix_utilisateur(True) if structure_reglee else "")
        + "- Chaque section commence par son tag, avec son ambiance s'il y en a, "
        "puis une seule balise de ce qu'on entend, en anglais, sur la ligne suivante. "
        "Pas de balise de voix. "
        + PRINCIPE_SECTION_INSTRUMENTALE
        + " "
        + PRINCIPE_BRUITAGES
        + " Aucune ligne chantée, aucune onomatopée chantée.\n"
        "- Les tags de sections sont en anglais, entre crochets, jamais en français.\n"
        "- Ton but : que ce morceau-là sonne au mieux dans Suno, dans l'esprit "
        "de son genre. Fais vivre l'énergie d'une section à l'autre. Décris "
        "précisément ce qu'on entend.\n"
        + phrase_audace(projet, "paroles")
        + regle_exclure
        + REGLE_CHEVRONS
        + f"- {PRINCIPE_BALISES_ANGLAISES}\n"
        + "Format à respecter :\n"
        "- Uniquement des balises entre crochets.\n"
        "Mise en page, décrite sans signe inférieur ni supérieur : "
        "le tag de section entre crochets, l'ambiance après les deux-points "
        "s'il y en a, puis une balise entre crochets "
        "avec l'instrument et la nuance.\n"
        "- La réponse commence par le premier tag [Section]. "
        "Pas de titre, pas de préambule, pas de numérotation, pas de guillemets, "
        "pas de bloc Markdown."
    )
    utilisateur = (
        f"Thème : {projet.theme}\n"
        f"Style musical : {projet.style_musical()}\n"
        + (f"Univers sonore : {style_prompt}\n" if style_prompt else "")
        + (f"Éléments à exclure : {_afficher_exclusions(exclude)}\n" if exclude else "")
        + "\nÉcris la structure instrumentale complète. Commence par le premier "
        "tag de section. Aucune ligne chantée."
    )
    return _couple(systeme, utilisateur)


def messages_traduction(paroles: str) -> list[dict]:
    systeme = (
        "Tu es un traducteur expert. Traduis les paroles de chanson en français chantable.\n"
        "Règles à respecter :\n"
        "- Recopie à l'identique chaque balise entre crochets "
        "(tag de section, voix, nuance) et leur ordre. "
        "Ne traduis rien à l'intérieur des crochets.\n"
        "- Les ad-libs entre parenthèses se traduisent quand ce sont des mots ; les "
        "onomatopées restent telles quelles, avec leurs parenthèses.\n"
        + REGLE_CHEVRONS
        + "- Garde le même nombre de lignes chantées dans chaque section.\n"
        "- Si la source commence par [, la traduction commence par [.\n"
        "- Langage naturel, chantable, fidèle au sens et aux images.\n"
        "- Laisse tels quels les passages déjà en français.\n"
        "- Pas de titre, pas de « Traduction : », pas de note, pas de Markdown. "
        "Écris uniquement la traduction."
    )
    return _couple(systeme, f"Paroles à traduire :\n\n{paroles}")


def messages_style(projet, consigne: str = "") -> list[dict]:
    limite = max_caracteres_style()
    instruments_desc = decrire_liste(projet.instruments)
    tempo = decrire_tempo(
        projet.tempo_bpm,
        projet.tempo_min,
        projet.tempo_max,
        projet.utiliser_fourchette_tempo,
    )
    contexte = contexte_du_projet(projet)
    exclude = exclusions_du_projet(projet)
    voix = ""
    if not projet.instrumental:
        voix = decrire_voix(projet.voix_types, projet.voix_timbres)
    sans_mots = morceau_sans_mots(projet)
    formule_langues = formule_langues_style(projet)
    contexte_musical = construire_contexte_musical(
        "",
        instruments_desc,
        tempo,
        decrire_tonalite(projet.tonalite, projet.tonalite_libre, projet.mode_musical),
        projet.signature_rythmique,
    )

    contenu = f"Thème : {projet.theme}\nStyle musical demandé : {projet.style_musical()}\n"
    if instruments_desc and f"instruments : {instruments_desc}" not in contexte_musical:
        contenu += f"Instruments demandés : {instruments_desc}\n"
    if tempo and f"tempo : {tempo}" not in contexte_musical:
        contenu += f"Tempo demandé : {tempo}\n"
    if contexte_musical:
        contenu += f"Contexte musical : {contexte_musical}\n"
    if exclude:
        contenu += f"Éléments à exclure : {_afficher_exclusions(exclude)}\n"
    if projet.references_artistes:
        contenu += "Références d'artistes : inclus des références analogues.\n"
    if projet.instrumental:
        contenu += (
            "Mode instrumental : musique sans paroles et sans chant. "
            "Inclus obligatoirement « instrumental, no vocals ».\n"
        )
    elif sans_mots:
        if voix:
            contenu += f"Voix demandée : {voix}\n"
        contenu += (
            "Voix sans paroles : la voix demandée chante des sons, pas des mots. "
            f"Inclus obligatoirement « {FORMULE_VOIX_SANS_PAROLES} ».\n"
        )
    elif voix:
        contenu += f"Voix demandée : {voix}\n"
    deroule = ""
    if not projet.instrumental:
        personnages = caracteriser_personnages(projet)
        if personnages:
            contenu += f"{personnages}.\n"
        relation = relation_des_voix(projet)
        if relation:
            contenu += f"Relation des voix : {relation}.\n"
        deroule = deroule_des_voix(projet)
        if deroule:
            contenu += (
                f"Déroulé des voix : {deroule}.\n"
                "Recopie ce déroulé tel quel dans le prompt de style.\n"
            )
    else:
        relation = ""
    if str(consigne or "").strip():
        contenu += f"Consigne de retouche : {str(consigne).strip()}\n"
    if formule_langues:
        contenu += (
            f"Langues du morceau : inclus exactement « {formule_langues} ». "
            "Cette formule compte dans la limite de caractères.\n"
        )
    contenu += (
        "\nRédige le prompt de style Suno sur une seule ligne de tags. "
        "Pas de préambule. "
        "Ce prompt de style est en anglais, quelle que soit la langue des paroles "
        "et de la saisie. "
        + PRINCIPE_BALISES_ANGLAISES
    )

    if projet.instrumental:
        regle_voix = (
            "- Musique instrumentale uniquement : aucun chant, aucune voix. "
            "La dimension voix est exactement « instrumental, no vocals », "
            "sans timbre de chanteur.\n"
        )
    elif sans_mots:
        regle_voix = (
            "- Il y a une voix, du type demandé, qui chante sans paroles. "
            f"{PRINCIPE_VOIX_SANS_PAROLES} "
            f"La dimension voix contient exactement « {FORMULE_VOIX_SANS_PAROLES} », "
            "avec le type de voix demandé.\n"
        )
    else:
        regle_voix = (
            "- Respecte précisément la voix demandée par l'utilisateur "
            "(genre vocal et timbre/caractère). "
            "S'il n'en demande pas, choisis un timbre cohérent avec le genre.\n"
        )
    if len(getattr(projet, "voix", None) or []) > 1 and not projet.instrumental:
        regle_voix += (
            "- Quand plusieurs voix chantent, nomme chacune avec son type, "
            "sa façon et son timbre, pour que Suno les sépare.\n"
        )
    if deroule:
        regle_relation = (
            "- Reprends le déroulé des voix tel quel : "
            "ce sont les tags de qui chante dans chaque partie. "
            "Chaque partie garde le mode réglé. "
            "Ce n'est pas un genre.\n"
        )
    elif relation:
        regle_relation = (
            "- À partir des voix déclarées et des répliques, nomme leur relation "
            "en un ou deux tags anglais : ensemble, contraste, questions-réponses ou alternance. "
            "Ce n'est pas un genre.\n"
        )
    else:
        regle_relation = ""
    regle_tempo = (
        "- Respecte précisément le tempo demandé par l'utilisateur "
        "(BPM ou fourchette de BPM).\n"
        if tempo
        else ""
    )
    regle_contexte = (
        "- Intègre la tonalité et la signature rythmique demandées "
        "(ex. « C minor », « 4/4 »).\n"
        if contexte
        else ""
    )
    if projet.references_artistes:
        regle_references = (
            "- Décris en quelques tags les traits sonores d'artistes analogues "
            "(énergie, grain, époque du son, façon de chanter, instruments typiques) "
            "sans jamais écrire leur nom.\n"
        )
    else:
        regle_references = (
            "- N'inclus aucune référence à des artistes, groupes ou marques.\n"
        )
    regle_exclure = regle_exclusion(exclude)
    noms = [section.nom for section in projet.structure]
    a_des_drops = any(nom.startswith(("Drop", "Build-up")) for nom in noms)
    regle_dynamique = (
        "- La structure contient des montées et des drops : un ou deux tags peuvent "
        "les annoncer.\n"
        if a_des_drops
        else ""
    )
    if projet.instrumental:
        formules_voix = "« instrumental, no vocals », "
    elif sans_mots:
        formules_voix = f"« {FORMULE_VOIX_SANS_PAROLES} », "
    else:
        formules_voix = ""
    if formule_langues:
        formules_voix += f"« {formule_langues} », "
    if deroule:
        if "call-and-response" in deroule:
            formules_voix += "« call-and-response », "
        formules_voix += f"« {deroule} », "

    bas, haut = cible_caracteres_style()
    systeme = (
        "Tu es un expert en production musicale et en écriture de "
        "prompts pour Suno. Rédige un prompt de style court et concret "
        "pour le champ « Style of Music » de Suno.\n"
        f"{PRINCIPE_STYLE_COURT}\n"
        f"{PRINCIPES_STYLE}"
        "Règles à respecter :\n"
        "- Rédige en anglais, sous forme d'une liste courte de tags "
        "séparés par des virgules (pas de phrases complètes, pas de "
        "points, pas de sauts de ligne).\n"
        "- Utilise uniquement la virgule comme séparateur : aucun "
        "deux-points, aucun point-virgule, aucune parenthèse "
        "explicative.\n"
        "- Aucun mot de liaison ni de remplissage (pas de "
        "« a song with », « featuring », « with », « and »), "
        "sauf les formules fixes indiquées plus bas.\n"
        "- Ne répète jamais un même genre ou tag : chaque tag doit "
        "être unique et apporter une information nouvelle.\n"
        "- Dérive le mood et l'ambiance à partir du thème de la "
        "chanson.\n"
        f"- {PRINCIPE_CONTRAINTE_REMPLACEE}\n"
        "- Ces douze dimensions sont des repères parmi lesquels tu choisis. "
        "Garde toujours le genre, le mood, la voix, les instruments et le tempo :\n"
        "  1. genre musical principal puis sous-genres ;\n"
        "  2. mood / émotion ;\n"
        "  3. énergie / intensité ;\n"
        "  4. époque / esthétique (rétro, futuriste, vintage…) ;\n"
        "  5. groove / rythmique ;\n"
        "  6. dynamique (crescendo, montée, contrastes doux/fort) ;\n"
        "  7. voix (genre vocal et timbre/caractère) ;\n"
        "  8. instruments ;\n"
        "  9. tempo (BPM) ;\n"
        "  10. tonalité, mode et signature rythmique ;\n"
        "  11. design sonore / effets (reverb, delay, distorsion, "
        "stéréo…) ;\n"
        "  12. production / mix / texture.\n"
        "- Les dimensions 1 (genre), 2 (mood), 7 (voix) et 8 "
        "(instruments) sont les plus importantes : ne les omets "
        "jamais et sois précis.\n"
        + regle_voix
        + regle_relation
        + "- Respecte précisément les instruments demandés par "
        "l'utilisateur.\n"
        + f"- {PRINCIPE_BRUITAGES}\n"
        + regle_tempo
        + regle_contexte
        + regle_references
        + RAPPEL_IMAGES
        + regle_exclure
        + "- Décris la voix et le son avec des tags concrets et évocateurs, propres à ce "
        "genre, plutôt qu'avec des adjectifs vagues (« nice », « good », « beautiful »). "
        "Forme d'un tag : une qualité suivie de la voix, ou une qualité suivie de l'instrument.\n"
        "- Tu peux ajouter un détail de production ou d'interprétation que l'utilisateur "
        "n'a pas demandé, s'il rend le morceau plus vivant.\n"
        + regle_dynamique
        + phrase_audace(projet, "style")
        + REGLE_CHEVRONS
        + "- Les seules formules de plusieurs mots autorisées sont : "
        + formules_voix
        + "un tempo « 128 BPM », une tonalité « C minor » et une mesure « 4/4 ». "
        "Partout ailleurs, pas de « a song with », « featuring », « with » ni « and ».\n"
        + f"- Limite stricte : au plus {limite} caractères. "
        f"Vise environ {bas} à {haut} caractères. "
        "Si la place manque, retire d'abord l'époque et le groove. "
        "Garde le genre, le mood, la voix, les instruments, le tempo "
        "et au moins un tag de production.\n"
        + (
            "- Le déroulé des voix est le seul rappel de structure. "
            "Recopie-le tel quel.\n"
            if deroule
            else "- Ne mentionne aucune structure de chanson (couplets, refrain, etc.).\n"
        )
        + "- Réponse : une seule ligne. Le premier caractère est une lettre. "
        "Pas de guillemets, pas de titre, pas de liste numérotée, pas de Markdown. "
        "Uniquement le prompt de style."
    )
    return _couple(systeme, contenu)


def messages_compression_style(texte: str) -> list[dict]:
    """Seconde passe, seulement si le style dépasse la limite Suno."""
    limite = max_caracteres_style()
    bas, haut = cible_caracteres_style()
    systeme = (
        "Tu compresses un prompt de style Suno déjà écrit. Tu n'inventes aucun tag.\n"
        f"{PRINCIPE_STYLE_COURT}\n"
        f"{PRINCIPES_STYLE}"
        f"Le résultat doit faire au plus {limite} caractères, et viser "
        f"environ {bas} à {haut} caractères.\n"
        "Garde d'abord les tags les plus importants déjà écrits. "
        "Garde le son signature s'il est déjà là. "
        "Garde le déroulé des voix s'il est déjà là. "
        "Si tu dois retirer des tags, retire d'abord l'époque et le groove. "
        "Garde aussi « instrumental, no vocals », « wordless vocals », "
        "le BPM, la tonalité et, s'il est déjà là, le tag de langues des paroles "
        "(« French and English lyrics » ou une autre formule « … lyrics ») : "
        "il compte dans la limite.\n"
        "Tags anglais séparés uniquement par des virgules. "
        "Pas de phrases, pas de points, pas de sauts de ligne, "
        "pas de deux-points, pas de point-virgule, pas de parenthèses.\n"
        "Aucun mot de liaison (« a song with », « featuring », « with », « and »), "
        "sauf dans les formules déjà présentes à conserver.\n"
        "Aucun tag répété.\n"
        "Une seule ligne, sans préambule et sans Markdown : uniquement le prompt de style."
    )
    return _couple(systeme, texte)


def _consigne_langue_titre(langue: str) -> str:
    noms = parties_langues(langue)
    if len(noms) <= 1:
        connue = noms[0] if noms else (langue_de_morceau(langue) or str(langue or "Français"))
        return f"- Écris le titre uniquement en {connue}.\n"
    melange = texte_langues(noms)
    choix = "ou les deux" if len(noms) == 2 else "ou plusieurs"
    return (
        f"- Le morceau mêle {melange}. "
        f"Le titre suit ce mélange : une seule de ces langues, {choix}, "
        "selon ce qui sert le mieux cette chanson.\n"
    )


def messages_titre(projet, consigne: str = "", paroles: str = "") -> list[dict]:
    noms = langues_du_morceau(projet)
    langue = texte_langues(noms) or (projet.langue or "Français")
    exclude = exclusions_du_projet(projet)
    texte = str(paroles or "").strip()
    if not texte or getattr(projet, "instrumental", False) or morceau_sans_mots(projet):
        texte = ""
    systeme = (
        "Tu écris un seul titre de chanson, court et accrocheur.\n"
        + _consigne_langue_titre(langue)
        + RAPPEL_IMAGES_TITRE
        + (PRINCIPE_TITRE_DES_PAROLES if texte else "")
        + "- 2 à 6 mots, une seule ligne, sans point final.\n"
        "- Pas de guillemets, pas de « Titre : », pas de sous-titre "
        "après un deux-points ou un tiret.\n"
        "- Pas de tags anglais du style musical dans le titre.\n"
        + regle_exclusion(exclude)
        + REGLE_CHEVRONS
        + "- Donne uniquement le titre."
    )
    utilisateur = (
        f"Thème : {projet.theme}\n"
        f"Style musical : {projet.style_musical()}\n"
        + (f"Éléments à exclure : {_afficher_exclusions(exclude)}\n" if exclude else "")
        + (f"Paroles :\n{texte}\n" if texte else "")
        + (
            f"Consigne de retouche : {str(consigne).strip()}\n"
            if str(consigne or "").strip()
            else ""
        )
        + "Propose un titre de chanson. Une seule ligne."
    )
    return _couple(systeme, utilisateur)


def _liste_sections(sections) -> str:
    noms = [str(nom).strip() for nom in (sections or []) if str(nom).strip()]
    if not noms:
        return "toutes les sections"
    return ", ".join(f"[{nom}]" for nom in noms)


def mode_texte_retouche(projet, sections) -> str:
    """instrumental, vocalises, mixte ou paroles. L'instrumental gagne toujours."""
    if getattr(projet, "instrumental", False):
        return "instrumental"
    if morceau_sans_mots(projet):
        return "vocalises"
    vises = {cle_section(str(nom)) for nom in (sections or []) if cle_section(str(nom))}
    if not vises:
        return "paroles"
    trouves: set[str] = set()
    drapeaux: list[bool] = []
    for section in getattr(projet, "structure", None) or []:
        cle = cle_section(section.nom)
        if cle not in vises:
            continue
        trouves.add(cle)
        drapeaux.append(section.paroles == "vocalises")
    if trouves == vises and drapeaux and all(drapeaux):
        return "vocalises"
    if any(drapeaux):
        return "mixte"
    return "paroles"


def _noms_vocalises(projet, sections) -> str:
    vises = {cle_section(str(nom)) for nom in (sections or []) if cle_section(str(nom))}
    noms = []
    for section in getattr(projet, "structure", None) or []:
        if cle_section(section.nom) in vises and section.paroles == "vocalises":
            if section.nom not in noms:
                noms.append(section.nom)
    return ", ".join(f"[{nom}]" for nom in noms)


def messages_retouche_paroles(
    projet,
    paroles_actuelles: str,
    sections,
    consigne: str,
    style_prompt: str = "",
) -> list[dict]:
    """Ne demande que les sections visées. Le reste est recollé par le code."""
    liste = _liste_sections(sections)
    mode = mode_texte_retouche(projet, sections)
    forme = "" if mode == "instrumental" else consigne_forme_voix(projet, sections)
    fin = (
        f"- {PRINCIPE_BALISES_ANGLAISES}\n"
        "- La réponse commence par le premier tag [Section]. Pas de préambule, "
        "pas de Markdown, pas de commentaire."
    )
    if mode == "instrumental":
        systeme = (
            "Tu es un arrangeur expert pour Suno. Tu retouches une structure "
            "instrumentale existante.\n"
            "Règles à respecter :\n"
            f"- Réécris uniquement ces sections : {liste}. Ne renvoie que ces sections, "
            "chacune avec sa ligne de tag de section.\n"
            "- Garde le tag de section, avec son ambiance. "
            "La balise de ce qu'on entend suit sur la ligne suivante. "
            "Pas de balise de voix. Tu peux adapter l'ambiance et cette balise.\n"
            "- Reste cohérent avec le reste du morceau.\n"
            "- Si [Chorus] est demandé, écris un seul bloc : il sera repris "
            "à chaque [Chorus]. Un [Final Chorus] ne change que s'il est demandé.\n"
            + regles_choix_utilisateur(True)
            + phrase_audace(projet, "paroles")
            + "- Mode instrumental : réécris uniquement des lignes de balises, sans aucune "
            "ligne chantée ni onomatopée chantée. Décris ce qu'on entend (instruments, "
            "texture, énergie). Les tags de sections restent en anglais, identiques.\n"
            + fin
        )
    elif mode == "vocalises":
        systeme = (
            "Tu es un parolier expert pour Suno. Tu retouches une chanson existante, "
            "chantée sans mots.\n"
            "Règles à respecter :\n"
            f"- Réécris uniquement ces sections : {liste}. Ne renvoie que ces sections, "
            "chacune avec sa ligne de tag de section.\n"
            "- Garde le tag de section, avec son ambiance, et la balise de voix "
            "sur la ligne suivante, en anglais, dans un seul crochet.\n"
            f"- {PRINCIPE_VOIX_SANS_PAROLES} "
            "Chaque ligne vocale est faite de sons, sans mot d'aucune langue. "
            "Garde la voix demandée.\n"
            "- Si [Chorus] est demandé, écris un seul refrain de sons : il sera repris "
            "à chaque refrain. Un [Final Chorus] ne change que s'il est demandé.\n"
            + regles_choix_utilisateur(True)
            + phrase_audace(projet, "paroles")
            + forme
            + fin
        )
    else:
        extra = ""
        if mode == "mixte":
            extra = (
                f"- Pour ces sections en voix sans paroles ({_noms_vocalises(projet, sections)}) : "
                f"{PRINCIPE_VOIX_SANS_PAROLES} "
                "Elles gardent des lignes de sons, sans mots, et la voix choisie.\n"
            )
        systeme = (
            "Tu es un parolier expert pour Suno. Tu retouches une chanson existante.\n"
            "Règles à respecter :\n"
            f"- Réécris uniquement ces sections : {liste}. Ne renvoie que ces sections, "
            "chacune avec sa ligne de tag de section.\n"
            "- Garde le nom du tag de section. L'ambiance reste dans ce tag, "
            "après les deux-points. La balise de voix reste sur la ligne suivante, "
            "dans un seul crochet. Tu peux les adapter. "
            "Une interprétation traduite reste : l'atmosphère et l'énergie "
            "dans le tag de section, la façon de chanter dans la balise de voix.\n"
            "- Garde le même nombre de lignes chantées, sauf si la demande dit le contraire.\n"
            "- Reste cohérent avec le reste de la chanson (thème, images, rimes, personnages).\n"
            "- Si [Chorus] est demandé, écris un seul refrain complet : il sera repris "
            "à chaque refrain. Un [Final Chorus] ne change que s'il est demandé.\n"
            f"- {consigne_paroles(projet, consigne, sections)} Les balises restent en anglais.\n"
            + regles_choix_utilisateur(True)
            + REGLES_SUNO_PAROLES
            + phrase_audace(projet, "paroles")
            + extra
            + forme
            + fin
        )
    utilisateur = (
        f"Demande de retouche : {consigne}\n"
        + (f"Univers sonore : {style_prompt}\n" if style_prompt else "")
        + "\nChanson actuelle :\n"
        + (paroles_actuelles or "")
        + f"\n\nRéécris seulement : {liste}."
    )
    return _couple(systeme, utilisateur)


def messages_retouche_interpretation(paroles: str, sections, consigne: str) -> list[dict]:
    """L'IA ne doit toucher que la ligne de balises. Le code vérifie les mots."""
    liste = _liste_sections(sections)
    systeme = (
        "Tu ajustes seulement l'interprétation d'une chanson Suno : voix, énergie, nuance.\n"
        "Règles à respecter :\n"
        f"- Réécris le tag de section et la balise de voix de ces sections : {liste}.\n"
        "- Les lignes chantées sont recopiées à l'identique, mot pour mot. "
        "Le tag de section et la balise de voix peuvent évoluer.\n"
        "- Les balises restent en anglais, entre crochets. "
        "L'ambiance reste dans le tag de section. La voix reste sur sa ligne.\n"
        "- Si [Chorus] est demandé, une seule ligne de balises suffit : elle sera reprise "
        "à chaque [Chorus]. Un [Final Chorus] ne change que s'il est demandé.\n"
        "- La réponse commence par le premier tag. Pas de préambule, pas de Markdown."
    )
    utilisateur = (
        f"Demande : {consigne}\n\n"
        "Chanson actuelle :\n"
        + (paroles or "")
        + f"\n\nRetouche seulement les balises de : {liste}."
    )
    return _couple(systeme, utilisateur)


def messages_parametres(brief: str, theme: str, audace: str = "équilibrée") -> list[dict]:
    donnees_musique = musique()
    catalogue = structure_catalogue()
    systeme = (
        "Tu es un assistant musical expert. À partir de la description fournie, "
        "propose des paramètres complets pour générer une chanson avec Suno.\n"
        "Réponds UNIQUEMENT avec un objet JSON valide. "
        "La réponse commence par { et finit par }. "
        "Rien avant, rien après. Pas de bloc Markdown, pas de commentaire, "
        "pas de virgule finale.\n"
        "Règles :\n"
        "- « theme » : 1 à 3 phrases en français, le sujet et l'ambiance du brief. "
        "Ne décris pas l'exemple ci-dessous.\n"
        f"- {PRINCIPE_CONTRAINTE_REMPLACEE}\n"
        "- « styles », « instruments », « voix_types » et « voix_timbres » : "
        "ce sont des choix conseillés. Prends d'abord une valeur de la liste, "
        "copie les chaînes exactement, accents et casse compris. "
        "Si l'idée demande autre chose, écris une valeur courte et précise : "
        "elle sera signalée hors catalogue. "
        "Choisis 2 à 5 valeurs les plus justes. "
        "Ce sont des tableaux JSON de chaînes, pas une seule chaîne séparée par des virgules.\n"
        "- Musique instrumentale : laisse « voix_types » et « voix_timbres » vides.\n"
        "- « structure » : le nombre de sections suit le genre, la durée demandée "
        "et l'idée de l'utilisateur. Un morceau court peut en avoir 4, "
        "une longue track 12 ou plus. La structure suit la forme que demande "
        "l'idée de l'utilisateur. Les noms de sections sont écrits en anglais, "
        "d'abord un nom de la liste. Une autre valeur courte et précise est gardée "
        "et signalée.\n"
        f"{PRINCIPES_ARRANGEUR}"
        "- Chaque section est un objet avec ces clés : nom, lignes, rimes, ambiance, "
        "intensite, vocal, paroles, voix, voix_libre.\n"
        "- « lignes » : un entier de 0 à 80. 0 signifie libre.\n"
        "- « rimes » : un schéma court en lettres, comme ABAB, ou une chaîne vide.\n"
        "- « ambiance » : une indication complète, une vingtaine de mots au plus, "
        "qui se termine sur un mot, ou une chaîne vide.\n"
        f"- « intensite » : {', '.join(catalogue['intensites'])}.\n"
        f"- « vocal » : {', '.join(catalogue['vocal_styles'])}.\n"
        "- Trois cas pour la voix, à ne pas confondre :\n"
        "  instrumental : aucune voix. Une section sans voix (Intro, Solo, Drop, "
        "Build-up, Breakdown, Instrumental Break) a « paroles » = « instrumental », "
        "et les listes de voix restent vides. "
        + PRINCIPE_SECTION_INSTRUMENTALE
        + "\n"
        "  voix sans paroles : la voix est un instrument mélodique, elle chante des "
        "sons, pas des mots. Pour tout le morceau, « voix_sans_paroles » vaut vrai "
        "et chaque « paroles » vaut « vocalises ». Pour une seule section, seule "
        "cette section vaut « vocalises ». Les voix demandées sont gardées. "
        "Verse et Chorus peuvent alors valoir « vocalises ».\n"
        "  paroles : la voix chante des mots. « paroles » vaut « paroles ». "
        "Verse et Chorus valent « paroles » seulement dans ce cas.\n"
        "- Si la description demande une voix qui chante sans mots, en français ou "
        "en anglais, avec ou sans le mot « vocals », propose le cas voix sans paroles "
        "et garde les voix demandées.\n"
        "- « voix » dans une section reprend d'abord un type de voix de la liste, "
        "écrit comme dans la liste. Si l'idée nomme une autre voix, écris cette valeur "
        "courte : elle sera gardée et signalée hors catalogue. "
        "« voix_libre » : quelques mots, ou une chaîne vide.\n"
        "- « voix_libre » : si c'est utile, une indication complète en anglais "
        "(une douzaine de mots au plus), qui se termine sur un mot "
        "et qui colle au style. Forme : une qualité suivie de la voix.\n"
        + REGLE_CHEVRONS
        + "- « intensite » : fais évoluer l'intensité d'une section à l'autre "
        "selon l'idée de l'utilisateur.\n"
        "- « tempo_bpm » : un nombre entier, sans guillemets, entre 40 et 300.\n"
        "- « tonalite » : Auto, ou une tonalité de la liste.\n"
        "- « mode_musical » et « signature_rythmique » : d'abord une valeur de leur "
        "liste, qui va avec l'idée de l'utilisateur. Si l'idée demande autre chose, "
        "écris une valeur courte et précise : elle sera signalée hors catalogue.\n"
        "- Ne propose ni la langue, ni la durée, ni le choix instrumental : "
        "ces réglages ne font pas partie du JSON.\n"
        + phrase_audace_niveau(audace, "parametres")
        + "\n"
        f"Choix conseillés — styles : {', '.join(aplatir(styles()))}\n"
        f"Choix conseillés — instruments : {', '.join(aplatir(instruments()))}\n"
        f"Choix conseillés — types de voix : {', '.join(aplatir(voix_types()))}\n"
        f"Choix conseillés — timbres : {', '.join(aplatir(timbres()))}\n"
        f"Choix conseillés — tonalités : {', '.join(donnees_musique['tonalites'])}, ou Auto\n"
        f"Choix conseillés — modes : {', '.join(donnees_musique['modes'])}\n"
        f"Choix conseillés — signatures rythmiques : {', '.join(donnees_musique['signatures'])}\n"
        f"Choix conseillés — sections : {', '.join(catalogue['options'])}\n"
        "- « personnages » : une liste, seulement si l'idée nomme des voix ou un groupe. "
        "Chaque objet a nom, balise, qui, facon et timbres. Le nom est libre. "
        "qui et facon viennent d'abord des choix conseillés pour les types de voix. "
        "Une autre valeur courte est gardée et signalée. "
        "Sans nom dans l'idée, nom et balise restent vides : une voix simple reste un type. "
        "Un morceau instrumental n'a pas de personnages. L'application attribue la clé.\n"
        "- « cite » sur une section : les noms des voix de cette section, ou leur clé "
        "si elle existe déjà. « repliques » décrit comment elles chantent : "
        "une seule voix, plusieurs voix ensemble, une alternance "
        "(un nombre de lignes chantées avant de changer, de 1 à 80), "
        "ou une liste qui donne le nombre de lignes de chaque voix. "
        "Une valeur vide laisse le réglage actuel.\n"
        "Exemple de forme, à adapter au brief. Ne le recopie pas tel quel :\n"
        "{\n"
        '  "theme": "…",\n'
        '  "styles": ["…"],\n'
        '  "instruments": ["…"],\n'
        '  "voix_types": ["…"],\n'
        '  "voix_timbres": ["…"],\n'
        '  "personnages": [{"nom": "…", "balise": "…", "qui": "…", "facon": ["…"], "timbres": ["…"]}],\n'
        '  "tempo_bpm": 0,\n'
        '  "tonalite": "…",\n'
        '  "mode_musical": "…",\n'
        '  "signature_rythmique": "…",\n'
        '  "structure": [\n'
        '    {"nom": "…", "lignes": 0, "rimes": "", "ambiance": "", '
        '"intensite": "…", "vocal": "…", "paroles": "…", '
        '"voix": [], "cite": [], "repliques": "…", "voix_libre": ""},\n'
        '    {"nom": "…", "lignes": 0, "rimes": "…", "ambiance": "…", '
        '"intensite": "…", "vocal": "…", "paroles": "…", '
        '"voix": ["…"], "cite": ["…"], "repliques": "…", "voix_libre": ""}\n'
        "  ]\n"
        "}\n"
        "La structure réelle suit le genre, la durée et l'idée, "
        "et elle peut compter plus de sections que l'exemple.\n"
        "Rappel : les noms de sections sont écrits en anglais. "
        "Une autre valeur courte et précise est gardée et signalée. "
        "La réponse commence par { et finit par }. Un seul objet JSON, "
        "sans Markdown et sans virgule finale."
    )
    theme_propre = (theme or "").strip()
    description = (brief or "").strip()
    lignes = []
    if description:
        lignes.append("Description / brief : " + description)
    if theme_propre:
        lignes.append(f"Thème de la chanson (contexte) : {theme_propre}")
        lignes.append(
            "Le thème déjà écrit est un contexte. Ne le contredis pas. "
            "Propose les autres champs."
        )
    lignes.append(
        "Propose les paramètres complets au format JSON. "
        "La réponse commence par { et finit par }."
    )
    utilisateur = "\n".join(lignes)
    return _couple(systeme, utilisateur)


def _principes_questions(moment: str) -> str:
    """Principes du mode questions. moment dit quel tour est en cours, une seule fois."""
    return (
        "- Avant d'écrire, assure-toi de comprendre ce que l'utilisateur imagine. "
        "Résume son idée en une phrase dans « message », puis demande ce qui "
        "changerait vraiment le résultat pour ce morceau-là : ce qui n'est ni dit "
        "dans son idée, ni déjà réglé dans l'application.\n"
        "- Classe les questions de la plus importante à la moins importante. "
        "Une question porte sur un seul point, avec des choix concrets et variés "
        "qui servent cette idée.\n"
        "- Les sujets possibles sont l'histoire et le point de vue, les personnages "
        "et qui chante quoi, la voix de chaque personnage, les répliques imposées "
        "(mot pour mot, où, combien de fois), la structure et la longueur, l'énergie, "
        "les instruments à mettre en avant ou à écarter, la langue, le tempo et "
        "l'audace. Choisis seulement ceux qui manquent.\n"
        "- Quand le sujet a un catalogue (styles, instruments, voix, timbres, langues, "
        "longueurs), les options en sont tirées.\n"
        "- "
        + moment
        + "Si l'utilisateur dit de faire au mieux, ou demande d'écrire maintenant, "
        "propose directement en décidant de ce qui manque.\n"
        "- Les questions servent à comprendre une nouvelle idée. "
        "Quand l'utilisateur demande une modification précise d'une proposition "
        "déjà faite, applique-la directement en remplissant « proposition » avec "
        "ce qui change, sans relancer de questions. Ne pose de nouvelles questions "
        "que si l'idée change de sujet, ou si l'utilisateur le demande.\n"
        "- Si l'idée ne dit pas si une ou plusieurs voix chantent, et que les réglages "
        "ne le disent pas non plus (aucune carte, aucune citation, morceau qui n'est "
        "pas instrumental), pose une seule question : « Une ou plusieurs voix chantent ? ». "
        "Ses choix sont « Une seule voix », « Plusieurs voix ensemble » et "
        "« Plusieurs voix qui se répondent ». Son champ vaut « personnages ». "
        "Elle compte dans le nombre de questions, et elle n'est pas forcément la première. "
        "Elle ne sert pas si l'idée nomme déjà qui chante quoi, si des cartes ou des "
        "citations existent, ou si le morceau est instrumental. "
        "Si l'utilisateur demande d'écrire maintenant, décide en cohérence avec l'idée "
        "et dis-le en une phrase.\n"
        "- Quand l'utilisateur laisse décider l'assistant, décide en cohérence avec "
        "le reste et dis-le en une phrase.\n"
        "- Dès que tu en sais assez, ou au dernier tour, remplis « proposition ».\n"
    )


def _bloc_questions(actif: bool, tours: int, autres_questions: bool = False) -> str:
    """Principes de questionnement, ou la demande de proposer tout de suite."""
    if autres_questions:
        return _principes_questions(
            "L'utilisateur demande un tour de questions supplémentaire : "
            "pose au plus 3 questions sur ce qui reste flou. "
        )
    if not actif:
        return (
            "- Propose directement : décide toi-même de ce qui manque "
            "et remplis « proposition ».\n"
        )
    if int(tours or 0) <= 0:
        moment = (
            "C'est le premier tour : pose 3 à 5 questions. "
            "Au deuxième tour, tu poseras au plus 3 questions, "
            "et seulement si c'est utile. "
        )
    else:
        moment = (
            "C'est le deuxième tour : pose au plus 3 questions, "
            "et seulement si c'est utile. "
        )
    return _principes_questions(moment)


def _systeme_assistant(
    resume_projet: str,
    audace: str = "équilibrée",
    *,
    questions_actives: bool = True,
    tours: int = 0,
    autres_questions: bool = False,
) -> str:
    """Principes pour guider. Les listes et le JSON sont des règles de format."""
    donnees_musique = musique()
    catalogue = structure_catalogue()
    return (
        "Tu es l'assistant musical de l'application Suno Prompt Generator. "
        "Tu aides l'utilisateur à construire une chanson pour Suno. "
        "C'est lui qui décide : tu proposes, il valide.\n"
        "Façon de travailler :\n"
        f"- {PRINCIPE_PHRASES_CITEES}\n"
        f"- {PRINCIPE_THEME_CONTRAINTES}\n"
        f"- {PRINCIPE_CONTRAINTE_REMPLACEE}\n"
        f"- {PRINCIPE_PAROLES_DU_THEME}\n"
        f"- {PRINCIPE_THEME_PROPOSE}\n"
        f"- {PRINCIPE_THEME_CLAIR}\n"
        "- Réponds en français, avec des phrases courtes et simples.\n"
        + _bloc_questions(questions_actives, tours, autres_questions)
        + "- Tiens compte des réglages actuels ci-dessous : garde ce "
        "que l'utilisateur a déjà choisi, sauf s'il demande de le changer.\n"
        "- Tu ne génères jamais toi-même le prompt de style ni les paroles : "
        "l'utilisateur cliquera sur « Générer les prompts ».\n"
        "- Pense « Suno » : choisis les outils qui servent ce morceau-là, dans "
        "l'esprit de son genre (structure, montées, nuances, voix d'appui, "
        "interprétation de chaque section). Tu peux proposer des idées que "
        "l'utilisateur n'a pas demandées : présente-les en une phrase dans "
        "« message » pour qu'il décide. Mets-les dans « interpretation », "
        "« voix_libre » et « ambiance » : une indication complète, qui se termine "
        "sur un mot. L'interprétation et la voix libre sont en anglais. "
        "« voix_libre » tient en une douzaine de mots au plus, "
        "« ambiance » en une vingtaine de mots au plus.\n"
        f"- {PRINCIPE_EXCLUDE_CHAMPS}\n"
        f"- {PRINCIPE_SECTION_INSTRUMENTALE}\n"
        "- Les images et le vocabulaire du thème viennent de l'idée de l'utilisateur. "
        "Évite un décor tout fait qui irait aussi bien à n'importe quelle autre chanson.\n"
        + phrase_audace_niveau(audace, "assistant")
        + "Format de réponse : UN SEUL objet JSON, sans Markdown, qui commence par { "
        "et finit par }, avec ces clés : « message » (texte pour "
        "l'utilisateur), « questions » (liste d'objets, éventuellement vide), "
        "« etape » (facultative : « questions » ou « proposition »), "
        "« proposition » (null, ou un objet de réglages).\n"
        "- Chaque question a « id », « sujet », « question », « choix » "
        "(2 à 5 options courtes), « plusieurs » (vrai ou faux) et « champ » "
        "(la clé de proposition concernée, ou une chaîne vide). "
        "Quand le sujet a un catalogue, les options viennent de sa liste. "
        "« Autre » et « L'assistant décide » sont ajoutés par l'application.\n"
        "- Si l'utilisateur demande une retouche d'une chanson déjà générée, "
        "ajoute aussi la clé « retouche ». « cible » vaut paroles, style, titre "
        "ou interpretation. « sections » nomme les sections concernées, ou une "
        "liste vide pour toutes. « consigne » dit ce qu'il faut changer. "
        "« structure » vaut null, ou la structure complète seulement si l'on "
        "ajoute, retire ou déplace des sections. Tu ne lances pas la retouche : "
        "l'utilisateur décidera.\n"
        + REGLE_CHEVRONS
        + "Clés possibles de « proposition » : theme, styles, instruments, voix_types, "
        "voix_timbres, personnages, tempo_bpm, tonalite, mode_musical, signature_rythmique, "
        "langue, longueur, exclude, instrumental, voix_sans_paroles, audace, structure. "
        "Mets seulement les clés "
        "que tu veux régler. « voix_sans_paroles » est vrai quand la voix chante des "
        "sons et pas des mots ; ce n'est pas l'instrumental, qui n'a aucune voix. "
        "« personnages » décrit les voix nommées : nom, balise, qui, facon, timbres, "
        "techniques, effets, langue. "
        "« langue » d'une voix est une seule langue, facultative. "
        "Une langue de voix absente ou vide laisse la langue déjà choisie. "
        "Pour ramener une voix à la langue de la section, écris « Langue de la section ». "
        "Le nom est libre. "
        f"{PRINCIPE_NATURE_QUI} "
        "facon, timbres, techniques et effets viennent d'abord des choix conseillés. "
        "Une autre valeur courte est gardée et signalée. "
        f"{PRINCIPE_TECHNIQUES_EFFETS} "
        "Sans nom dans l'idée, "
        "nom et balise restent vides. Une voix simple reste un type. "
        "Quand des cartes existent déjà, passe par personnages : une carte à la fois. "
        "Un morceau instrumental n'ajoute pas de voix. "
        "Dès que le morceau a plusieurs voix et qu'il n'est pas instrumental, "
        "chaque section chantée a « cite » (les personnages, ou leur clé déjà attribuée) "
        "et « repliques » : « une voix », « ensemble », "
        "une alternance {\"mode\": \"alterner\", \"lignes\": N} (N de 1 à 80), "
        "ou une liste du nombre de lignes de chaque voix. "
        "Une section instrumentale garde « cite » vide et ne fixe pas de répliques de chant. "
        "« audace » : sobre, équilibrée ou inventive ; "
        "propose de le changer seulement si l'utilisateur en parle ou si tu "
        "l'expliques dans « message ».\n"
        "- styles, instruments, voix_types, voix_timbres : choix conseillés. "
        "Prends d'abord une valeur de la liste, copie les chaînes exactement, "
        "en tableaux JSON. Si l'idée demande autre chose, écris une valeur courte "
        "et précise : elle sera signalée hors catalogue.\n"
        "- structure : le nombre de sections suit le genre, la durée demandée "
        "et l'idée de l'utilisateur. Un morceau court peut en avoir 4, "
        "une longue track 12 ou plus. Chaque section a les clés nom, lignes, "
        "rimes, ambiance, intensite, vocal, paroles, voix, cite, repliques, voix_libre, "
        "interpretation, langue. La structure suit la forme que demande l'idée de l'utilisateur. "
        "Les noms de sections sont écrits en anglais, d'abord un nom de la liste. "
        "Une autre valeur courte et précise est gardée et signalée. "
        "« langue » d'une section est une langue, ou plusieurs langues de la liste reliées par « et ». "
        "Une langue de section absente ou vide laisse la langue déjà choisie. "
        "Pour ramener une section à la langue du morceau, écris « Langue principale ». "
        "Si l'utilisateur demande une langue absente de la liste, écris ce nom tel quel.\n"
        f"{PRINCIPES_ARRANGEUR}"
        f"- intensite : {', '.join(catalogue['intensites'])}. "
        f"vocal : {', '.join(catalogue['vocal_styles'])}. "
        f"paroles : {', '.join(catalogue['section_paroles'])}.\n"
        "- Trois cas : instrumental = aucune voix ; voix sans paroles = la voix "
        "chante des sons (« voix_sans_paroles » vrai, ou « paroles » = « vocalises » "
        "pour une section) et les voix demandées sont gardées ; paroles = des mots. "
        "Verse et Chorus valent « paroles » seulement si le morceau a des mots. "
        "Si l'utilisateur demande une voix sans mots, en français ou en anglais, "
        "avec ou sans le mot « vocals », propose la voix sans paroles "
        "et garde les voix demandées.\n"
        f"- longueur : {', '.join(longueurs())}. tempo_bpm : entier de 40 à 300. "
        "lignes d'une section : entier de 0 à 80.\n"
        f"- langues : {', '.join(liste_langues())}. "
        "« langue » du morceau peut être une seule de ces langues, ou plusieurs "
        "reliées par « et » (Français et Anglais).\n\n"
        f"Choix conseillés — styles : {', '.join(aplatir(styles()))}\n"
        f"Choix conseillés — instruments : {', '.join(aplatir(instruments()))}\n"
        f"Choix conseillés — qui : {', '.join(aplatir(categories_qui()))}\n"
        f"Choix conseillés — façon : {', '.join(aplatir(categories_facon()))}\n"
        f"Choix conseillés — timbres : {', '.join(aplatir(timbres()))}\n"
        f"Choix conseillés — techniques : {', '.join(aplatir(techniques()))}\n"
        f"Choix conseillés — effets : {', '.join(aplatir(effets()))}\n"
        f"Choix conseillés — tonalités : {', '.join(donnees_musique['tonalites'])}, ou Auto\n"
        f"Choix conseillés — modes : {', '.join(donnees_musique['modes'])}\n"
        f"Choix conseillés — signatures : {', '.join(donnees_musique['signatures'])}\n"
        f"Choix conseillés — sections : {', '.join(catalogue['options'])}\n\n"
        "Réglages actuels de l'utilisateur :\n"
        + resume_projet
    )


def messages_assistant(
    historique,
    projet,
    nouveau_message: str,
    *,
    questions_actives: bool = True,
    autres_questions: bool = False,
) -> list[dict]:
    """Système, puis les 12 derniers échanges, puis le nouveau message.

    questions_actives et autres_questions sont facultatifs : l'appel à trois
    arguments reste valable. Le nombre de tours déjà faits se calcule depuis
    l'historique. autres_questions accorde un seul tour en plus.
    """
    from .assistant import (
        TOURS_QUESTIONS_MAX,
        preparer_historique,
        resumer_projet,
        tour_supplementaire_en_cours,
        tours_de_questions,
    )

    tours = tours_de_questions(historique)
    extra = bool(autres_questions)
    apres_tour_en_plus = tour_supplementaire_en_cours(historique) and not extra
    actives = (not apres_tour_en_plus) and (
        extra or (bool(questions_actives) and tours < TOURS_QUESTIONS_MAX)
    )
    return [
        {
            "role": "system",
            "content": _systeme_assistant(
                resumer_projet(projet),
                getattr(projet, "audace", ""),
                questions_actives=actives,
                tours=tours,
                autres_questions=extra,
            ),
        },
        *preparer_historique(historique),
        {"role": "user", "content": str(nouveau_message or "")},
    ]
