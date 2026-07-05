---
name: mail-rag
description: Local RAG pipeline for Outlook email ingestion and semantic search using FAISS and SQLite.
tags: [email, rag, faiss, sqlite, cdp, outlook, embedding]
---

# mail-rag

## Purpose
Local email ingestion and semantic search pipeline. Connects to Outlook Web App via Chrome DevTools Protocol (CDP), extracts emails, chunks content, generates embeddings using sentence-transformers, and stores results in SQLite (metadata) + FAISS (vectors) for fast semantic search.

## Project Layout
```
~/Dev/mail-rag/
├── SKILL.md                      # This file
├── pyproject.toml                # Dependencies & uv/pip config
├── .env.example                  # Config template
├── .gitignore
├── README.md
│
├── src/mail_rag/                 # Main package
│   ├── __init__.py
│   ├── cli.py                    # Entry point — Typer CLI
│   ├── config.py                 # .env loading, Config dataclass
│   ├── models.py                 # Dataclasses: Email, Chunk, SearchResult
│   ├── chunker.py                # TextChunker — paragraph/sentence-aware splitting
│   ├── embedder.py               # Embedder — sentence-transformers wrapper
│   ├── ingest.py                 # IngestionEngine — orchestrates extraction → chunk → embed
│   ├── rag.py                    # SearchEngine — FAISS lookup + SQLite join
│   │
│   ├── browser/                  # Email extraction
│   │   ├── base.py               # BaseBrowser ABC + BrowserSession
│   │   └── cdp.py                # CDPBrowser — Chrome DevTools Protocol client
│   │
│   └── storage/                  # Persistence
│       ├── base.py               # BaseStorage ABC
│       ├── sqlite_store.py       # SqliteStore — metadata (emails, chunks)
│       └── faiss_store.py        # FaissStore — vector similarity index
│
├── tests/
│   ├── test_chunker.py
│   └── test_faiss_store.py
│
└── storage/                      # Runtime data (gitignored)
    ├── emails.db                 # SQLite database
    └── vectors.faiss             # FAISS index
```

## Quick Start
```bash
cd ~/Dev/mail-rag
uv sync              # or: pip install -e .
cp .env.example .env # edit CDP_URL if needed (default works for Brave)

mail-rag ingest      # Extract & embed last 7 days
mail-rag search "meeting notes"  # Semantic search
mail-rag stats       # Show storage stats
```

## CLI Commands

| Command | Description | Key Options |
|---------|-------------|-------------|
| `mail-rag ingest` | Extract emails from Outlook → chunk → embed → store | `--days N` (default 7), `--storage-dir PATH` |
| `mail-rag search <query>` | Semantic search across ingested emails | `--top-k N` (default 5), `--threshold F` (default 0.3) |
| `mail-rag list` | List ingested emails | `--days N` (default 30) |
| `mail-rag stats` | Show database/vector stats | — |
| `mail-rag refresh` | Re-embed all chunks (after model change) | — |

## Architecture

```
Outlook Web App (Brave)
        │
        ▼  (Chrome DevTools Protocol, WebSocket on port 9222)
  CDPBrowser (browser/cdp.py)
        │  extracts email list + body via DOM scraping
        ▼
  TextChunker (chunker.py)
        │  splits by paragraphs → sentences → words, with overlap
        ▼
  Embedder (embedder.py)
        │  sentence-transformers → 384-dim normalized vectors
        ▼
  ┌───────────────┬───────────────┐
  │  SqliteStore  │  FaissStore   │
  │  (metadata)   │  (vectors)    │
  └───────────────┴───────────────┘
```

## Key Components

### Browser Extraction (`browser/cdp.py`)
- Connects to Chrome DevTools Protocol via WebSocket
- Uses `Runtime.evaluate` + `Runtime.awaitPromise` for async JS
- Scrapes DOM to extract email list (from Outlook Web App)
- Requires Brave browser with port 9222 accessible
- Session authentication is browser-managed (no OAuth code needed)
- **CDP URL**: `ws://127.0.0.1:9222/devtools/page/TAB_ID`

