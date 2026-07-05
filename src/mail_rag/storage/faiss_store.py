"""FAISS vector store for embeddings."""

import json
import os
from typing import List, Optional, Tuple

import faiss
import numpy as np

from ..config import Config
from ..models import Chunk
from .base import BaseStorage


class FaissStore:
    """FAISS store for vector similarity search."""

    def __init__(self, config: Config, embedder):
        self.config = config
        self.embedder = embedder
        self.index_path = config.storage_dir / config.faiss_index_path
        self._index = None
        self._id_map = {}  # faiss_id -> chunk_id
        self._chunk_texts = {}  # chunk_id -> Chunk

    def load_index(self):
        """Load FAISS index from disk."""
        if os.path.exists(self.index_path):
            self._index = faiss.read_index(str(self.index_path))
            # Load id map
            map_path = str(self.index_path).replace('.faiss', '.json')
            if os.path.exists(map_path):
                with open(map_path, 'r') as f:
                    self._id_map = json.load(f)
            return True
        return False

    def save_index(self):
        """Save FAISS index to disk."""
        if self._index is not None:
            faiss.write_index(self._index, str(self.index_path))
            # Save id map
            map_path = str(self.index_path).replace('.faiss', '.json')
            with open(map_path, 'w') as f:
                json.dump(self._id_map, f)

    def add_embeddings(self, embeddings: List[List[float]], chunk_ids: List[str]):
        """Add new embeddings to the index."""
        if not embeddings:
            return

        embeddings_array = np.array(embeddings, dtype=np.float32)

        if self._index is None:
            # Create new index
            dim = embeddings_array.shape[1]
            self._index = faiss.IndexFlatIP(dim)  # Inner product (cosine since normalized)
            self._index.is_trained = True

        # Add to index
        start_id = self._index.ntotal
        self._index.add(embeddings_array)

        # Update id map
        for i, chunk_id in enumerate(chunk_ids):
            self._id_map[start_id + i] = chunk_id
            self._chunk_texts[chunk_id] = None  # Will be set when needed

    def search(self, query_embedding: List[float], top_k: int = 5) -> List[Tuple[float, str]]:
        """Search for similar embeddings."""
        if self._index is None:
            return []

        query_array = np.array([query_embedding], dtype=np.float32)
        scores, ids = self._index.search(query_array, min(top_k, self._index.ntotal))

        results = []
        for score, idx in zip(scores[0], ids[0]):
            if idx < 0:  # No result
                continue
            chunk_id = self._id_map.get(idx)
            if chunk_id:
                results.append((float(score), chunk_id))

        return results

    def get_chunk(self, chunk_id: str) -> Optional[Chunk]:
        """Get chunk by ID."""
        return self._chunk_texts.get(chunk_id)

    def clear(self):
        """Clear the index."""
        self._index = None
        self._id_map = {}
        self._chunk_texts = {}
        if os.path.exists(self.index_path):
            os.remove(self.index_path)
        map_path = str(self.index_path).replace('.faiss', '.json')
        if os.path.exists(map_path):
            os.remove(map_path)

    def index_size(self) -> int:
        """Get the number of vectors in the index."""
        if self._index is None:
            return 0
        return self._index.ntotal
