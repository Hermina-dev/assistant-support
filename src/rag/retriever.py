from ingestion import chunk_document


def text_to_embed(chunk):
    # Le titre de section porte souvent le sens du passage (« Optional
    # parameters »), d'où son ajout au texte vectorisé.
    return f"{chunk['section']}\n{chunk['text']}"


def build_index(documents, embedder, store, size, overlap):
    chunks = [chunk for document in documents for chunk in chunk_document(document, size, overlap)]
    store.reset()
    if chunks:
        store.add(
            ids=[chunk["id"] for chunk in chunks],
            texts=[chunk["text"] for chunk in chunks],
            embeddings=embedder.embed([text_to_embed(chunk) for chunk in chunks]),
            metadatas=[{"source": chunk["source"], "section": chunk["section"]} for chunk in chunks],
        )
    return len(chunks)


class Retriever:
    def __init__(self, embedder, store):
        self.embedder = embedder
        self.store = store

    def search(self, query, k):
        if not query.strip():
            raise ValueError("La requête de recherche est vide.")
        return self.store.query(self.embedder.embed([query])[0], k)
