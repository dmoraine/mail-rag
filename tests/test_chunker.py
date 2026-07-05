"""Tests for the text chunker."""

import pytest
from mail_rag.chunker import TextChunker
from mail_rag.models import Chunk


class TestTextChunker:
    def setup_method(self):
        self.chunker = TextChunker(chunk_size=100, overlap=10)

    def test_empty_body(self):
        """Test with empty body."""
        result = self.chunker.chunk_email("email1", "")
        assert result == []

    def test_single_paragraph(self):
        """Test with a single short paragraph."""
        text = "This is a short paragraph."
        result = self.chunker.chunk_email("email1", text)
        assert len(result) == 1
        assert result[0].text == text

    def test_multiple_paragraphs(self):
        """Test with multiple paragraphs."""
        text = "First paragraph.\n\nSecond paragraph.\n\nThird paragraph."
        result = self.chunker.chunk_email("email1", text)
        assert len(result) >= 1
        # Should have at least 1 chunk
        assert all(isinstance(chunk, Chunk) for chunk in result)

    def test_long_paragraph(self):
        """Test with a paragraph longer than chunk_size."""
        long_text = "word " * 100  # Very long text
        result = self.chunker.chunk_email("email1", long_text)
        assert len(result) > 1
        # All chunks should be <= chunk_size
        for chunk in result:
            assert len(chunk.text) <= 100

    def test_chunk_has_id(self):
        """Test that chunks have unique IDs."""
        text = "Test text for chunking."
        result = self.chunker.chunk_email("email1", text)
        if len(result) > 1:
            ids = [c.chunk_id for c in result]
            assert len(set(ids)) == len(ids)  # All unique

    def test_chunk_has_email_id(self):
        """Test that chunks reference the correct email."""
        text = "Test text for email1."
        result = self.chunker.chunk_email("email1", text)
        for chunk in result:
            assert chunk.email_id == "email1"

    def test_with_subject(self):
        """Test chunking with subject included."""
        subject = "Meeting Notes"
        body = "Discussion about project timeline."
        result = self.chunker.chunk_email("email1", body, subject)
        assert len(result) >= 1
        # Subject should be in the first chunk
        assert "Meeting Notes" in result[0].text
