# RTL Verification AI Agent

An MVP AI assistant for RTL design verification engineers. It ingests verification-related documents (IP specs, CTS scripts, SVA libraries, customer RTL, and errata), stores them in a local vector database, and answers questions using retrieval-augmented generation with the OpenAI Agents SDK.

## Features

- **Document ingestion** — Chunk and embed files from `data/`, with metadata by document type.
- **Semantic search** — Query ChromaDB with `text-embedding-3-small` embeddings.
- **Agent chat** — An RTL verification agent searches docs before answering and cites sources.
- **Web UI** — Simple chat interface served at `/`.

## Prerequisites

- Python 3.10+
- An [OpenAI API key](https://platform.openai.com/api-keys) with access to embeddings and chat models used by the Agents SDK

## Setup

1. **Clone and enter the project**

   ```bash
   cd ai-agent-mvp
   ```

2. **Create a virtual environment and install dependencies**

   ```bash
   python -m venv .venv
   .venv\Scripts\activate          # Windows
   # source .venv/bin/activate     # macOS/Linux

   pip install fastapi uvicorn openai chromadb pypdf python-dotenv openai-agents
   ```

3. **Configure environment variables**

   Create a `.env` file in the project root:

   ```env
   OPENAI_API_KEY=sk-your-key-here
   ```

   The app loads `.env` from the project root first, then `.venv/.env` if present.

## Running the app

Start the FastAPI server:

```bash
uvicorn main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) for the web UI.

## Usage

### 1. Add documents

Place files under `data/` in the appropriate folders (paths are used to infer document type):

| Folder           | Document type   | Examples                          |
|------------------|-----------------|-----------------------------------|
| `data/ip_specs/` | `ip_spec`       | `.md`, `.pdf`, `.txt`             |
| `data/cts_scripts/` | `cts_script` | `.py`, `.tcl`, `.sh`              |
| `data/sva_libraries/` | `sva_library` | `.sv`, `.sva`, `.v`           |
| `data/customer_rtl/` | `customer_rtl` | `.v`, `.vh`, `.sv`            |
| `data/errata_docs/` | `errata_doc`  | `.txt`, `.md`, `.pdf`             |

Supported extensions: `.pdf`, `.txt`, `.md`, `.sv`, `.v`, `.vh`, `.sva`, `.tcl`, `.sh`, `.py`.

### 2. Ingest documents

Use the **Ingest documents** button in the UI, or call the API:

```bash
curl -X POST http://127.0.0.1:8000/ingest
```

Embeddings are stored in `vector_db/` (ChromaDB persistent client). Re-running ingest adds chunks with new IDs; clear `vector_db/` if you want a fresh index.

### 3. Chat

Ask questions in the UI or via API:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d "{\"message\": \"What SVA assertions cover AXI DMA?\"}"
```

The agent uses the `search_verification_docs` tool to retrieve relevant chunks before responding.

## API reference

| Method | Path      | Description                    |
|--------|-----------|--------------------------------|
| `GET`  | `/`       | Web chat UI                    |
| `GET`  | `/health` | Health check                   |
| `POST` | `/ingest` | Ingest all files under `data/` |
| `POST` | `/chat`   | Send a message to the agent    |

**Chat request body**

```json
{ "message": "your question here" }
```

**Chat response**

```json
{ "response": "agent answer text" }
```

## Project structure

```
ai-agent-mvp/
├── main.py              # FastAPI app, ingestion, agent, RAG
├── static/
│   └── index.html       # Chat UI
├── data/                # Source documents (sample AXI DMA set included)
├── vector_db/           # ChromaDB persistence (created on ingest)
├── .env                 # OpenAI API key (not committed)
└── README.md
```

## How it works

1. **Ingest** — Files are read, split into ~1200-character chunks (200-character overlap), embedded with OpenAI, and stored in ChromaDB with file name, path, and doc type metadata.
2. **Chat** — User messages are handled by an OpenAI Agents `Agent` that must call `search_verification_docs` to pull the top 8 similar chunks before answering.
3. **Answers** — Responses are grounded in retrieved content; the agent is instructed to cite sources, flag coverage gaps, and reference relevant scripts or assertions when applicable.

## Troubleshooting

| Issue | What to try |
|-------|-------------|
| `401` on ingest | Check `OPENAI_API_KEY` in `.env` |
| `429` on ingest | OpenAI rate limit or billing; add credits at [platform.openai.com/account/billing](https://platform.openai.com/account/billing) |
| Empty or weak answers | Run **Ingest** after adding files; confirm `vector_db/` has data |
| No text from PDFs | Some PDFs have no extractable text; use `.txt` or `.md` instead |

## License

Add your license here if you plan to distribute this project.
