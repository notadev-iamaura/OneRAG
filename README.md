<p align="center">
  <img src="assets/logo.svg" alt="OneRAG Logo" width="400"/>
</p>

<p align="center">
  <strong>Build. Compare. Verify.</strong><br>
  내 문서로 검색과 모델을 비교하고, 답변의 근거를 원문에서 확인하세요.
</p>

<p align="center">
  <a href="https://github.com/notadev-iamaura/OneRAG/actions/workflows/ci.yml"><img src="https://github.com/notadev-iamaura/OneRAG/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.11+-blue.svg" alt="Python 3.11+"></a>
  <a href="https://github.com/notadev-iamaura/OneRAG/stargazers"><img src="https://img.shields.io/github/stars/notadev-iamaura/OneRAG?style=social" alt="GitHub Stars"></a>
</p>

<p align="center">
  <strong>한국어</strong> | <a href="README_EN.md">English</a>
</p>

<p align="center">
  <a href="https://demo-frontend-production-3c93.up.railway.app/playground"><strong>설치 없이 Playground 체험</strong></a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/releases/tag/v2.0.0">v2.0.0 다운로드</a> ·
  <a href="docs/playground.md">사용 방법</a>
</p>

## 내 문서로 비교하기

같은 제품을 두고 **“AR-200의 탑재 무게는?”** 이라고 물어보세요. 샘플 문서에는 ‘적재 중량’이라고 적혀 있습니다. 키워드 검색은 답변을 보류하고, 한국어 확장 검색은 **50 kg**을 찾아 원문에서 표시합니다.

