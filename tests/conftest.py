import pytest

from fakes import CORPUS, FakeEmbedder, ScriptedLLM
from ingestion import load_documents
from main import build_agent
from rag import ChromaStore, Retriever, build_index
from settings import Settings
from tools import TicketStore


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def corpus_dir(tmp_path):
    directory = tmp_path / "corpus"
    for name, text in CORPUS.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return directory


@pytest.fixture
def settings(tmp_path, corpus_dir):
    settings = Settings()
    settings.corpus_dir = corpus_dir
    settings.index_dir = tmp_path / "index"
    settings.tickets_db = tmp_path / "tickets.db"
    settings.log_file = tmp_path / "logs" / "agent.jsonl"
    settings.chunk_size = 200
    settings.chunk_overlap = 20
    settings.max_iterations = 3
    return settings


@pytest.fixture
def indexed_settings(settings, embedder):
    store = ChromaStore(settings.index_dir)
    build_index(
        load_documents(settings.corpus_dir),
        embedder,
        store,
        settings.chunk_size,
        settings.chunk_overlap,
    )
    return settings


@pytest.fixture
def retriever(indexed_settings, embedder):
    return Retriever(embedder, ChromaStore(indexed_settings.index_dir))


@pytest.fixture
def ticket_store(tmp_path):
    return TicketStore(tmp_path / "tickets.db")


@pytest.fixture
def make_agent(indexed_settings, embedder):
    def make(replies):
        llm = ScriptedLLM(replies)
        return build_agent(indexed_settings, llm, embedder), llm

    return make
