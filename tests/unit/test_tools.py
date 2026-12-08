import json

import pytest

from rag import ChromaStore, Retriever
from tools import TicketNotFoundError, TicketStore, ToolRegistry, build_tools

VALID_TICKET = {
    "titre": "Documenter les CORS",
    "description": "La page CORS ne montre pas comment autoriser tous les domaines.",
    "priorite": "haute",
}


@pytest.fixture
def registry(retriever, ticket_store):
    return ToolRegistry(build_tools(retriever, ticket_store))


def run(registry, name, arguments):
    return registry.run(name, json.dumps(arguments))


def test_registry_exposes_the_three_tools_with_json_schemas(registry):
    schemas = {schema["function"]["name"]: schema for schema in registry.schemas()}

    assert set(schemas) == {"rechercher_documentation", "creer_ticket", "consulter_ticket"}
    ticket_schema = schemas["creer_ticket"]["function"]["parameters"]
    assert ticket_schema["required"] == ["titre", "description"]
    assert ticket_schema["additionalProperties"] is False
    assert ticket_schema["properties"]["priorite"]["enum"] == ["basse", "normale", "haute", "critique"]


# --- rechercher_documentation ---

def test_search_tool_returns_passages(registry):
    result = run(registry, "rechercher_documentation", {"requete": "CORS allow origins", "k": 2})

    assert result["statut"] == "ok"
    assert result["resultat"]["passages"][0]["source"] == "cors.md"
    assert len(result["resultat"]["passages"]) == 2


def test_search_tool_uses_default_k(registry):
    result = run(registry, "rechercher_documentation", {"requete": "query parameters"})

    assert len(result["resultat"]["passages"]) == 4


def test_search_tool_reports_empty_index(tmp_path, embedder, ticket_store):
    empty =Retriever(embedder, ChromaStore(tmp_path / "vide"))
    registry = ToolRegistry(build_tools(empty, ticket_store))

    result = run(registry, "rechercher_documentation", {"requete": "anything"})

    assert result["resultat"] == {"passages": [], "message": "Aucun passage trouvé dans la documentation."}


@pytest.mark.parametrize("arguments", [{"requete": "ab"}, {"requete": "cors", "k": 20}, {}])
def test_search_tool_rejects_invalid_arguments(registry, arguments):
    result = run(registry, "rechercher_documentation", arguments)

    assert result["statut"] == "erreur"
    assert result["erreur"].startswith("Arguments invalides pour rechercher_documentation")


# --- creer_ticket ---

def test_create_ticket_tool_stores_an_open_ticket(registry, ticket_store):
    result = run(registry, "creer_ticket", VALID_TICKET)

    ticket = result["resultat"]
    assert result["statut"] == "ok"
    assert ticket["id"] == 1
    assert ticket["statut"] == "ouvert"
    assert ticket_store.get(1)["titre"] == "Documenter les CORS"


def test_create_ticket_tool_defaults_to_normal_priority(registry):
    arguments = {key: VALID_TICKET[key] for key in ("titre", "description")}

    assert run(registry, "creer_ticket", arguments)["resultat"]["priorite"] == "normale"


def test_create_ticket_tool_strips_whitespace(registry):
    result = run(registry, "creer_ticket", {**VALID_TICKET, "titre": "  Documenter les CORS  "})

    assert result["resultat"]["titre"] == "Documenter les CORS"


@pytest.mark.parametrize(
    "change, field",
    [
        ({"priorite": "urgentissime"}, "priorite"),
        ({"titre": "abc"}, "titre"),
        ({"description": None}, "description"),
        ({"statut": "ferme"}, "statut"),
    ],
)
def test_create_ticket_tool_rejects_invalid_arguments_without_writing(registry, ticket_store, change, field):
    result = run(registry, "creer_ticket", {**VALID_TICKET, **change})

    assert result["statut"] == "erreur"
    assert field in result["erreur"]
    with pytest.raises(TicketNotFoundError):
        ticket_store.get(1)


# --- consulter_ticket ---

def test_get_ticket_tool_returns_the_ticket(registry, ticket_store):
    ticket_store.create("Titre du ticket", "Une description suffisante.", "basse")

    result = run(registry, "consulter_ticket", {"ticket_id": 1})

    assert result["statut"] == "ok"
    assert result["resultat"]["priorite"] == "basse"


def test_get_ticket_tool_accepts_a_numeric_string(registry, ticket_store):
    ticket_store.create("Titre du ticket", "Une description suffisante.", "basse")

    assert run(registry, "consulter_ticket", {"ticket_id": "1"})["statut"] == "ok"


def test_get_ticket_tool_reports_unknown_ticket(registry):
    result = run(registry, "consulter_ticket", {"ticket_id": 9999})

    assert result == {"statut": "erreur", "erreur": "Le ticket n°9999 n'existe pas."}


@pytest.mark.parametrize("ticket_id", [0, -3, "abc"])
def test_get_ticket_tool_rejects_invalid_ids(registry, ticket_id):
    assert run(registry, "consulter_ticket", {"ticket_id": ticket_id})["statut"] == "erreur"


# --- registre ---

def test_registry_reports_unknown_tool(registry):
    result = registry.run("supprimer_ticket", "{}")

    assert result["statut"] == "erreur"
    assert "Outil inconnu : supprimer_ticket" in result["erreur"]


@pytest.mark.parametrize("raw", ["{pas du json", "[1, 2]"])
def test_registry_reports_unreadable_arguments(registry, raw):
    result = registry.run("consulter_ticket", raw)

    assert result["statut"] == "erreur"
    assert result["erreur"].startswith("Arguments illisibles pour consulter_ticket")


def test_registry_accepts_arguments_already_decoded(registry, ticket_store):
    ticket_store.create("Titre du ticket", "Une description suffisante.", "basse")

    assert registry.run("consulter_ticket", {"ticket_id": 1})["statut"] == "ok"


def test_registry_turns_an_unexpected_tool_crash_into_an_error(registry, retriever, monkeypatch):
    def broken_search(query, k):
        raise RuntimeError("index corrompu")

    monkeypatch.setattr(retriever, "search", broken_search)

    result = run(registry, "rechercher_documentation", {"requete": "cors"})

    assert result == {
        "statut": "erreur",
        "erreur": "L'outil rechercher_documentation a échoué : index corrompu",
    }


# --- base des tickets ---

def test_ticket_store_persists_between_instances(tmp_path):
    TicketStore(tmp_path / "t.db").create("Titre du ticket", "Une description suffisante.", "critique")

    assert TicketStore(tmp_path / "t.db").get(1)["priorite"] == "critique"


def test_ticket_store_numbers_tickets_in_order(ticket_store):
    first = ticket_store.create("Premier ticket", "Une description suffisante.", "basse")
    second = ticket_store.create("Second ticket", "Une description suffisante.", "basse")

    assert (first["id"], second["id"]) == (1, 2)
    assert first["cree_le"] <= second["cree_le"]
