import pytest

from fakes import FakeEmbedder
from ingestion import load_documents
from rag import ChromaStore, LocalEmbedder, Retriever, build_index, text_to_embed


def test_search_returns_the_relevant_page_first(retriever):
    passages = retriever.search("optional query parameter default None", k=2)

    assert passages[0]["source"] == "query-params.md"
    assert passages[0]["section"] == "Query Parameters > Optional parameters"
    assert set(passages[0]) == {"source", "section", "texte", "score"}
    assert passages[0]["score"] >= passages[1]["score"]


def test_search_limits_results_to_k(retriever):
    assert len(retriever.search("FastAPI", k=1)) == 1


def test_search_rejects_empty_query(retriever):
    with pytest.raises(ValueError):
        retriever.search("   ", k=3)


def test_search_on_empty_index_returns_nothing(tmp_path):
    retriever = Retriever(FakeEmbedder(), ChromaStore(tmp_path / "index"))

    assert retriever.search("anything", k=3) == []


def test_rebuilding_the_index_replaces_previous_passages(settings, embedder):
    store = ChromaStore(settings.index_dir)
    documents = load_documents(settings.corpus_dir)

    first = build_index(documents, embedder, store, 200, 20)
    second = build_index(documents[:1], embedder, store, 200, 20)

    assert first > second
    assert store.count() == second


def test_build_index_handles_empty_corpus(tmp_path, embedder):
    store = ChromaStore(tmp_path / "index")

    assert build_index([], embedder, store, 200, 20) == 0
    assert store.count() == 0


def test_text_to_embed_prefixes_the_section_title():
    chunk = {"section": "CORS", "text": "Use CORSMiddleware."}

    assert text_to_embed(chunk) == "CORS\nUse CORSMiddleware."


def test_local_embedder_returns_plain_float_lists():
    def fake_onnx_model(texts):
        return [[1, 2.5] for _ in texts]

    vectors = LocalEmbedder(fake_onnx_model).embed(("a", "b"))

    assert vectors == [[1.0, 2.5], [1.0, 2.5]]
    assert all(isinstance(value, float) for value in vectors[0])
