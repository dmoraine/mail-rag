"""Tests for FAISS store."""

import os
import tempfile
import pytest
from pathlib import Path

from mail_rag.config import Config
from mail_rag.embedder import Embedder
from mail_rag.storage.faiss_store import FaissStore


class TestFaissStore:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.config = Config()
        self.config.storage_dir = Path(self.tmpdir)
        self.embedder = Embedder("all-MiniLM-L6-v2")
        self.store = FaissStore(self.config, self.embedder)

    def test_empty_index(self):
        """Test search on empty index returns empty results."""
        results = self.store.search([1.0] * 384, top_k=5)
        assert results == []

    def test_add_and_search(self):
        """Test adding vectors and searching."""
        # Create some random embeddings
        embeddings = [[float(i) / 10] * 384 for i in range(5)]
        chunk_ids = [f"chunk_{i}" for i in range(5)]

        self.store.add_embeddings(embeddings, chunk_ids)
        assert self.store.index_size() == 5

        # Search for a similar vector
        query = [0.5] * 384
        results = self.store.search(query, top_k=3)

        assert len(results) <= 3
        # Results should be sorted by similarity (descending)
        scores = [r[0] for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_clear(self):
        """Test clearing the index."""
        embeddings = [[1.0] * 384]
        chunk_ids = ["chunk_0"]

        self.store.add_embeddings(embeddings, chunk_ids)
        assert self.store.index_size() == 1

        self.store.clear()
        assert self.store.index_size() == 0

    def test_save_and_load(self):
        """Test saving and loading the index."""
        embeddings = [[float(i) / 100] * 384 for i in range(3)]
        chunk_ids = [f"chunk_{i}" for i in range(3)]

        self.store.add_embeddings(embeddings, chunk_ids)
        self.store.save_index()

        # Create a new store and load
        store2 = FaissStore(self.config, self.embedder)
        loaded = store2.load_index()
        assert loaded is True
        assert store2.index_size() == 3
