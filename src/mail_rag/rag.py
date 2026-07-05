"""RAG search engine for querying ingested emails."""

import asyncio
from dataclasses import dataclass
from typing import List, Optional

from .config import Config
from .embedder import Embedder
from .models import Chunk, Email, SearchResult
from .storage.sqlite_store import SqliteStore
from .storage.faiss_store import FaissStore


class SearchEngine:
    """Search engine using FAISS + SQLite for semantic email search."""

    def __init__(self, config: Config):
        self.config = config
        self.embedder = Embedder(config.embedding_model)
        self.sqlite_store = SqliteStore(config)
        self.faiss_store = FaissStore(config, self.embedder)
        self._faiss_loaded = False

    def _load_faiss(self):
        """Load FAISS index if not already loaded."""
        if not self._faiss_loaded:
            self._faiss_loaded = self.faiss_store.load_index()

    def search(self, query: str, k: int = 5) -> List[SearchResult]:
        """
        Search emails semantically.

        Args:
            query: Search query
            k: Number of results to return

        Returns:
            List of SearchResult objects
        """
        self._load_faiss()

        if not self._faiss_loaded or self.faiss_store.index_size() == 0:
            return []

        # Embed the query
        query_embedding = self.embedder.embed_single(query)
        if not query_embedding:
            return []

        # Search FAISS
        faiss_results = self.faiss_store.search(query_embedding, top_k=k * 3)

        if not faiss_results:
            return []

        # Build results, filtering by similarity threshold
        results = []
        for score, chunk_id in faiss_results:
            # Cosine similarity from inner product (already normalized)
            if score < self.config.similarity_threshold:
                continue

            # Get chunk and email
            chunk = self.sqlite_store.get_chunks_for_email(chunk_id)
            if not chunk:
                continue

            chunk = chunk[0]  # We only store one chunk per ID
            email = self.sqlite_store.get_email(chunk.email_id)
            if not email:
                continue

            # Get surrounding context from the email
            context = self._get_context(email.body, chunk.text, max_chars=200)

            results.append(SearchResult(
                chunk=chunk,
                email=email,
                similarity=score,
                context=context
            ))

        # Sort by similarity (descending) and return top k
        results.sort(key=lambda r: r.similarity, reverse=True)
        return results[:k]

    def search_with_context(self, query: str, k: int = 5, context_chars: int = 500) -> List[dict]:
        """
        Search with full context for LLM consumption.

        Returns:
            List of dicts with email info and matched text
        """
        results = self.search(query, k=k)

        output = []
        for r in results:
            output.append({
                "email_id": r.email.id,
                "subject": r.email.subject,
                "sender": r.email.sender,
                "received_at": r.email.received_at.isoformat() if r.email.received_at else "",
                "similarity": r.similarity,
                "context": r.context
            })

        return output

    def _get_context(self, body: str, matched_text: str, max_chars: int = 200) -> str:
        """Extract surrounding context for a matched text."""
        if not body or not matched_text:
            return ""

        idx = body.find(matched_text)
        if idx == -1:
            return body[:max_chars]

        start = max(0, idx - 50)
        end = min(len(body), idx + len(matched_text) + 150)

        # Expand to whole lines
        if start > 0:
            start = body.rfind('\n', 0, start) + 1
        if end < len(body):
            end = body.find('\n', end) + 1 if body.find('\n', end) != -1 else end

        return body[start:end].strip()
