# mail-rag

Local RAG pipeline for Outlook email ingestion and semantic search.

## Features

- 📧 Extract emails from Outlook Web App via Chrome DevTools Protocol (CDP)
- 📝 Chunk and embed email content using sentence-transformers
- 🔍 Semantic search with FAISS + SQLite
- 💻 Local-first: no cloud dependencies for embeddings
- 🎯 Typer CLI for easy interaction

## Installation

```bash
cd ~/Dev/mail-rag
pip install -e .
```

## Configuration

Copy `.env.example` to `.env` and adjust if needed:

```bash
cp .env.example .env
```

Key configuration:
- `CDP_URL`: Browser DevTools Protocol URL (default: `ws://127.0.0.1:9222/devtools/page/1C869D3D588DF2F64240BE6780AC8C10`)
- `STORAGE_DIR`: Where to store the database and vectors (default: `~/Dev/mail-rag/storage`)
- `EMBEDDING_MODEL`: sentence-transformers model (default: `all-MiniLM-L6-v2`)

## Usage

### Ingest emails

```bash
mail-rag ingest --days 7
```

This will:
1. Connect to your browser via CDP
2. Extract emails from the inbox
3. Chunk and embed the content
4. Store in SQLite + FAISS

### Search emails

```bash
mail-rag search "meeting next week"
```

### List recent emails

```bash
mail-rag list --days 30
```

### View statistics

```bash
mail-rag stats
```

### Refresh index

Re-embed all chunks (useful after changing embedding model):

```bash
mail-rag refresh
```

## Architecture

```
Outlook Web App
       ↓ (CDP)
mail-rag Browser Extractor
       ↓
Text Chunker (paragraph/sentence-aware)
       ↓
Embedding Model (sentence-transformers)
       ↓
┌──────────────┬──────────────┐
│   SQLite     │    FAISS     │
│  (metadata)  │ (vectors)    │
└──────────────┴──────────────┘
```

## Development

```bash
cd ~/Dev/mail-rag
pip install -e ".[dev]"
pytest tests/
```

## License

MIT
