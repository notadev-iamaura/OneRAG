<p align="center">
  <img src="assets/logo.svg" alt="OneRAG Logo" width="400"/>
</p>

<p align="center">
  <strong>Start in 5 minutes, swap components with 1 line of config — Production-ready RAG Backend</strong>
</p>

<p align="center">
  <a href="https://github.com/notadev-iamaura/OneRAG/actions/workflows/ci.yml"><img src="https://github.com/notadev-iamaura/OneRAG/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.11+-blue.svg" alt="Python 3.11+"></a>
  <a href="https://demo-frontend-production-3c93.up.railway.app"><img src="https://img.shields.io/badge/Live_Demo-Railway-blueviolet.svg" alt="Live Demo"></a>
  <a href="https://github.com/notadev-iamaura/OneRAG/stargazers"><img src="https://img.shields.io/github/stars/notadev-iamaura/OneRAG?style=social" alt="GitHub Stars"></a>
</p>

<p align="center">
  <a href="README.md">한국어</a> | <strong>English</strong>
</p>

<p align="center">
  <a href="https://demo-frontend-production-3c93.up.railway.app">Try Live Demo</a> · Access code: <code>1127</code>
</p>

---

## TL;DR

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git && cd OneRAG && uv sync
```

```bash
# 🐳 Have Docker → Full API Server (Weaviate + FastAPI + Swagger UI)
cp quickstart/.env.quickstart .env   # Set only GOOGLE_API_KEY
make start                            # → http://localhost:8000/docs

# 💻 No Docker → Local CLI Chatbot (runs instantly)
make easy-start                       # → Chat directly in terminal

# 🔒 No API Key → Fully offline with Ollama local LLM
ollama pull llama3.2 && make easy-start
```

---

## Demo

<p align="center">
  <img src="assets/demo-cli.svg" alt="OneRAG CLI Demo" width="100%"/>
</p>

---

## Why OneRAG?

**Assemble every RAG component from a single codebase.**

- **Just change the config** — Vector DB (6), LLM (5), Reranker (6), Cache (3) — all swappable via `.env` or YAML
- **Start without API keys** — Fully functional offline with Ollama local LLM
- **OpenAI SDK compatible** — Connect existing OpenAI code directly to OneRAG (`/v1/chat/completions`)
- **Broad test suite** — Pytest/Vitest regression coverage with CI/CD gates
- **PoC to Production** — Scale with the same codebase, no rebuilding needed

> **[Try the live demo](https://demo-frontend-production-3c93.up.railway.app)** (access code: `1127`)

### Architecture at a Glance

<p align="center">
  <img src="assets/architecture.svg" alt="OneRAG Architecture" width="100%"/>
</p>

---

## Getting Started

|  | Full API Server (`make start`) | CLI Chatbot (`make easy-start`) |
|---|---|---|
| **Docker** | Required | Not required |
| **Vector DB** | Weaviate (hybrid search) | ChromaDB (local file) |
| **Interface** | REST API + Swagger UI | Terminal CLI |
| **LLM** | 5 providers (Gemini, OpenAI, Claude, OpenRouter, Ollama) | Gemini / OpenRouter / Ollama |
| **Use case** | Production, API integration, team dev | Learning, exploration, quick PoC |

### Option A: Full API Server (Docker)

**Existing Weaviate users should read the [volume migration guide](docs/weaviate-upgrade.md) before startup.** Compose blocks unverified, nonempty data volumes before starting Weaviate 1.41.3.

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git
cd OneRAG && uv sync

cp quickstart/.env.quickstart .env
# Set GOOGLE_API_KEY in .env file
# (Free: https://aistudio.google.com/apikey)

make start
```

