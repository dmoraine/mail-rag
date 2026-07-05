"""Text chunking for email content."""

import hashlib
from datetime import datetime
from typing import List

from .models import Chunk


class TextChunker:
    """Splits text into overlapping chunks for embedding."""

    def __init__(self, chunk_size: int = 512, overlap: int = 50):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_email(self, email_id: str, body: str, subject: str = "") -> List[Chunk]:
        """Split an email body into chunks."""
        if not body or not body.strip():
            return []

        text = f"{subject}\n\n{body}" if subject else body
        text = self._clean_text(text)
        if not text.strip():
            return []

        return self._create_chunks(text, email_id)

    def _clean_text(self, text: str) -> str:
        import re
        return re.sub(r'\s+', ' ', text).strip()

    def _create_chunks(self, text: str, email_id: str) -> List[Chunk]:
        """Create chunks respecting paragraph and sentence boundaries."""
        chunks = []
        current = ""
        chunk_index = 0

        for paragraph in text.split('\n\n'):
            paragraph = paragraph.strip()
            if not paragraph:
                continue

            if len(paragraph) <= self.chunk_size:
                if current and len(current) + len(paragraph) + 2 <= self.chunk_size:
                    current += "\n\n" + paragraph
                else:
                    if current:
                        chunks.append(self._make_chunk(email_id, current, chunk_index))
                        chunk_index += 1
                    current = paragraph
            else:
                for sentence in self._split_sentences(paragraph):
                    sentence = sentence.strip()
                    if not sentence:
                        continue

                    if len(sentence) <= self.chunk_size:
                        if current and len(current) + len(sentence) + 1 <= self.chunk_size:
                            current += " " + sentence
                        else:
                            if current:
                                chunks.append(self._make_chunk(email_id, current, chunk_index))
                                chunk_index += 1
                            current = sentence
                    else:
                        for word_chunk in self._split_by_words(sentence):
                            if current and len(current) + len(word_chunk) + 1 <= self.chunk_size:
                                current += " " + word_chunk
                            else:
                                if current:
                                    chunks.append(self._make_chunk(email_id, current, chunk_index))
                                    chunk_index += 1
                                current = word_chunk

        if current:
            chunks.append(self._make_chunk(email_id, current, chunk_index))

        return chunks

    def _make_chunk(self, email_id: str, text: str, index: int) -> Chunk:
        chunk_id = hashlib.sha256(f"{email_id}:{index}:{text[:50]}".encode()).hexdigest()[:16]
        return Chunk(
            chunk_id=chunk_id,
            text=text,
            email_id=email_id,
            chunk_index=index,
            chunk_size=len(text),
            created_at=datetime.utcnow(),
        )

    def _split_sentences(self, text: str) -> List[str]:
        import re
        return [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]

    def _split_by_words(self, text: str) -> List[str]:
        words = text.split()
        if not words:
            return []

        chunks = []
        current = []
        current_size = 0

        for word in words:
            word_size = len(word) + 1
            if current_size + word_size > self.chunk_size:
                if current:
                    chunks.append(" ".join(current))
                    # Keep overlap
                    overlap_words = []
                    overlap_size = 0
                    for w in reversed(current):
                        if overlap_size + len(w) + 1 <= self.overlap:
                            overlap_words.insert(0, w)
                            overlap_size += len(w) + 1
                        else:
                            break
                    current = overlap_words
                    current_size = overlap_size
                current.append(word)
                current_size = len(word)
            else:
                current.append(word)
                current_size += word_size

        if current:
            chunks.append(" ".join(current))
        return chunks
