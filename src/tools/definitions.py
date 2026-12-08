from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .registry import Tool

STRICT = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SearchArguments(BaseModel):
    model_config = STRICT
    requete: str = Field(
        min_length=3,
        max_length=300,
        description="Requête de recherche, rédigée en anglais (la documentation est en anglais).",
    )
    k: int = Field(default=4, ge=1, le=8, description="Nombre de passages à renvoyer.")


class CreateTicketArguments(BaseModel):
    model_config = STRICT
    titre: str = Field(min_length=5, max_length=120, description="Titre court du ticket.")
    description: str = Field(
        min_length=10, max_length=2000, description="Description détaillée du problème."
    )
    priorite: Literal["basse", "normale", "haute", "critique"] = Field(
        default="normale", description="Priorité du ticket."
    )


class GetTicketArguments(BaseModel):
    model_config = STRICT
    ticket_id: int = Field(ge=1, description="Numéro du ticket.")


def build_tools(retriever, ticket_store):
    def search_documentation(arguments):
        passages = retriever.search(arguments.requete, arguments.k)
        if not passages:
            return {"passages": [], "message": "Aucun passage trouvé dans la documentation."}
        return {"passages": passages}

    def create_ticket(arguments):
        return ticket_store.create(arguments.titre, arguments.description, arguments.priorite)

    def get_ticket(arguments):
        return ticket_store.get(arguments.ticket_id)

    return [
        Tool(
            "rechercher_documentation",
            "Recherche des passages dans la documentation officielle de FastAPI. "
            "À utiliser avant de répondre à toute question technique sur FastAPI.",
            SearchArguments,
            search_documentation,
        ),
        Tool(
            "creer_ticket",
            "Crée un ticket de support (statut initial « ouvert ») et renvoie le ticket créé "
            "avec son numéro. À utiliser seulement si l'utilisateur demande d'ouvrir un ticket.",
            CreateTicketArguments,
            create_ticket,
        ),
        Tool(
            "consulter_ticket",
            "Renvoie un ticket de support existant (titre, description, priorité, statut) "
            "à partir de son numéro.",
            GetTicketArguments,
            get_ticket,
        ),
    ]
