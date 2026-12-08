import re

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
WHITESPACE = re.compile(r"\s+")
CODE_FENCE = "```"


def split_sections(text):
    sections = []
    titles = []
    lines = []
    in_code = False
    for line in text.splitlines():
        if line.lstrip().startswith(CODE_FENCE):
            in_code = not in_code
        heading = None if in_code else HEADING.match(line)
        if heading:
            add_section(sections, titles, lines)
            level = len(heading.group(1))
            titles = titles[:level - 1] + [heading.group(2)]
            lines = []
        else:
            lines.append(line)
    add_section(sections, titles, lines)
    return sections


def add_section(sections, titles, lines):
    body = "\n".join(lines).strip()
    if body:
        sections.append({"title": " > ".join(titles), "text": body})


def chunk_text(text, size, overlap):
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError("Il faut 0 <= chevauchement < taille.")
    text = text.strip()
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            end = best_cut(text, start + overlap + 1, end)
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = word_start(text, end - overlap, end)
    return chunks


def best_cut(text, lower, upper):
    # Couper sur un paragraphe, sinon sur un espace, évite de trancher un mot
    # ou une ligne de code en deux.
    for separator in ("\n\n", "\n", " "):
        position = text.rfind(separator, lower, upper)
        if position != -1:
            return position
    return upper


def word_start(text, lower, upper):
    if lower == 0 or text[lower - 1].isspace():
        return lower
    match = WHITESPACE.search(text, lower, upper)
    return match.end() if match else lower


def chunk_document(document, size, overlap):
    chunks = []
    for section in split_sections(document["text"]):
        for piece in chunk_text(section["text"], size, overlap):
            chunks.append({
                "id": f"{document['source']}#{len(chunks)}",
                "source": document["source"],
                "section": section["title"],
                "text": piece,
            })
    return chunks
