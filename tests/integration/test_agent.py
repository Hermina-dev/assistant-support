"""L'agent complet (outils réels, Chroma et SQLite temporaires) piloté par un LLM simulé."""

from agent import LIMIT_MESSAGE, UNAVAILABLE_MESSAGE, InvalidToolCallError
from fakes import answer, tool_call, tool_messages, unavailable
from rag import Retriever
from tools import TicketStore


def events(agent):
    return [record["evenement"] for record in agent.journal.read()]


def test_documentation_question_is_answered_from_retrieved_passages(make_agent):
    agent, llm = make_agent([
        tool_call("rechercher_documentation", {"requete": "optional query parameter"}),
        answer("Donnez-lui la valeur par défaut None. [source : query-params.md]"),
    ])

    reply = agent.ask("Comment rendre un paramètre de requête optionnel ?")

    assert reply.endswith("[source : query-params.md]")
    observation = tool_messages(llm.calls[1])[0]
    assert observation["statut"] == "ok"
    assert observation["resultat"]["passages"][0]["source"] == "query-params.md"
    assert events(agent) == ["question", "llm", "outil", "llm", "reponse"]


def test_every_step_is_logged_with_tool_arguments_result_and_duration(make_agent):
    agent, _ = make_agent([
        tool_call("rechercher_documentation", {"requete": "CORS", "k": 1}),
        answer("Utilisez CORSMiddleware."),
    ])

    agent.ask("Comment gérer les CORS ?")

    tool_step = next(r for r in agent.journal.read() if r["evenement"] == "outil")
    assert tool_step["outil"] == "rechercher_documentation"
    assert tool_step["arguments"] == {"requete": "CORS", "k": 1}
    assert tool_step["statut"] == "ok"
    assert tool_step["resultat"]["resultat"]["passages"][0]["source"] == "cors.md"
    assert tool_step["duree_ms"] >= 0
    assert tool_step["iteration"] == 1


def test_ticket_is_created_then_followed_up_thanks_to_session_memory(make_agent, indexed_settings):
    agent, llm = make_agent([
        tool_call("creer_ticket", {
            "titre": "Ajouter l'exemple au wiki",
            "description": "Documenter les paramètres optionnels dans le wiki interne.",
            "priorite": "haute",
        }),
        answer("Ticket n°1 créé."),
        tool_call("consulter_ticket", {"ticket_id": 1}, call_id="appel-2"),
        answer("Le ticket n°1 est ouvert."),
    ])

    agent.ask("Ouvre un ticket haute priorité pour le wiki.")
    reply = agent.ask("Où en est ce ticket ?")

    assert reply == "Le ticket n°1 est ouvert."
    assert TicketStore(indexed_settings.tickets_db).get(1)["priorite"] == "haute"
    second_turn = llm.calls[2]["messages"]
    assert second_turn[0]["role"] == "system"
    assert [m["content"] for m in second_turn if m["role"] == "user"] == [
        "Ouvre un ticket haute priorité pour le wiki.",
        "Où en est ce ticket ?",
    ]
    assert "Ticket n°1 créé." in [m["content"] for m in second_turn]


def test_memory_window_drops_the_oldest_turns(make_agent):
    agent, llm = make_agent([answer("r1"), answer("r2"), answer("r3")])
    agent.max_turns = 2

    for question in ("q1", "q2", "q3"):
        agent.ask(question)

    last_context = [m["content"] for m in llm.calls[-1]["messages"][1:]]
    assert last_context == ["q2", "r2", "q3"]


def test_out_of_scope_request_is_refused_without_tool_call(make_agent):
    refusal = "Je ne traite que les questions sur FastAPI et les tickets de support."
    agent, llm = make_agent([answer(refusal)])

    assert agent.ask("Donne-moi une recette de blanquette.") == refusal
    assert events(agent) == ["question", "llm", "reponse"]
    assert "hors périmètre" in llm.calls[0]["messages"][0]["content"]


def test_the_three_tools_are_offered_to_the_llm(make_agent):
    agent, llm = make_agent([answer("ok")])

    agent.ask("Bonjour")

    names = {tool["function"]["name"] for tool in llm.calls[0]["tools"]}
    assert names == {"rechercher_documentation", "creer_ticket", "consulter_ticket"}


def test_decision_loop_is_bounded(make_agent):
    agent, llm = make_agent([
        tool_call("rechercher_documentation", {"requete": "cors"}, call_id=f"appel-{n}")
        for n in range(3)
    ])

    reply = agent.ask("Question qui fait boucler le modèle")

    assert reply == LIMIT_MESSAGE.format(limit=3)
    assert len(llm.calls) == 3
    assert events(agent)[-1] == "plafond_atteint"


