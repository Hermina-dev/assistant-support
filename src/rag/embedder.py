from chromadb.utils.embedding_functions import DefaultEmbeddingFunction


class LocalEmbedder:
    """Modèle all-MiniLM-L6-v2 (ONNX) fourni par Chroma : aucune clé d'API."""

    def __init__(self, function=None):
        self._function = function or DefaultEmbeddingFunction()

    def embed(self, texts):
        return [[float(value) for value in vector] for vector in self._function(list(texts))]
