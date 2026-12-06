"""Erreurs montrées à l'utilisateur. Elles ne contiennent jamais de clé API."""

from __future__ import annotations


class ErreurIA(Exception):
    def __init__(
        self,
        message: str,
        *,
        temporaire: bool = False,
        code: int | None = None,
        json_non_supporte: bool = False,
    ):
        super().__init__(message)
        self.temporaire = temporaire
        self.code = code
        self.json_non_supporte = json_non_supporte

    @property
    def message(self) -> str:
        return str(self)


class Annulation(Exception):
    """L'utilisateur a arrêté la génération. L'étape déjà lancée peut se terminer."""

    def __init__(self):
        super().__init__("Génération annulée.")


class ErreurTransport(Exception):
    """Erreur déjà classée, sans le texte brut renvoyé par le fournisseur."""

    def __init__(self, *, status: int | None, temporaire: bool, json_non_supporte: bool = False):
        super().__init__("erreur de transport")
        self.status = status
        self.temporaire = temporaire
        self.json_non_supporte = json_non_supporte
