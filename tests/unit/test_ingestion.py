import pytest

from ingestion import clean_markdown, load_documents
from settings import ROOT_DIR


def test_clean_markdown_removes_doc_syntax_and_keeps_content():
    raw = (
        "# Query Parameters { #query-parameters }\n\n"
        "Some <dfn title=\"converting\">\"parsing\"</dfn> here.\n\n"
        "{* ../../docs_src/query_params/tutorial001.py hl[9] *}\n\n\n\n"
        "/// tip\n\nKeep this tip.\n\n///\n\n"
        "```python\nprint('code kept')\n```"
    )

    cleaned = clean_markdown(raw)

    assert cleaned.startswith("# Query Parameters\n")
    assert "{ #query-parameters }" not in cleaned
    assert "docs_src" not in cleaned
    assert "///" not in cleaned
    assert "<dfn" not in cleaned and "\"parsing\"" in cleaned
    assert "Keep this tip." in cleaned
    assert "print('code kept')" in cleaned
    assert "\n\n\n" not in cleaned


def test_load_documents_reads_markdown_recursively(corpus_dir):
    (corpus_dir / "notes.txt").write_text("pas du markdown", encoding="utf-8")
    (corpus_dir / "vide.md").write_text("{* ../../docs_src/a.py *}\n", encoding="utf-8")

    documents = load_documents(corpus_dir)

    sources = [document["source"] for document in documents]
    assert sources == ["cors.md", "query-params.md", "security/oauth2.md"]
    assert all(document["text"] for document in documents)


def test_load_documents_fails_on_missing_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_documents(tmp_path / "absent")


def test_real_corpus_has_at_least_30_pages():
    documents = load_documents(ROOT_DIR / "data" / "corpus")

    assert len(documents) >= 30