[공개 데모](https://demo-frontend-production-3c93.up.railway.app/playground)에서 두 검색 결과가 바로 열립니다. **일괄 평가 → 평가 실행**을 누르면 답변과 보류를 문항별로 비교할 수 있습니다. 공개 서버에는 민감한 문서를 올리지 마세요. 비공개 문서는 아래 로컬 실행 방법을 이용하세요.

**사용 사례**　[고객센터](https://demo-frontend-production-3c93.up.railway.app/playground?example=support) · [제품 사양서](https://demo-frontend-production-3c93.up.railway.app/playground?example=specs) · [사내 규정](https://demo-frontend-production-3c93.up.railway.app/playground?example=policy)

각 링크는 가상 업무 문서로 시작합니다. [18문항의 정답과 보류 기준](docs/playground.md#사용-사례)을 확인하거나, [로컬 실행용 ZIP과 이전 안내](docs/release-v2.md)를 참고하세요.

PDF 페이지와 표·엑셀의 셀 위치를 확인하려면 **문서 변경**을 선택하세요. **내보내기 → 보고서 열기**에서는 원문과 질문을 제외한 [비교 결과를 공유](docs/playground.md#읽기-전용-보고서)할 수 있습니다. 이 기능은 공개 Playground와 최신 소스에서 사용할 수 있습니다.

![동일한 질문에 대한 검색 결과와 인용 구절 비교](assets/playground.jpeg)

Python 3.11 이상과 [uv](https://docs.astral.sh/uv/)가 있으면 터미널에서 평가할 수 있습니다. 웹 화면은 Node.js 20과 npm이 추가로 필요합니다.

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git
cd OneRAG
make eval
make playground
```

[로컬 Playground](http://127.0.0.1:5017/playground)에서 **문서 변경**을 누르거나 샘플 8문항으로 **일괄 평가**를 실행하세요. 첫 설치에는 네트워크가 필요합니다. 두 명령 모두 API 키와 Docker 없이 실행됩니다.

- **Build** · 문서와 질문을 넣고 검색 방식, 구절 길이, 후보 수, 재정렬을 설정합니다.
- **Compare** · 최대 세 구성을 나란히 봅니다. 전체 서버에서는 A의 검색 결과를 고정해 모델만 비교할 수도 있습니다.
- **Verify** · 답변의 원문 위치와 검색 순위를 확인하고 정답, 지정 출처, 답변 보류, 새로 실패한 문항을 따로 봅니다.

원문 일치는 인용한 문자열이 문서에 있음을 뜻합니다. 질문에 대한 의미상 정답 여부는 별도로 판정해야 합니다. Playground는 입력한 문서만 검색합니다. 기존 벡터 DB를 쓰는 채팅은 `/bot`에서 사용할 수 있습니다.

**다른 표현과 상충하는 자료도 시험해 보세요.** 예시 선택에서 **조건과 충돌 · 30문항**을 골라 두 방식의 결과가 다른 문항만 볼 수 있습니다. `make eval EVAL_ARGS="--sample-corpus"`는 원본 제품 사양서와 분기 보고서에서 복수 출처와 후속 질문까지 확인합니다.

[설정과 평가 방법](docs/playground.md) · [샘플 데이터](frontend/src/playground/sample.json) · [채팅 API 독립 평가 116문항](docs/release-readiness/rag-chat-results.md) · [이전 공개 평가](docs/release-readiness/rag-quality-results.md) · [기여 방법](CONTRIBUTING.md)

[공개 예시 56문항 비교](docs/framework-benchmark.md) · [외부 한국어 문단 80문항 비교](docs/korquad-transfer.md) · [반례 제보와 도입 사례 공유](docs/community.md)

### 아키텍처 한눈에 보기

<p align="center">
  <img src="assets/architecture.svg" alt="OneRAG Architecture" width="100%"/>
</p>

---

## 시작하기

|  | Full API 서버 (`make start`) | CLI 챗봇 (`make easy-start`) |
|---|---|---|
| **Docker** | 필요 | 불필요 |
| **Vector DB** | Weaviate (하이브리드 검색) | ChromaDB (로컬 파일) |
| **인터페이스** | REST API + Swagger UI | 터미널 CLI |
| **LLM** | Gemini / OpenAI / Claude / OpenRouter / Ollama / Requesty | Gemini / OpenRouter / Ollama |
| **용도** | 프로덕션, API 통합, 팀 개발 | 학습, 체험, 빠른 PoC |

### 방법 A: Full API 서버 (Docker)

**기존 Weaviate 사용자는 시작 전에 [볼륨 이전 가이드](docs/weaviate-upgrade.md)를 확인하세요.** 1.41.3용으로 확인되지 않은 기존 데이터가 있으면 시작을 중단합니다.

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git
cd OneRAG && uv sync

cp -n quickstart/.env.quickstart .env
# .env 파일에서 GOOGLE_API_KEY 설정
# (무료: https://aistudio.google.com/apikey)

make start
```

**끝!** [http://localhost:8000/docs](http://localhost:8000/docs)에서 바로 테스트할 수 있습니다.

```bash
make start-down  # 종료
```

### 방법 B: 로컬 CLI 챗봇 (Docker 불필요)

Docker 설치 없이 터미널에서 바로 RAG 검색 + AI 답변을 체험할 수 있습니다.

```bash
git clone https://github.com/notadev-iamaura/OneRAG.git
cd OneRAG && uv sync

make easy-start
```

`.env`가 없으면 `easy_start/.env.example` 템플릿으로 자동 생성됩니다. 샘플 데이터 25개가 자동 적재되고, 하이브리드 검색(Dense + BM25)이 바로 작동합니다.
샘플 데이터 로더는 기존 컬렉션을 기본 삭제하지 않으며, 초기화가 필요할 때만 `--reset` 또는 reset 환경 변수를 사용합니다.
AI 답변 생성을 사용하려면 API 키를 하나 설정하세요:

```bash
# 셋 중 하나만 설정하면 됩니다
export GOOGLE_API_KEY="발급받은키"       # 무료: https://aistudio.google.com/apikey
export OPENROUTER_API_KEY="발급받은키"   # https://openrouter.ai/keys
ollama pull llama3.2                     # API 키 없이 로컬 LLM 사용
```

> **OneRAG가 처음이라면?** `make easy-start`로 시작해서 챗봇에게 직접 물어보세요.
> "하이브리드 검색이 뭐야?", "RAG 파이프라인이 어떻게 돼?" — 샘플 데이터에 답이 있습니다.

---

## OpenAI 호환 API

서버와 호출 환경에 같은 `FASTAPI_AUTH_KEY`를 설정하세요. 기본 설정에서 `/v1/*`은 `X-API-Key`를 검사합니다. SDK의 `api_key`는 형식을 맞추는 자리표시자입니다. 모델 제공자의 키는 서버에서 별도로 관리합니다.

```python
import os

from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="unused",
    default_headers={"X-API-Key": os.environ["FASTAPI_AUTH_KEY"]},
)
print(client.models.list().data)

# RAG 검색 + AI 답변 생성
response = client.chat.completions.create(
    model="gemini",  # 또는 ollama/llama3.2, openrouter/google/gemini-2.0-flash
    messages=[{"role": "user", "content": "RAG란 무엇인가요?"}],
)
print(response.choices[0].message.content)
```

**지원 엔드포인트:**
- `POST /v1/chat/completions` — 채팅 완료 (스트리밍 지원)
- `GET /v1/models` — 사용 가능한 모델 목록

**모델 선택:**
| 형식 | 예시 | 설명 |
|------|------|------|
| `provider` | `gemini`, `ollama`, `claude` | 기본 모델 사용 |
| `provider/model` | `ollama/qwen2.5:3b` | 특정 모델 지정 |
| `openrouter/vendor/model` | `openrouter/google/gemini-2.0-flash` | OpenRouter 경유 |
| `requesty/vendor/model` | `requesty/openai/gpt-4o-mini` | Requesty 경유 |

Requesty를 쓰려면 서버에 `REQUESTY_API_KEY`를 설정하고 다시 시작하세요. 초기화에 성공하면 `/v1/models`에 표시됩니다. `requesty`만 지정하면 `openai/gpt-4o-mini`를 사용합니다. 선택한 요청의 프롬프트와 검색 문맥이 Requesty로 전송됩니다. 기본 모델과 자동 폴백은 그대로 유지됩니다.

다른 클라이언트에서는 사용자 지정 `X-API-Key` 헤더를 보낼 수 있는지 먼저 확인하세요.

---

## 컴포넌트 교체하기

관리자가 채팅 모델을 지정한 경우 런타임 설정이 우선합니다. `/v1`과 Playground는 요청에서 선택한 모델을 사용합니다.

```bash
# 검색 Provider 교체
VECTOR_DB_PROVIDER=weaviate  # Vector DB: chroma, pinecone, qdrant, pgvector, mongodb / 관리형 검색: grok

# 보조 작업용 기본 LLM과 채팅 답변 생성 기본값은 독립적으로 설정합니다.
LLM_PROVIDER=google
GENERATION_PROVIDER=google
```

```yaml
# 리랭커 추가 (app/config/features/reranking.yaml)
reranking:
  approach: "cross-encoder"  # 또는 late-interaction, llm, local
  provider: "jina"           # 또는 cohere, google, openai, openrouter, sentence-transformers

# TwelveLabs 선택 시 uv sync --extra twelvelabs 실행 후 TWELVELABS_API_KEY 설정
# Compose에서는 INSTALL_TWELVELABS=true, EMBEDDINGS_PROVIDER=twelvelabs 설정 후 API 이미지 재빌드
# 문서와 질의 텍스트를 Marengo 3.0으로 전송합니다. 512차원 새 컬렉션에 재색인하세요.
# 이 경로는 동영상, 오디오, 이미지 원본을 직접 색인하지 않습니다.
embeddings:
  provider: "openrouter"     # 또는 local, google, vertex, openai, twelvelabs

# 기능 On/Off
cache:     { enabled: true, type: "redis" }    # 또는 memory, semantic
graph_rag: { enabled: true }                    # 지식 그래프 관계 추론
pii:       { enabled: true }                    # 개인정보 마스킹
```

---

## 조립 가능한 블록들

| 카테고리 | 선택지 | 변경 방법 |
|---------|-------|----------|
| **검색 Provider** | Weaviate, Chroma, Pinecone, Qdrant, pgvector, MongoDB, Grok Collections | 환경변수 1줄 |
| **LLM** | Google Gemini, OpenAI, Anthropic Claude, OpenRouter, Ollama, Requesty | 환경변수 1줄 |
| **리랭커** | Jina, Cohere, Google, OpenAI, OpenRouter, Local | YAML 2줄 |
| **캐시** | Memory, Redis, Semantic | YAML 1줄 |
| **쿼리 라우팅** | LLM 기반, Rule 기반 | YAML 1줄 |
| **한국어 검색** | 동의어, 불용어, 사용자사전 | YAML 설정 |
| **보안** | PII 탐지, 마스킹, 감사 로깅 | YAML 설정 |
| **GraphRAG** | 지식 그래프 기반 관계 추론 | YAML 1줄 |
| **Agent** | 도구 실행, MCP 프로토콜 | YAML 설정 |

---

## RAG 파이프라인

```
Query → Router → Expansion → Retriever → Cache → Reranker → Generator → PII Masking → Response
```

| 단계 | 기능 | 교체 가능 |
|-----|------|----------|
| 쿼리 라우팅 | 쿼리 유형 분류 | LLM/Rule 선택 |
| 쿼리 확장 | 동의어, 불용어 처리 | 사전 커스텀 |
| 검색 | 벡터/하이브리드 검색 | Vector DB 6종 + Grok |
| 캐싱 | 응답 캐시 | 3종 캐시 |
| 재정렬 | 검색 결과 정렬 | 6종 리랭커 |
| 답변 생성 | LLM 응답 생성 | 제공자별 모델 설정 |
| 후처리 | 개인정보 마스킹 | 정책 커스텀 |

---

## 단계별 구성 가이드

| 단계 | 구성 | 용도 |
|-----|------|-----|
| **Basic** | 벡터 검색 + LLM | 간단한 문서 Q&A |
| **Standard** | + 하이브리드 검색 + Reranker | 검색 품질이 중요한 서비스 **(권장)** |
| **Advanced** | + GraphRAG + Agent | 복잡한 관계 추론, 도구 실행 |

> Basic으로 시작해서, 필요할 때 블록을 추가하면 됩니다.

---

## 프론트엔드 UI

별도의 React 기반 웹 UI가 포함되어 있습니다. **[라이브 데모](https://demo-frontend-production-3c93.up.railway.app/playground)**에서 바로 체험하거나, 로컬에서 실행할 수 있습니다.

<p align="center">
  <img src="assets/screenshot-chat-dark.png" alt="OneRAG Chat - Dark Mode" width="49%"/>
  <img src="assets/screenshot-docs.png" alt="OneRAG Document Management" width="49%"/>
</p>
<p align="center">
  <sub>챗봇 인터페이스 (다크 모드) · 문서 관리</sub>
</p>

**주요 기능:**
- WebSocket 실시간 스트리밍 채팅 (RAG 검색 결과 + AI 답변)
- 드래그앤드롭 문서 업로드 (PDF, Word, Excel, Markdown 등)
- 문서 관리 — 검색, 정렬, 일괄 삭제, 상세 정보 조회
- 다크 모드, 모바일 반응형 레이아웃
- Feature Flag 기반 모듈 활성화/비활성화
- 관리자 대시보드 — 세션, 성능, 프롬프트 통합 관제

```bash
# 백엔드 실행 중인 상태에서
make frontend-dev    # → http://localhost:5000/playground
```

> 프론트엔드 + 백엔드 + Weaviate 동시 실행: `make start-full`

---

## 다국어 지원

easy-start CLI 챗봇은 4개 언어를 지원합니다.

```bash
make easy-start LANG=en    # English
make easy-start LANG=ja    # 日本語
make easy-start LANG=zh    # 中文
make easy-start            # 한국어 (기본)
```

각 언어별로 UI 텍스트, 시스템 프롬프트, 샘플 데이터가 모두 현지화되어 있습니다.

---

## 개발

```bash
make dev-reload   # 개발 서버 (자동 리로드)
make test         # 테스트 실행
make lint         # 린트 검사
make type-check   # 타입 체크
make test-operational-smoke # 운영 안정성 smoke 검증
```

---

## 문서

- [상세 설정 가이드](docs/SETUP.md)
- [아키텍처 설명](docs/ARCHITECTURE.md)
- [Streaming API 가이드](docs/streaming-api-guide.md)
- [WebSocket API 가이드](docs/websocket-api-guide.md)

---

## 라이선스

MIT License

---

<p align="center">
  <sub>같은 문서와 질문으로 변경 전후를 직접 비교할 수 있는 오픈소스 RAG 프로젝트입니다.</sub>
</p>

<p align="center">
  <a href="https://github.com/notadev-iamaura/OneRAG/issues">Report Bug</a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/issues">Request Feature</a> ·
  <a href="https://github.com/notadev-iamaura/OneRAG/discussions">Discussions</a>
</p>