### Chunking (`chunker.py`)
- `TextChunker(chunk_size=512, overlap=50)` — configurable
- Splits on paragraph boundaries first, then sentence boundaries, then word boundaries with overlap
- Generates deterministic `chunk_id` via SHA256 of `(email_id, index, text[:50])`
- Returns `List[Chunk]` with chunk_id, email_id, text, chunk_size, chunk_index

### Embedding (`embedder.py`)
- `Embedder(model_name="all-MiniLM-L6-v2")` — 384 dimensions, ~80MB
- Lazy-loads model on first use
- `embed(texts)` returns `List[List[float]]` (L2-normalized)
- `embed_single(text)` returns single vector for search queries

### Storage
- **SQLite** (`storage/sqlite_store.py`): Stores email metadata (subject, sender, date, body) and chunk text. Uses WAL mode for concurrency.
- **FAISS** (`storage/faiss_store.py`): `IndexFlatIP` (inner product on normalized vectors = cosine similarity). Saves to `vectors.faiss` + `vectors.json` (id mapping).

### Search Engine (`rag.py`)
- `SearchEngine.search(query, k=5)` → `List[SearchResult]`
- Embeds query → FAISS nearest-neighbor lookup → filters by similarity threshold
- Joins with SQLite to get full email context
- Returns `SearchResult(chunk, email, similarity, context)` with surrounding text

## Configuration (`.env` or `config.py`)

| Variable | Default | Description |
|----------|---------|-------------|
| `CDP_URL` | `ws://127.0.0.1:9222/devtools/page/TAB_ID` | Chrome DevTools Protocol URL |
| `STORAGE_DIR` | `./storage` | Directory for SQLite + FAISS files |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers model name |
| `TOP_K` | `5` | Number of search results |
| `SIMILARITY_THRESHOLD` | `0.3` | Minimum cosine similarity for results |

## Data Models (`models.py`)

```python
@dataclass
class Email:
    id: str           # Unique email identifier
    subject: str
    sender: str
    received_at: datetime
    body: str
    thread_id: Optional[str]
    has_attachments: bool = False
    attachment_count: int = 0
    tags: List[str] = field(default_factory=list)

@dataclass
class Chunk:
    chunk_id: str     # SHA256-based unique ID
    text: str
    email_id: str     # FK to Email.id
    chunk_index: int
    chunk_size: int
    created_at: datetime

@dataclass
class SearchResult:
    chunk: Chunk
    email: Email
    similarity: float
    context: str      # Surrounding text for LLM consumption
```

## Common Tasks for an Agent

### Ingest new emails
```bash
mail-rag ingest --days 14
```

### Search for something
```bash
mail-rag search "Q3 budget meeting" --top-k 10
```

### Change embedding model
Edit `.env`: `EMBEDDING_MODEL=paraphrase-mpnet-base-v2`
Then: `mail-rag refresh`

### Find Outlook tab ID
```bash
curl http://127.0.0.1:9222/json/list | jq '.[].title'
```

### Troubleshoot CDP connection
```bash
# Is Brave running?
ps aux | grep -i brave

# Is CDP port accessible?
curl http://127.0.0.1:9222/json/version

# List available tabs
curl http://127.0.0.1:9222/json/list | jq '.[].title'
```

### Add a new browser backend
1. Subclass `BaseBrowser` in `browser/base.py`
2. Implement `connect()`, `list_emails()`, `read_email()`
3. Add to CLI in `cli.py`

## Testing
```bash
uv run pytest tests/ -v
```

## Dependencies
- `typer` — CLI framework
- `rich` — Terminal formatting
- `python-dotenv` — .env loading
- `websockets` — CDP WebSocket client
- `sentence-transformers` — Local embeddings
- `faiss-cpu` — Vector similarity search
- `numpy` — Array operations
- `pytest` + `ruff` — Testing and linting
