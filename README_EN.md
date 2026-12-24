<p align="center">
  <img src="assets/logo.svg" alt="OneRAG Logo" width="400"/>
</p>

<p align="center">
  <strong>Build. Compare. Verify.</strong><br>
  Compare retrieval and models on your documents. Trace each answer to its source.
</p>

<p align="center">
  <a href="https://github.com/notadev-iamaura/OneRAG/actions/workflows/ci.yml"><img src="https://github.com/notadev-iamaura/OneRAG/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.11+-blue.svg" alt="Python 3.11+"></a>
  <a href="https://github.com/notadev-iamaura/OneRAG/stargazers"><img src="https://img.shields.io/github/stars/notadev-iamaura/OneRAG?style=social" alt="GitHub Stars"></a>
</p>

<p align="center">
  <a href="README.md">한국어</a> | <strong>English</strong>
</p>

<p align="center">
  <a href="https://demo-frontend-production-3c93.up.railway.app/playground"><strong>Try the Playground</strong></a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/releases/tag/v2.1.0">Download v2.1.0</a> ·
  <a href="docs/playground.md#usage">Guide</a>
</p>

## Compare answers on your documents

Ask **“AR-200의 탑재 무게는?”** (What payload can the AR-200 carry?). The sample file calls it “적재 중량”. Keyword search abstains. Korean term expansion finds **50 kg** and highlights the span in the file.

[Open the demo](https://demo-frontend-production-3c93.up.railway.app/playground) to see the two search results immediately. Select **Benchmark** and run it to inspect each answer and abstention. The hosted demo processes submissions on a public server. Run locally for private documents.

**Try a use case**　[Customer support](https://demo-frontend-production-3c93.up.railway.app/playground?example=support) · [Product specifications](https://demo-frontend-production-3c93.up.railway.app/playground?example=specs) · [Internal policies](https://demo-frontend-production-3c93.up.railway.app/playground?example=policy)

Select **Change files** to trace answers to PDF pages and spreadsheet cells. Use **Export → View report** to [share a read-only comparison](docs/playground.md#usage) without including the source text or questions. Both features are available in the hosted Playground and the latest source checkout.

These Korean examples use fictional business documents. See [expected results](docs/playground.md#use-cases) or [run the prebuilt ZIP locally](docs/release-v2.md#english).

[Compare 56 bundled questions](docs/framework-benchmark.md#english) · [Compare 80 external Korean questions](docs/korquad-transfer.md#english) · [Report a counterexample or share a deployment](docs/community.md#english)

![Side-by-side abstention and highlighted citation](assets/playground.jpeg)

Use Python 3.11+ and [uv](https://docs.astral.sh/uv/) for the CLI. Add Node.js 20 and npm for the web UI.

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git
cd OneRAG
make eval
make playground
```

Open the [local Playground](http://127.0.0.1:5017/playground), select English, then change files or run the eight-question benchmark. Installation needs network access. Both commands run without Docker or provider keys.

- **Build** · Add documents and questions. Set retrieval, passage size, top K and reranking.
- **Compare** · Inspect up to three configurations side by side. On the full server, hold retrieval fixed to A and compare readers.
- **Verify** · Inspect source offsets and rankings, then check expected answers, required sources, abstentions and newly failing cases.

An exact match proves that the quoted text occurs in the document. Review whether it answers the question. Playground searches only the supplied documents. Visit `/bot` to chat with the configured vector index.

**Try the harder cases.** Select **Constraints · 30 cases** and filter questions where results differ. Run `make eval EVAL_ARGS="--sample-corpus"` to test multiple citations and a follow-up on the original product specification and quarterly report.

[Evaluation guide](docs/playground.md) · [Sample dataset](frontend/src/playground/sample.json) · [Chat API evaluation on 116 held-out questions](docs/release-readiness/rag-chat-results.md) · [Earlier public QA results](docs/release-readiness/rag-quality-results.md) · [Contributing](CONTRIBUTING.md)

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
| **LLM** | Gemini / OpenAI / Claude / OpenRouter / Ollama / Requesty | Gemini / OpenRouter / Ollama |
| **Use case** | Production, API integration, team dev | Learning, exploration, quick PoC |

### Option A: Full API Server (Docker)

**Existing Weaviate users should read the [volume migration guide](docs/weaviate-upgrade.md) before startup.** Compose blocks unverified, nonempty data volumes before starting Weaviate 1.41.3.

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git
cd OneRAG && uv sync

cp -n quickstart/.env.quickstart .env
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

Set the same `FASTAPI_AUTH_KEY` on the server and in your calling environment. By default `/v1/*` checks `X-API-Key`. The SDK’s `api_key` here is a placeholder. Configure provider credentials separately on the server.

```python
import os

from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="unused",
    default_headers={"X-API-Key": os.environ["FASTAPI_AUTH_KEY"]},
)
print(client.models.list().data)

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

Check that other clients can send a custom `X-API-Key` header.

---

## Swapping Components

Runtime admin settings can override the chat default. `/v1` and Playground use the requested model.

```bash
# Vector DB
VECTOR_DB_PROVIDER=weaviate  # or chroma, pinecone, qdrant, pgvector, mongodb

# Configure auxiliary tasks and the default chat generator separately.
LLM_PROVIDER=google
GENERATION_PROVIDER=google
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
| **LLM** | Google Gemini, OpenAI, Anthropic Claude, OpenRouter, Ollama, Requesty | 1 env var |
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
| Generation | LLM response | Per-provider models |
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

A full-featured React web UI is included. **[Try the live demo](https://demo-frontend-production-3c93.up.railway.app/playground)** or run it locally alongside the backend.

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
make frontend-dev    # → http://localhost:5000/playground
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
  <sub>Open-source RAG with reproducible comparisons on your own documents.</sub>
</p>

<p align="center">
  <a href="https://github.com/notadev-iamaura/OneRAG/issues">Report Bug</a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/issues">Request Feature</a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/discussions">Discussions</a>
</p>
