# OneRAG Playground

[한국어](#사용-방법) · [English](#usage) · [Sample](../frontend/src/playground/sample.json) · [Public dataset results](release-readiness/rag-quality-results.md)

## 사용 방법

1. 저장소 루트에서 `make eval`로 샘플을 검사하거나 `make playground`를 실행하고 [로컬 화면](http://127.0.0.1:5017/playground)을 엽니다. 처음 설치할 때 Python 3.11 이상과 uv가 필요합니다. 웹은 Node.js 20과 npm도 사용합니다.
2. 기본 질문에서 **50 kg**이 강조되는지 확인합니다. **AR-200의 탑재 무게는?** 으로 바꾸면 한국어 검색만 같은 구절을 찾습니다. **AR-200의 제조국은?** 에는 둘 다 답변을 보류합니다.
3. **문서 변경**에서 UTF-8 텍스트를 붙여넣거나 TXT, MD, CSV 파일을 엽니다. 줄 단위 텍스트로 읽습니다. 문서 적용 시 이전 문항을 교체하고 `항목: 값` 형식의 줄에서 초안을 만듭니다. 초안은 직접 검토하고 답이 없는 질문을 추가하세요.
4. **구성**에서 두세 개의 검색 조건을 정합니다. **검색 과정**은 재정렬 전후 순위, 점수, 일치율, 원문 위치를 표시합니다. **일괄 평가**에서는 문항별 기대 답변과 지정한 출처를 검사합니다. 새 실패는 같은 문서와 문항을 직전 평가와 비교하거나 현재 구성 A와 비교한 결과입니다.
5. **구성 저장**은 브라우저에 검색 조건과 모델 ID, 단가만 저장합니다. 문서나 관리자 키는 포함하지 않습니다. 저장한 구성은 직접 불러옵니다. **내보내기**에서 결과표, 재실행용 전체 입력, 특정 구성의 API 요청 본문을 각각 받을 수 있습니다. 원문과 검색 구절이 포함될 수 있으니 공유 전에 검토하세요.

### 실행 모드와 모델 선택

| 실행 방법 | 동작 |
|---|---|
| `make eval` | 샘플 8문항을 CLI로 평가합니다. `make eval-internal`은 기존 OpenRouter 기반 평가이며 외부 호출과 비용이 발생할 수 있습니다. |
| `make playground` | 127.0.0.1의 로컬 서버에서 검색과 원문 추출만 실행합니다. 외부 모델이나 운영 DB에 연결하지 않습니다. |
| `make start-full` | [Weaviate 볼륨 이전 안내](weaviate-upgrade.md)를 먼저 읽고 필요한 서버 키를 준비합니다. [전체 화면](http://localhost:5173/playground)에서 모델을 지정하고 `/bot`에서 기존 채팅을 사용합니다. |

전체 서버에서 **구성**을 열고 수신 서버를 확인한 뒤 임시 관리자 키를 넣거나 기존 운영 설정 키를 사용하세요. 보호된 요청은 HTTPS 또는 루프백 주소에서만 보냅니다. **서버 설정 확인**은 초기화된 제공자와 설정 파일 기본값을 읽습니다. 실제 모델의 가용성은 호출할 때 결정됩니다. 보조 작업은 `LLM_PROVIDER`, 채팅 생성은 `GENERATION_PROVIDER`를 따릅니다. 관리자 런타임 설정이 채팅 기본값보다 우선할 수 있습니다.

예를 들어 A는 `extract`, B는 서버에 설치된 `ollama/qwen2.5:3b`로 지정합니다. A의 검색 결과를 고정하면 A의 검색 조건과 구절을 모두가 사용하며 모델과 단가만 다릅니다. 실험은 채팅 설정이나 벡터 DB를 바꾸지 않습니다. 실행하면 문서와 문항을 지정된 OneRAG 서버로 보내고, 선택한 모델에는 질문과 기준을 통과한 구절을 보냅니다. 모델 제공자와 서버의 관측·로그 정책을 확인하세요. 호출 전에 화면에서 최대 요청 수를 확인합니다. 네트워크 재시도 등으로 실제 과금이 달라질 수 있습니다.

### 결과 해석

- 기본 검색은 식별자와 단어의 일치 여부를 보고 드문 단어에 높은 가중치를 줍니다. 한국어 검색은 작은 한영 용어 사전을 추가합니다. 재정렬은 질문 단어의 일치율을 우선합니다. 두 방식 모두 입력한 문서 안에서만 작동합니다.
- **원문 일치**는 원문에서 정확히 잘라낸 문자열임을 보장합니다. 의미가 맞거나 최신 정보라는 판정은 별개입니다. 정답 문항은 문자열과 지정한 파일명을 확인합니다. 답이 없는 문항은 근거 없이 명시적으로 보류해야 통과합니다. 응답 오류와 시간 초과는 실패로 집계합니다.
- P95는 문항별 검색과 답변 처리 시간의 95백분위입니다. 파일 전송과 최초 색인 시간은 제외합니다. 비용은 보고된 토큰 수와 사용자가 입력한 100만 토큰당 평균 단가로 추정합니다. 누락된 값은 `—`로 표시합니다.

## Usage

Run `make eval` to check six answerable questions and two abstentions. Run `make playground` for the [local UI](http://127.0.0.1:5017/playground). Select English, change documents and review the editable drafts extracted from `key: value` lines. Add unanswerable cases. Use **Trace** to inspect candidate ranks, weighted scores, term coverage and source offsets. Changing inputs clears stale results. The full app also provides chat at `/bot`.

| Preset | Retrieval | Top K | Characters per passage | Minimum coverage | Rerank |
|---|---|---|---|---|---|
| Quick Start | Keyword | 5 | 400 | 50% | Off |
| Customer Support | Keyword | 3 | 220 | 50% | On |
| Enterprise Knowledge | Keyword | 8 | 680 | 50% | On |
| Policy | Keyword | 4 | 400 | 90% | On |
| Korean | Glossary expansion | 5 | 400 | 50% | On |
| Private | Keyword | 5 | 250 | 75% | Off |

Applying a preset resets its reader to `extract`. All profiles, including Private, send documents to the chosen OneRAG server. Use the standalone server for a loopback-only session. This text playground uses line-based passage splitting and weighted term matching. It does not read your production index, persist a new collection or modify deployment settings.

### API and replay

| Method | Path | Access | Result |
|---|---|---|---|
| POST | `/api/playground/compare` | Input only | Extractive results, no model calls |
| GET | `/api/playground/settings` | Server `X-API-Key` | Initialized clients and configuration defaults |
| POST | `/api/playground/models` | Server `X-API-Key` | Explicitly selected readers with the same response format |

Use the full server for the two protected routes. Enter a temporary operator key in **Configure** or use existing operator settings. Check the receiving host first. Requests with credentials require HTTPS or loopback. Specify `provider/model` as in the [OpenAI-compatible API](../README_EN.md#openai-compatible-api). Select fixed retrieval to reuse A's passage order, filters and settings. The selected reader sees only the question and accepted passages. Review provider billing, server logging and tracing before using private inputs. An unavailable provider fails validation before any call. The standalone server only mounts the first route.

```json
{
  "documents": [{"name": "manual.txt", "text": "AX-2 payload: 30 kg"}],
  "cases": [
    {"question": "AX-2 payload?", "expected": "30 kg", "source": "manual.txt"},
    {"question": "AX-2 colour?", "abstain": true}
  ],
  "pipelines": [{"search": "keyword"}, {"search": "korean", "rerank": true}],
  "fixed_context": false
}
```

A single interactive question can omit labels. Batch questions require an expected answer or `abstain: true`. Source is optional. Use unique names and up to 10 UTF-8 text documents, 80,000 characters per file, 100,000 total, 1,500 passages per configuration and 1 MiB per JSON request. Each experiment accepts 1–3 configurations, 1–30 questions and at most 30 model invocations. Each model response must be JSON with `passage`, `answer` and `start` or just `{"abstain":true}`. The index and start are zero-based relative to the accepted passages. Offsets in returned evidence use Unicode code points in the full file with exclusive ends.

**Export** can save a report, the complete replay payload or one effective configuration with documents and questions. Reports include retrieved text. Saved browser configurations include only parameters, reader IDs and price estimates. Review the data before sharing. With the standalone server running, try the following in a second terminal. Use new output paths because existing reports are protected.

```bash
make eval EVAL_ARGS="--min-pass 1 --output baseline.json"
make eval EVAL_ARGS="--baseline baseline.json"
make benchmark-ko EVAL_ARGS="--count 1000 --output-dir ko-run"
make eval EVAL_ARGS="--dataset ko-run/ko-00.json --baseline ko-run/ko-00.report.json"
curl --fail -H 'Content-Type: application/json' --data-binary @ko-run/ko-00.json http://127.0.0.1:5017/api/playground/compare
```

A baseline requires matching documents, labels and question order, plus the same number of configurations. Compare slots A, B and C consistently. New failures, reader errors or scores below `--min-pass` return nonzero. The score is the fraction of correct answers and correct abstentions across all labeled questions. An extraction must match the expected text after trimming and the required file when given. The separate retrieval metric measures reference-file presence in the top K before the coverage filter. A matching span proves literal provenance only. A rejected citation or timeout counts as a failed item. P95 covers retrieval and reading, excluding upload and indexing. Cost uses the supplied blended USD per million tokens. Missing usage or rates stay unknown.

### Korean regression fixtures

`make benchmark-ko` runs 300 deterministic synthetic questions by default. The 1,000-question option combines 50 independent 20-question files across six domains. These repeated templates test identifier matching, alternate phrasing and missing properties. They do not measure real-world QA accuracy. No model or external corpus is used.

| 1,000 synthetic cases | Answer and file | Correct abstentions | Processing errors |
|---|---:|---:|---:|
| A · Keyword | 580 / 750 | 250 / 250 | 0 |
| B · Glossary and reranking | 625 / 750 | 250 / 250 | 0 |

See the [generator](../scripts/playground_korean.py), [evaluation tests](../tests/unit/test_playground_eval.py) and [separate public-data experiments](release-readiness/rag-quality-results.md). For the existing evaluation paths, use `make rag-quality-smoke` for offline tests or `make eval-internal` for the OpenRouter judge with [its own sample format](../data/eval_set.json).