def test_several_tool_calls_in_one_step_are_all_executed(make_agent):
    double = tool_call("rechercher_documentation", {"requete": "cors"})
    double["tool_calls"].append(
        {"id": "appel-2", "name": "rechercher_documentation", "arguments": '{"requete": "oauth2"}'}
    )
    agent, llm = make_agent([double, answer("Voici les deux réponses.")])

    agent.ask("CORS et OAuth2 ?")

    assert len(tool_messages(llm.calls[1])) == 2


# --- Cas d'erreur ---

def test_tool_failure_does_not_stop_the_agent(make_agent):
    agent, llm = make_agent([
        tool_call("consulter_ticket", {"ticket_id": 9999}),
        answer("Le ticket n°9999 n'existe pas. Voulez-vous en créer un ?"),
    ])

    reply = agent.ask("Quel est l'état du ticket 9999 ?")

    assert reply.startswith("Le ticket n°9999 n'existe pas")
    assert tool_messages(llm.calls[1]) == [
        {"statut": "erreur", "erreur": "Le ticket n°9999 n'existe pas."}
    ]
    tool_step = next(r for r in agent.journal.read() if r["evenement"] == "outil")
    assert tool_step["statut"] == "erreur"


def test_unexpected_tool_crash_does_not_stop_the_agent(make_agent, monkeypatch):
    agent, llm = make_agent([
        tool_call("rechercher_documentation", {"requete": "cors"}),
        answer("La recherche documentaire est en panne, je peux ouvrir un ticket."),
    ])

    def broken(self, query, k):
        raise RuntimeError("index corrompu")

    monkeypatch.setattr(Retriever, "search", broken)

    reply = agent.ask("Comment gérer les CORS ?")

    assert "en panne" in reply
    assert "index corrompu" in tool_messages(llm.calls[1])[0]["erreur"]


def test_invalid_argument_is_reported_to_the_llm_which_corrects_it(make_agent, indexed_settings):
    ticket = {
        "titre": "Documenter les CORS",
        "description": "La page CORS ne dit pas comment autoriser tous les domaines.",
    }
    agent, llm = make_agent([
        tool_call("creer_ticket", {**ticket, "priorite": "urgentissime"}),
        tool_call("creer_ticket", {**ticket, "priorite": "critique"}, call_id="appel-2"),
        answer("Ticket n°1 créé en priorité critique."),
    ])

    reply = agent.ask("Crée un ticket urgentissime sur les CORS.")

    rejected = tool_messages(llm.calls[1])[0]
    assert rejected["statut"] == "erreur"
    assert "priorite" in rejected["erreur"]
    store = TicketStore(indexed_settings.tickets_db)
    assert store.get(1)["priorite"] == "critique"
    assert reply == "Ticket n°1 créé en priorité critique."


def test_tool_call_rejected_by_the_provider_is_fed_back_to_the_llm(make_agent, indexed_settings):
    ticket = {
        "titre": "CORS : autoriser tous les domaines",
        "description": "La page CORS ne dit pas comment autoriser tous les domaines.",
    }
    agent, llm = make_agent([
        InvalidToolCallError("/titre : minLength: got 4, want 5"),
        tool_call("creer_ticket", ticket),
        answer("Ticket n°1 créé avec un titre complété."),
    ])

    reply = agent.ask("Crée un ticket intitulé « CORS ».")

    feedback = llm.calls[1]["messages"][-1]
    assert feedback["role"] == "system"
    assert "minLength" in feedback["content"]
    assert TicketStore(indexed_settings.tickets_db).get(1)["titre"] == ticket["titre"]
    assert reply == "Ticket n°1 créé avec un titre complété."
    assert events(agent) == [
        "question", "appel_outil_refuse", "llm", "outil", "llm", "reponse",
    ]


def test_llm_unavailable_gives_a_fallback_answer_and_the_session_goes_on(make_agent):
    agent, _ = make_agent([unavailable(), answer("De retour !")])

    first = agent.ask("Comment gérer les CORS ?")
    second = agent.ask("Et maintenant ?")

    assert first == UNAVAILABLE_MESSAGE
    assert second == "De retour !"
    assert events(agent) == [
        "question", "erreur_llm", "reponse_secours",
        "question", "llm", "reponse",
    ]
    error_step = agent.journal.read()[1]
    assert "APIConnectionError" in error_step["erreur"]


def test_llm_unavailable_after_a_tool_call(make_agent):
    agent, _ = make_agent([tool_call("rechercher_documentation", {"requete": "cors"}), unavailable()])

    assert agent.ask("Comment gérer les CORS ?") == UNAVAILABLE_MESSAGE
    assert events(agent) == ["question", "llm", "outil", "erreur_llm", "reponse_secours"]
