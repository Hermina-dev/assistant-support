"""Commandes de bout en bout : ingestion, recherche, chat et démonstrations, LLM simulé."""

import json

import pytest

import main
from demo import CONVERSATIONS, END_MARKER, START_MARKER, update_readme
from fakes import ScriptedLLM, answer, tool_call
from rag import ChromaStore


def run_main(argv, settings, embedder, llm=None):
    main.main(argv, settings=settings, llm=llm, embedder=embedder)


def test_ingest_command_indexes_the_corpus(settings, embedder, capsys):
    run_main(["ingest"], settings, embedder)

    assert ChromaStore(settings.index_dir).count() == 4
    assert "3 pages découpées en 4 passages" in capsys.readouterr().out


def test_search_command_prints_the_best_passages(indexed_settings, embedder, capsys):
    run_main(["search", "CORS allow origins", "-k", "1"], indexed_settings, embedder)

    output = capsys.readouterr().out
    assert "cors.md — CORS" in output
    assert "query-params.md" not in output


def test_chat_command_answers_until_the_user_quits(indexed_settings, embedder, monkeypatch, capsys):
    questions = iter(["", "Bonjour", "quitter"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(questions))
    llm = ScriptedLLM([answer("Bonjour, que puis-je faire pour vous ?")])

    run_main(["chat"], indexed_settings, embedder, llm)

    assert "Assistant > Bonjour, que puis-je faire pour vous ?" in capsys.readouterr().out
    assert len(llm.calls) == 1


@pytest.mark.parametrize("interruption", [EOFError, KeyboardInterrupt])
def test_chat_stops_cleanly_on_interruption(make_agent, interruption):
    agent, _ = make_agent([])

    def read(prompt):
        raise interruption

    main.chat(agent, read)


def test_main_builds_the_real_llm_client_when_none_is_given(indexed_settings, embedder, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "quitter")

    run_main(["chat"], indexed_settings, embedder)


def test_unknown_command_is_rejected(settings, embedder):
    with pytest.raises(SystemExit):
        run_main(["supprimer"], settings, embedder)


def demo_replies():
    return [
        tool_call("rechercher_documentation", {"requete": "optional query parameter"}),
        answer("Mettez None par défaut. [source : query-params.md]"),
        tool_call("creer_ticket", {
            "titre": "Exemple pour le wiki",
            "description": "Ajouter l'exemple des paramètres optionnels au wiki.",
            "priorite": "haute",
        }),
        answer("Ticket n°1 créé."),
        tool_call("consulter_ticket", {"ticket_id": 1}),
        answer("Le ticket n°1 est ouvert."),
        answer("Je ne traite que FastAPI et les tickets."),
        tool_call("consulter_ticket", {"ticket_id": 9999}),
        answer("Le ticket n°9999 n'existe pas."),
        tool_call("creer_ticket", {
            "titre": "CORS",
            "description": "Autoriser tous les domaines n'est pas expliqué.",
            "priorite": "normale",
        }),
        tool_call("creer_ticket", {
            "titre": "CORS : autoriser tous les domaines",
            "description": "Autoriser tous les domaines n'est pas expliqué.",
            "priorite": "normale",
        }),
        answer("Le titre était trop court : ticket n°2 créé sous un titre complété."),
    ]


def test_demo_command_writes_conversations_and_logs_into_the_readme(
    indexed_settings, embedder, tmp_path, monkeypatch
):
    readme = tmp_path / "README.md"
    readme.write_text(f"# Projet\n\n{START_MARKER}\nancien\n{END_MARKER}\n\nFin\n", encoding="utf-8")
    monkeypatch.setattr(main, "ROOT_DIR", tmp_path)

    run_main(["demo"], indexed_settings, embedder, ScriptedLLM(demo_replies()))

    text = readme.read_text(encoding="utf-8")
    assert "ancien" not in text
    assert text.startswith("# Projet") and text.endswith("Fin\n")
    assert text.count("### Démonstration") == len(CONVERSATIONS)
    assert "**Assistant :** Le ticket n°9999 n'existe pas." in text
    records = [json.loads(line) for line in (tmp_path / "logs" / "demo.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len({record["session"] for record in records}) == len(CONVERSATIONS)
    assert any(record.get("statut") == "erreur" for record in records)


def test_update_readme_requires_the_markers(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("# Sans marqueurs\n", encoding="utf-8")

    with pytest.raises(ValueError):
        update_readme(readme, "contenu")
