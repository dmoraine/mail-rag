"""SQLite storage backend for emails and metadata."""

import json
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from ..config import Config
from ..models import Email, Chunk
from .base import BaseStorage, StoreStats


class SqliteStore(BaseStorage):
    """SQLite storage for email metadata and chunks."""

    def __init__(self, config: Config):
        self.config = config
        self.db_path = config.storage_dir / config.db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Get a database connection with WAL mode for better concurrency."""
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initialize database schema."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS emails (
                email_id TEXT PRIMARY KEY,
                subject TEXT NOT NULL,
                sender TEXT NOT NULL,
                received_at TEXT NOT NULL,
                body TEXT,
                thread_id TEXT,
                has_attachments INTEGER DEFAULT 0,
                attachment_count INTEGER DEFAULT 0,
                tags TEXT DEFAULT '[]',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                email_id TEXT NOT NULL REFERENCES emails(email_id) ON DELETE CASCADE,
                chunk_index INTEGER NOT NULL,
                chunk_size INTEGER NOT NULL,
                text TEXT NOT NULL,
                embedding_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(email_id, chunk_index)
            );

            CREATE INDEX IF NOT EXISTS idx_chunks_email ON chunks(email_id);
            CREATE INDEX IF NOT EXISTS idx_emails_received ON emails(received_at);
        """)

        conn.commit()
        conn.close()

    def save_email(self, email: Email, chunks: List[Chunk]) -> str:
        """Save email with its chunks. Returns email_id."""
        email_id = email.id or self._generate_id(email)
        conn = self._get_connection()
        cursor = conn.cursor()

        # Insert email
        tags_json = json.dumps(email.tags) if email.tags else '[]'
        cursor.execute("""
            INSERT OR REPLACE INTO emails (
                email_id, subject, sender, received_at, body,
                thread_id, has_attachments, attachment_count, tags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            email_id,
            email.subject,
            email.sender,
            email.received_at.isoformat() if email.received_at else datetime.utcnow().isoformat(),
            email.body,
            email.thread_id,
            1 if email.has_attachments else 0,
            email.attachment_count,
            tags_json
        ))

        # Insert chunks
        for i, chunk in enumerate(chunks):
            chunk_id = chunk.chunk_id or hashlib.sha256(f"{email_id}_{i}".encode()).hexdigest()[:16]
            cursor.execute("""
                INSERT OR REPLACE INTO chunks (chunk_id, email_id, chunk_index, chunk_size, text)
                VALUES (?, ?, ?, ?, ?)
            """, (chunk_id, email_id, i, chunk.chunk_size, chunk.text))

        conn.commit()
        conn.close()
        return email_id

    def get_email(self, email_id: str) -> Optional[Email]:
        """Get email by ID."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM emails WHERE email_id = ?", (email_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return self._row_to_email(row)

    def get_recent_emails(self, days: int) -> List[Email]:
        """Get emails from last N days."""
        conn = self._get_connection()
        cursor = conn.cursor()
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()
        cursor.execute(
            "SELECT * FROM emails WHERE received_at >= ? ORDER BY received_at DESC",
            (since,)
        )
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_email(row) for row in rows]

    def get_chunks_for_email(self, email_id: str) -> List[Chunk]:
        """Get all chunks for an email."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM chunks WHERE email_id = ? ORDER BY chunk_index",
            (email_id,)
        )
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_chunk(row) for row in rows]

    def get_all_chunks(self) -> List[Chunk]:
        """Get all chunks for re-indexing."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM chunks ORDER BY email_id, chunk_index")
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_chunk(row) for row in rows]

    def get_all_emails(self) -> List[Email]:
        """Get all emails."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM emails ORDER BY received_at DESC")
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_email(row) for row in rows]

    def get_stats(self) -> StoreStats:
        """Get database statistics."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM emails")
        email_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM chunks")
        chunk_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM emails WHERE has_attachments = 1")
        attachment_count = cursor.fetchone()[0]

        conn.close()

        db_size = os.path.getsize(self.db_path) if self.db_path.exists() else 0
        faiss_path = self.config.storage_dir / self.config.faiss_index_path
        faiss_size = os.path.getsize(faiss_path) if faiss_path.exists() else 0

        return StoreStats(
            emails=email_count,
            chunks=chunk_count,
            attachments=attachment_count,
            db_size_mb=db_size / (1024 * 1024),
            faiss_size_mb=faiss_size / (1024 * 1024)
        )

    def _row_to_email(self, row) -> Email:
        """Convert a database row to an Email object."""
        tags = json.loads(row['tags']) if row['tags'] else []
        return Email(
            id=row['email_id'],
            subject=row['subject'],
            sender=row['sender'],
            received_at=datetime.fromisoformat(row['received_at']),
            body=row['body'],
            thread_id=row['thread_id'],
            has_attachments=bool(row['has_attachments']),
            attachment_count=row['attachment_count'],
            tags=tags
        )

    def _row_to_chunk(self, row) -> Chunk:
        """Convert a database row to a Chunk object."""
        return Chunk(
            chunk_id=row['chunk_id'],
            text=row['text'],
            email_id=row['email_id'],
            chunk_index=row['chunk_index'],
            chunk_size=row['chunk_size'],
            created_at=datetime.fromisoformat(row['created_at'])
        )

    def _generate_id(self, email: Email) -> str:
        """Generate a unique ID for an email."""
        import hashlib
        key = f"{email.sender}:{email.subject}:{email.received_at.isoformat()}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]
