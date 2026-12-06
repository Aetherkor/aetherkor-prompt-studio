"""Transports factices. Aucun de ces objets n'ouvre de connexion."""

from suno_prompt.core.catalogues import obtenir_fournisseur
from suno_prompt.core.modeles import Projet
from suno_prompt.providers.client import ClientIA
from suno_prompt.providers.transport import ReponseBrute


class FauxTransport:
    def __init__(self):
        self.requetes = []
        self.textes = []
        self.fins = []
        self.erreurs = []

    def preparer(self, texte, fin="stop"):
        self.textes.append(texte)
        self.fins.append(fin)
        return self

    def envoyer(self, requete):
        self.requetes.append(requete)
        if self.erreurs:
            erreur = self.erreurs.pop(0)
            if erreur is not None:
                raise erreur
        texte = self.textes.pop(0) if self.textes else "reponse"
        fin = self.fins.pop(0) if self.fins else "stop"
        return ReponseBrute(
            texte=texte,
            prompt_tokens=1000,
            completion_tokens=500,
            total_tokens=1500,
            finish_reason=fin,
            usage_present=True,
        )


def client_pour(nom, transport, pause=None, tentatives=3):
    return ClientIA(
        nom,
        obtenir_fournisseur(nom),
        transport,
        pause=pause or (lambda _delai: None),
        tentatives=tentatives,
    )


def projet_valide(**kwargs):
    donnees = dict(theme="une nuit d'été", styles=["Hardstyle"], langue="Français")
    donnees.update(kwargs)
    return Projet(**donnees)