**Done!** Test immediately at [http://localhost:8000/docs](http://localhost:8000/docs)

```bash
make start-down  # Stop
```

### Option B: Local CLI Chatbot (No Docker)

Experience RAG search + AI answers directly in your terminal without Docker.

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git
cd OneRAG && uv sync

make easy-start
```

If `.env` does not exist, Easy Start creates it from `easy_start/.env.example`. 25 sample documents are auto-loaded with hybrid search (Dense + BM25) ready to go.
Sample-data loaders do not delete existing collections by default; use `--reset` or the reset environment variables only when an intentional reset is needed.
To enable AI answer generation, set one API key:

```bash
# Set just one of these
export GOOGLE_API_KEY="your-key"       # Free: https://aistudio.google.com/apikey
export OPENROUTER_API_KEY="your-key"   # https://openrouter.ai/keys
ollama pull llama3.2                    # Use local LLM without API key
```

> **New to OneRAG?** Start with `make easy-start` and ask the chatbot directly.
> "What is hybrid search?", "How does the RAG pipeline work?" — the sample data has the answers.

---

## OpenAI Compatible API

Connect existing OpenAI SDK code to OneRAG without any modifications.

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="not-needed")

# RAG search + AI answer generation
response = client.chat.completions.create(
    model="gemini",  # or ollama/llama3.2, openrouter/google/gemini-2.0-flash
    messages=[{"role": "user", "content": "What is RAG?"}],
)
print(response.choices[0].message.content)
```

**Supported Endpoints:**
- `POST /v1/chat/completions` — Chat completions (streaming supported)
- `GET /v1/models` — List available models

**Model Selection:**
| Format | Example | Description |
|--------|---------|-------------|
| `provider` | `gemini`, `ollama`, `claude` | Use default model |
| `provider/model` | `ollama/qwen2.5:3b` | Specify exact model |
| `openrouter/vendor/model` | `openrouter/google/gemini-2.0-flash` | Via OpenRouter |
| `requesty/vendor/model` | `requesty/openai/gpt-4o-mini` | Via Requesty |

Set `REQUESTY_API_KEY` on the server and restart to enable Requesty. It appears in `/v1/models` after initialization. Selecting `requesty` uses `openai/gpt-4o-mini`. Requests using this gateway send the prompt and retrieved context to Requesty. Existing defaults and fallback order stay unchanged.

Works with any tool that uses the OpenAI SDK — LangChain, Cursor, Open WebUI, and more.

---

## Swapping Components

Change `.env` or YAML config to swap any component.

```bash
# Vector DB
VECTOR_DB_PROVIDER=weaviate  # or chroma, pinecone, qdrant, pgvector, mongodb

# LLM
LLM_PROVIDER=google          # or openai, anthropic, openrouter, ollama
```

```yaml
# Reranker (app/config/features/reranking.yaml)
reranking:
  approach: "cross-encoder"  # or late-interaction, llm, local
  provider: "jina"           # or cohere, google, openai, openrouter, sentence-transformers

# Embeddings (app/config/features/embeddings.yaml)
embeddings:
  provider: "openrouter"     # or local, google, vertex, openai, twelvelabs
  # twelvelabs sends document and query text to Marengo 3.0 (512 dimensions).
  # Run uv sync --extra twelvelabs and set TWELVELABS_API_KEY.
  # Compose: set INSTALL_TWELVELABS=true and EMBEDDINGS_PROVIDER=twelvelabs, then rebuild the API.
  # Reindex into a new collection. Raw video, audio and image uploads are not supported here.

# Toggle features On/Off
cache:     { enabled: true, type: "redis" }    # or memory, semantic
graph_rag: { enabled: true }                    # Knowledge graph reasoning
pii:       { enabled: true }                    # PII masking
```

---

## Building Blocks

| Category | Options | How to Change |
|----------|---------|---------------|
| **Vector DB** | Weaviate, Chroma, Pinecone, Qdrant, pgvector, MongoDB | 1 env var |
| **LLM** | Google Gemini, OpenAI, Anthropic Claude, OpenRouter, Ollama | 1 env var |
| **Embeddings** | Local, Google, Vertex, OpenAI, OpenRouter, TwelveLabs (text) | YAML + optional SDK |
| **Reranker** | Jina, Cohere, Google, OpenAI, OpenRouter, Local | 2 lines YAML |
| **Cache** | Memory, Redis, Semantic | 1 line YAML |
| **Query Routing** | LLM-based, Rule-based | 1 line YAML |
| **Korean Search** | Synonyms, stopwords, user dictionary | YAML config |
| **Security** | PII detection, masking, audit logging | YAML config |
| **GraphRAG** | Knowledge graph-based relation reasoning | 1 line YAML |
| **Agent** | Tool execution, MCP protocol | YAML config |

---

## RAG Pipeline

```
Query → Router → Expansion → Retriever → Cache → Reranker → Generator → PII Masking → Response
```

| Stage | Function | Swappable |
|-------|----------|-----------|
| Query Routing | Classify query type | LLM/Rule selection |
| Query Expansion | Synonyms, stopwords | Custom dictionary |
| Retrieval | Vector/hybrid search | 6 DBs |
| Caching | Response cache | 3 cache types |
| Reranking | Sort search results | 6 rerankers |
| Generation | LLM response | 5 LLMs |
| Post-processing | PII masking | Custom policies |

---

## Configuration Guide by Stage

| Stage | Components | Use Case |
|-------|------------|----------|
| **Basic** | Vector search + LLM | Simple document Q&A |
| **Standard** | + Hybrid search + Reranker | Services requiring search quality **(Recommended)** |
| **Advanced** | + GraphRAG + Agent | Complex relation reasoning, tool execution |

> Start with Basic, add blocks as needed.

---

## Frontend UI

A full-featured React web UI is included. **[Try the live demo](https://demo-frontend-production-3c93.up.railway.app)** or run it locally alongside the backend.

<p align="center">
  <img src="assets/screenshot-chat-dark.png" alt="OneRAG Chat - Dark Mode" width="49%"/>
  <img src="assets/screenshot-docs.png" alt="OneRAG Document Management" width="49%"/>
</p>
<p align="center">
  <sub>Chat interface (dark mode) · Document management</sub>
</p>

**Key Features:**
- WebSocket real-time streaming chat (RAG search results + AI answers)
- Drag-and-drop document upload (PDF, Word, Excel, Markdown, etc.)
- Document management — search, sort, bulk delete, detail view
- Dark mode, mobile-responsive layout
- Feature flag-based module activation/deactivation
- Admin dashboard — sessions, performance, prompt management

```bash
# With the backend running
make frontend-dev    # → http://localhost:5173
```

> Run frontend + backend + Weaviate together: `make start-full`

---

## Multilingual Support

The easy-start CLI chatbot supports 4 languages.

```bash
make easy-start LANG=en    # English
make easy-start LANG=ja    # 日本語
make easy-start LANG=zh    # 中文
make easy-start            # 한국어 (default)
```

UI text, system prompts, and sample data are fully localized for each language.

---

## Development

```bash
make dev-reload   # Dev server (auto-reload)
make test         # Run tests
make lint         # Lint check
make type-check   # Type check
make test-operational-smoke # Operational stability smoke check
```

---

## Documentation

- [Detailed Setup Guide](docs/SETUP.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Streaming API Guide](docs/streaming-api-guide.md)
- [WebSocket API Guide](docs/websocket-api-guide.md)

---

## License

MIT License

---

<p align="center">
  <sub>This project was created by a RAG Chat Service PM who wanted to implement features accumulated across multiple projects.<br>
  Designed so that beginners can easily run PoCs and scale to production.</sub>
</p>

<p align="center">
  <a href="https://github.com/notadev-iamaura/OneRAG/issues">Report Bug</a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/issues">Request Feature</a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/discussions">Discussions</a>
</p>
