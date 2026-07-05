"""Embedding model for text chunks."""

import os
from typing import List

from sentence_transformers import SentenceTransformer


class Embedder:
    """Local embedding model using sentence-transformers."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None

    @property
    def model(self) -> SentenceTransformer:
        """Lazy-load the embedding model."""
        if self._model is None:
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed(self, texts: List[str]) -> List[List[float]]:
        """
        Embed a list of texts.

        Args:
            texts: List of text strings to embed

        Returns:
            List of embedding vectors
        """
        if not texts:
            return []

        embeddings = self.model.encode(
            texts,
            convert_to_numpy=False,
            normalize_embeddings=True
        )

        return [emb.tolist() for emb in embeddings]

    def embed_single(self, text: str) -> List[float]:
        """Embed a single text."""
        embeddings = self.embed([text])
        return embeddings[0] if embeddings else []

    @property
    def embedding_dim(self) -> int:
        """Get the embedding dimension."""
        return self.model.get_sentence_embedding_dimension()
