import re
from pathlib import Path

INCLUDE_DIRECTIVE = re.compile(r"^\{\*.*\*\}[ \t]*$", re.MULTILINE)
ADMONITION_MARKER = re.compile(r"^///.*$", re.MULTILINE)
HEADING_ANCHOR = re.compile(r"[ \t]*\{[ \t]*#[\w-]+[ \t]*\}")
HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
EXTRA_BLANK_LINES = re.compile(r"\n{3,}")


def clean_markdown(text):
    text = INCLUDE_DIRECTIVE.sub("", text)
    text = ADMONITION_MARKER.sub("", text)
    text = HEADING_ANCHOR.sub("", text)
    text = HTML_TAG.sub("", text)
    return EXTRA_BLANK_LINES.sub("\n\n", text).strip()


def load_documents(corpus_dir):
    corpus_dir = Path(corpus_dir)
    if not corpus_dir.is_dir():
        raise FileNotFoundError(f"Corpus introuvable : {corpus_dir}")
    documents = []
    for path in sorted(corpus_dir.rglob("*.md")):
        text = clean_markdown(path.read_text(encoding="utf-8"))
        if text:
            source = path.relative_to(corpus_dir).as_posix()
            documents.append({"source": source, "text": text})
    return documents
