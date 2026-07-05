"""Email ingestion engine - orchestrates extraction, chunking, and embedding."""

import asyncio
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from .browser.cdp import CDPBrowser
from .chunker import TextChunker
from .config import Config
from .embedder import Embedder
from .models import Email
from .storage.sqlite_store import SqliteStore
from .storage.faiss_store import FaissStore


class IngestionEngine:
    """Orchestrates email ingestion pipeline."""

    def __init__(self, config: Config):
        self.config = config
        self.browser = CDPBrowser(config.cdp_url)
        self.chunker = TextChunker(config.chunk_size, config.chunk_overlap)
        self.embedder = Embedder(config.embedding_model)
        self.sqlite_store = SqliteStore(config)
        self.faiss_store = FaissStore(config, self.embedder)
        self._faiss_loaded = False

    def _load_faiss(self):
        """Load FAISS index if it exists."""
        if not self._faiss_loaded:
            self._faiss_loaded = self.faiss_store.load_index()

    async def ingest(self, days: int = 7) -> Dict[str, int]:
        """
        Ingest emails from the last N days.

        Args:
            days: Number of days to look back

        Returns:
            Dict with ingestion statistics
        """
        result = {
            "emails_ingested": 0,
            "attachments_downloaded": 0,
            "errors": []
        }

        # Connect to browser
        try:
            session = await self.browser.connect()
            if not session.is_authenticated:
                result["errors"].append("Browser not authenticated")
                return result
        except Exception as e:
            result["errors"].append(f"Failed to connect to browser: {e}")
            return result

        try:
            # Load FAISS index
            self._load_faiss()

            # List emails
            emails_data = await self.browser.list_emails()
            if not emails_data:
                result["errors"].append("No emails found")
                return result

            # Process each email
            for i, email_data in enumerate(emails_data):
                try:
                    # Read email
                    email_content = await self.browser.read_email(i)
                    if not email_content:
                        continue

                    # Create Email object
                    email = Email(
                        subject=email_content.get("subject", "No Subject"),
                        sender=email_content.get("sender", "Unknown"),
                        received_at=email_content.get("received_at", datetime.utcnow()),
                        body=email_content.get("body", ""),
                        id=email_content.get("id"),
                        has_attachments=email_content.get("has_attachments", False),
                        attachment_count=len(email_content.get("attachments", []))
                    )

                    # Chunk the email
                    chunks = self.chunker.chunk_email(
                        email.id or f"email_{i}",
                        email.body,
                        email.subject
                    )

                    if not chunks:
                        continue

                    # Embed chunks
                    chunk_texts = [chunk.text for chunk in chunks]
                    embeddings = self.embedder.embed(chunk_texts)

                    # Save to SQLite
                    self.sqlite_store.save_email(email, chunks)

                    # Add to FAISS
                    chunk_ids = [chunk.chunk_id for chunk in chunks]
                    self.faiss_store.add_embeddings(embeddings, chunk_ids)
                    self._faiss_loaded = True

                    result["emails_ingested"] += 1

                except Exception as e:
                    result["errors"].append(f"Error processing email {i}: {e}")

            # Save FAISS index
            if self._faiss_loaded:
                self.faiss_store.save_index()

        finally:
            await self.browser.disconnect()

        return result

    async def refresh_index(self) -> Dict[str, int]:
        """
        Refresh the FAISS index (re-embed all chunks).

        Returns:
            Dict with re-indexing statistics
        """
        result = {"chunks_reindexed": 0}

        # Clear existing index
        self.faiss_store.clear()
        self._faiss_loaded = False

        # Get all chunks
        all_chunks = self.sqlite_store.get_all_chunks()
        if not all_chunks:
            return result

        # Batch embed chunks
        batch_size = 100
        for i in range(0, len(all_chunks), batch_size):
            batch = all_chunks[i:i + batch_size]
            chunk_texts = [chunk.text for chunk in batch]
            chunk_ids = [chunk.chunk_id for chunk in batch]

            embeddings = self.embedder.embed(chunk_texts)
            self.faiss_store.add_embeddings(embeddings, chunk_ids)
            result["chunks_reindexed"] += len(batch)

        # Save updated index
        self.faiss_store.save_index()
        self._faiss_loaded = True

        return result
