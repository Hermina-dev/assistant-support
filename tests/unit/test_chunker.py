import pytest

from ingestion import chunk_document, chunk_text, split_sections

PARAGRAPHS = "\n\n".join(f"Paragraph {number} " + "word " * 30 for number in range(12))


def test_split_sections_builds_heading_path_and_ignores_code_comments():
    text = (
        "# Security\n\nIntro.\n\n"
        "## OAuth2\n\n```python\n# not a heading\ntoken = 1\n```\n\n"
        "### Scopes\n\nDetails.\n\n"
        "## CORS\n\nOther."
    )

    sections = split_sections(text)

    assert [section["title"] for section in sections] == [
        "Security",
        "Security > OAuth2",
        "Security > OAuth2 > Scopes",
        "Security > CORS",
    ]
    assert "# not a heading" in sections[1]["text"]


def test_split_sections_skips_empty_sections():
    assert split_sections("# Title\n\n## Empty\n\n## Full\n\nText") == [
        {"title": "Title > Full", "text": "Text"}
    ]


def test_chunk_text_respects_size_and_leaves_no_empty_chunk():
    chunks = chunk_text(PARAGRAPHS, size=300, overlap=50)

    assert len(chunks) > 1
    assert all(0 < len(chunk) <= 300 for chunk in chunks)


def test_chunk_text_overlaps_consecutive_chunks():
    text = " ".join(f"w{number}" for number in range(400))

    chunks = chunk_text(text, size=200, overlap=40)

    for previous, current in zip(chunks, chunks[1:]):
        assert current.split()[0] in previous.split()


def test_chunk_text_covers_the_whole_text():
    text = " ".join(f"w{number}" for number in range(400))

    words = set(" ".join(chunk_text(text, size=150, overlap=30)).split())

    assert words == set(text.split())


def test_chunk_text_prefers_paragraph_boundaries():
    chunks = chunk_text(PARAGRAPHS, size=400, overlap=0)

    assert all(chunk.startswith("Paragraph") for chunk in chunks)


def test_chunk_text_cuts_text_without_separator():
    assert chunk_text("x" * 250, size=100, overlap=10) == ["x" * 100, "x" * 100, "x" * 70]


def test_short_text_gives_a_single_chunk():
    assert chunk_text("  short text  ", size=100, overlap=10) == ["short text"]


@pytest.mark.parametrize("size, overlap", [(0, 0), (100, 100), (100, -1)])
def test_chunk_text_rejects_invalid_parameters(size, overlap):
    with pytest.raises(ValueError):
        chunk_text("text", size=size, overlap=overlap)


def test_chunk_document_keeps_source_and_section():
    document = {"source": "guide/page.md", "text": "# Guide\n\n## Part\n\n" + PARAGRAPHS}

    chunks = chunk_document(document, size=300, overlap=30)

    assert len({chunk["id"] for chunk in chunks}) == len(chunks)
    assert chunks[0]["id"] == "guide/page.md#0"
    assert {chunk["source"] for chunk in chunks} == {"guide/page.md"}
    assert {chunk["section"] for chunk in chunks} == {"Guide > Part"}
