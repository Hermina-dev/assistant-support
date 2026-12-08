import chromadb
from chromadb.config import Settings as ChromaSettings

COLLECTION = "documentation"


class ChromaStore:
    def __init__(self, path, collection_name=COLLECTION):
        self._client = chromadb.PersistentClient(
            path=str(path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._name = collection_name

    def _collection(self):
        return self._client.get_or_create_collection(
            self._name, metadata={"hnsw:space": "cosine"}
        )

    def reset(self):
        existing = {collection.name for collection in self._client.list_collections()}
        if self._name in existing:
            self._client.delete_collection(self._name)

    def add(self, ids, texts, embeddings, metadatas):
        self._collection().add(
            ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas
        )

    def count(self):
        return self._collection().count()

    def query(self, embedding, k):
        collection = self._collection()
        if collection.count() == 0:
            return []
        result = collection.query(query_embeddings=[embedding], n_results=k)
        rows = zip(result["documents"][0], result["metadatas"][0], result["distances"][0])
        return [
            {
                "source": metadata["source"],
                "section": metadata["section"],
                "texte": text,
                "score": round(1 - distance, 3),
            }
            for text, metadata, distance in rows
        ]
