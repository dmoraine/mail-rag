"""Abstract storage interfaces."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

from ..models import Email, Chunk


@dataclass
class StoreStats:
    """Database statistics."""
    emails: int = 0
    chunks: int = 0
    attachments: int = 0
    db_size_mb: float = 0.0
    faiss_size_mb: float = 0.0


class BaseStorage(ABC):
    """Abstract storage backend."""

    @abstractmethod
    def save_email(self, email: Email, chunk_ids: List[str]) -> str:
        """Save email with its chunks. Returns email_id."""
        pass

    @abstractmethod
    def get_email(self, email_id: str) -> Optional[Email]:
        """Get email by ID."""
        pass

    @abstractmethod
    def get_recent_emails(self, days: int) -> List[Email]:
        """Get emails from last N days."""
        pass

    @abstractmethod
    def get_chunks_for_email(self, email_id: str) -> List[Chunk]:
        """Get all chunks for an email."""
        pass

    @abstractmethod
    def get_stats(self) -> StoreStats:
        """Get database statistics."""
        pass
