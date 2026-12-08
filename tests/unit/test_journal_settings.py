import json

from agent import Journal
from agent.journal import MAX_LOGGED_CHARS, readable_arguments, shorten
from agent.loop import recent_turns
from settings import ROOT_DIR, Settings


def test_journal_writes_one_json_line_per_event(tmp_path):
    journal = Journal(tmp_path / "logs" / "agent.jsonl", "s1")

    journal.write("outil", outil="creer_ticket", duree_ms=1.5)
    journal.write("reponse", contenu="Ticket créé ✔")

    lines = (tmp_path / "logs" / "agent.jsonl").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    assert [record["evenement"] for record in records] == ["outil", "reponse"]
    assert records[0]["session"] == "s1"
    assert records[0]["outil"] == "creer_ticket"
    assert "horodatage" in records[0]
    assert "Ticket créé ✔" in lines[1]


def test_journal_reads_only_its_own_session(tmp_path):
    path = tmp_path / "agent.jsonl"
    Journal(path, "autre").write("question", contenu="a")
    journal = Journal(path, "moi")
    journal.write("question", contenu="b")

    assert [record["contenu"] for record in journal.read()] == ["b"]


def test_journal_read_without_file_is_empty(tmp_path):
    assert Journal(tmp_path / "absent.jsonl", "s").read() == []


def test_shorten_keeps_small_values_and_truncates_large_ones():
    assert shorten({"a": 1}) == {"a": 1}

    long_value = shorten({"texte": "x" * 5000})

    assert isinstance(long_value, str)
    assert len(long_value) == MAX_LOGGED_CHARS + 1
    assert long_value.endswith("…")


def test_readable_arguments_decodes_json_when_possible():
    assert readable_arguments('{"ticket_id": 3}') == {"ticket_id": 3}
    assert readable_arguments("{cassé") == "{cassé"
    assert readable_arguments(None) is None


def test_recent_turns_keeps_whole_turns():
    history = [
        {"role": "user", "content": "1"},
        {"role": "assistant", "content": "r1"},
        {"role": "user", "content": "2"},
        {"role": "assistant", "content": "", "tool_calls": []},
        {"role": "tool", "content": "{}"},
        {"role": "assistant", "content": "r2"},
        {"role": "user", "content": "3"},
    ]

    assert recent_turns(history, 5) == history
    assert recent_turns(history, 2) == history[2:]
    assert recent_turns(history, 1) == history[6:]


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "modele-de-test")
    monkeypatch.setenv("MAX_ITERATIONS", "7")
    monkeypatch.setenv("TICKETS_DB", "autre/tickets.db")

    settings = Settings()

    assert settings.llm_model == "modele-de-test"
    assert settings.max_iterations == 7
    assert settings.tickets_db == ROOT_DIR / "autre" / "tickets.db"


def test_settings_load_the_versioned_system_prompt(monkeypatch):
    monkeypatch.delenv("PROMPT_FILE", raising=False)

    prompt = Settings().system_prompt()

    assert "rechercher_documentation" in prompt
    assert "hors périmètre" in prompt
