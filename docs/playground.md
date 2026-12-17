# OneRAG Playground

[한국어](#사용-방법) · [English](#usage) · [Sample](../frontend/src/playground/sample.json) · [Public dataset results](release-readiness/rag-quality-results.md)

[동일 모델로 검색기 3종 비교](framework-benchmark.md) · [반례 제보와 도입 사례](community.md)

## 페이지와 셀 확인

**문서 변경 → 파일 선택**에서 미리 보고 적용합니다. 비교를 실행하면 추출한 내용과 위치가 서버로 전송됩니다. 파일 자체는 브라우저에서 처리합니다. 공개 서버에는 공개 자료만 사용하세요.

비교 결과나 일괄 평가의 각 답변에서 **페이지 텍스트 확인** 또는 **같은 행의 셀 확인**을 펼치면 해당 페이지의 추출문이나 같은 행의 값을 확인할 수 있습니다. 선택한 답변에 표시가 붙습니다.

- 텍스트 PDF는 100페이지 이내여야 합니다. 첫 장을 1페이지로 셉니다. 이미지에만 글자가 있는 스캔본과 비밀번호가 필요한 파일은 지원하지 않습니다. PDF의 복잡한 시각적 표는 페이지 단위로 확인하세요.
- UTF-8 CSV와 마크다운 표에는 표 번호와 셀 주소를 표시합니다. 첫 행이 머리글이며 마크다운 구분선은 행 번호에서 제외합니다. 표의 첫 열과 열 제목으로 검색용 항목을 만듭니다. 예를 들어 세 번째 열의 값 35 kg에 대해 `MX-12 적재 중량: 35 kg`을 검색합니다. 셀 주소는 값 부분에만 연결됩니다.
- XLSX는 표시된 시트의 첫 번째 비어 있지 않은 행을 제목으로 사용합니다. 수식, 숨김 시트·행·열은 제외합니다. 날짜나 통화처럼 서식이 있는 값은 저장된 원시 숫자로 읽힐 수 있습니다. 셀 주소는 빈 행과 열을 포함한 실제 주소입니다. 매크로, XLS, 병합 셀 복원은 지원하지 않습니다.
- PDF와 XLSX는 각 5 MiB 이내이며 XLSX에서 읽는 XML은 총 8 MiB까지입니다. 추출 후 파일당 8만 자, 총 10만 자와 검색 구절 1,500개 이내로 준비하세요. 추출한 텍스트를 수정하면 위치 연결을 해제합니다.
- 위치는 입력자가 제공한 추출 정보입니다. 서버는 답변이 해당 구간에 완전히 들어오는지 확인합니다. 파일의 진위나 원본의 레이아웃은 검증하지 않습니다. 개별 결과와 재실행 JSON에 위치를 포함하고 공유 보고서에서는 뺍니다.

## 읽기 전용 보고서

비교나 일괄 평가를 실행한 다음 **내보내기 → 보고서 열기**에서 공유할 화면을 확인합니다. **링크 복사**로 전달하거나 브라우저 인쇄 메뉴에서 PDF로 저장할 수 있습니다. 복사 권한이 없으면 링크 입력란을 직접 복사하세요.

- 링크를 가진 누구나 공개 Playground에서 검색 설정, 정답·출처 일치 수, 올바른 보류 수, 오류, P95와 문항별 판정을 확인할 수 있습니다. 정답을 지정하지 않은 단건 비교는 미채점으로 표시합니다.
- 요약을 링크의 `#report` 뒤에 담습니다. 링크를 만들 때 서버에 저장하지 않습니다. 공개 화면은 모델을 호출하거나 평가를 재실행하지 않습니다. 내용을 바꿀 수 있으므로 인증된 측정 기록으로 사용하지 마세요. 이미 전달한 링크는 회수할 수 없습니다.
- 원문, 파일명, 질문, 답변, 인용 구절, 모델 ID, 키는 링크에서 제외합니다. 기존 JSON 내보내기에는 민감한 내용이 포함될 수 있습니다.

## 사용 방법

1. 저장소 루트에서 `make eval`로 샘플을 검사하거나 `make playground`를 실행하고 [로컬 화면](http://127.0.0.1:5017/playground)을 엽니다. 처음 설치할 때 Python 3.11 이상과 uv가 필요합니다. 웹은 Node.js 20과 npm도 사용합니다.
2. 기본 질문에서 **50 kg**이 강조되는지 확인합니다. **AR-200의 탑재 무게는?** 으로 바꾸면 한국어 검색만 같은 구절을 찾습니다. **AR-200의 제조국은?** 에는 둘 다 답변을 보류합니다.
3. **문서 변경**에서 텍스트를 붙여넣거나 TXT, MD, CSV, PDF, XLSX 파일을 엽니다. 문서 적용 시 이전 문항을 교체하고 `항목: 값` 형식의 줄에서 초안을 만듭니다. 초안은 직접 검토하고 답이 없는 질문을 추가하세요.
4. **구성**에서 두세 개의 검색 조건을 정합니다. **검색 과정**은 재정렬 전후 순위, 점수, 일치율, 원문 위치를 표시합니다. **일괄 평가**에서는 문항별 기대 답변과 지정한 출처를 검사합니다. 새 실패는 같은 문서와 문항을 직전 평가와 비교하거나 현재 구성 A와 비교한 결과입니다.
5. **구성 저장**은 브라우저에 검색 조건과 모델 ID, 단가만 저장합니다. 문서나 관리자 키는 포함하지 않습니다. 저장한 구성은 직접 불러옵니다. **내보내기**에서 결과표, 재실행용 전체 입력, 특정 구성의 API 요청 본문을 각각 받을 수 있습니다. 원문과 검색 구절이 포함될 수 있으니 공유 전에 검토하세요.

### 사용 사례

[고객센터](https://demo-frontend-production-3c93.up.railway.app/playground?example=support) · [제품 사양서](https://demo-frontend-production-3c93.up.railway.app/playground?example=specs) · [사내 규정](https://demo-frontend-production-3c93.up.railway.app/playground?example=policy)

각 링크를 열면 대표 질문 한 건을 자동 비교합니다. **일괄 평가 → 평가 실행**으로 해당 사례의 여섯 문항을 확인할 수 있습니다. 화면에서 예시를 바꾸면 이전 결과가 지워집니다. 원하는 질문을 확인한 뒤 비교를 실행하세요.

| 업무와 원본 | 첫 질문에서 확인할 점 | 보류해야 할 경우 | 키워드 / 한국어 |
|---|---|---|---|
| [고객센터](../frontend/src/playground/support.json) | 토요일 운영시간은 10:00~13:00입니다. 평일과 구분합니다. | 일요일 운영 시간과 교환 소요 기간은 안내에 없습니다. | 5/6 · 6/6 |
| [제품 사양서](../frontend/src/playground/specs.json) | MX-12의 탑재 무게는 35 kg입니다. MX-120의 120 kg과 구분합니다. | 배터리 교체 비용과 미등록 모델의 중량은 알 수 없습니다. | 3/6 · 6/6 |
| [사내 규정](../frontend/src/playground/policy.json) | 정산 증빙에 대해 교육 규정과 정산 안내가 서로 달라 답을 보류합니다. | 상충하는 증빙과 아직 공지하지 않은 2027년 한도입니다. | 6/6 · 6/6 |

각 사례는 정답과 출처가 있는 네 문항, 보류할 두 문항으로 구성됩니다. 가상 문서로 동작을 보여주는 예시입니다. 고객사 도입 실적이나 독립 성능 지표로 사용하지 않습니다.

```sh
make eval EVAL_ARGS="--dataset frontend/src/playground/support.json"
make eval EVAL_ARGS="--dataset frontend/src/playground/specs.json"
make eval EVAL_ARGS="--dataset frontend/src/playground/policy.json"
```

### 확인하기 어려운 문항을 찾는 법

- **예시 선택**에서 **조건과 충돌 · 30문항**을 골라 **일괄 평가**를 실행합니다. **실패**는 한 구성이라도 틀린 질문을, **결과 차이**는 답·상태·인용 파일이 달라진 질문을 보여줍니다. **새 실패**는 같은 자료와 문항으로 직전 실행에서 통과했던 구성이 실패한 경우입니다. 필터와 질문 검색을 함께 써도 원래 번호를 유지합니다.
- **프리미엄 요금제 월 요금은?** 이라는 질문에 같은 조건의 두 문서가 다른 금액을 제시하면 답변을 보류합니다. **검색 과정**에서 출처와 후보를 확인하세요. 키와 값이 있는 문서에서는 검색어 일치율 설정이 50% 이상일 때 항목에 없는 조건을 엄격히 확인합니다. 50% 미만은 부분 일치를 허용합니다. 모델명·연도·최대와 최소·측정 단위 등은 별도 확인합니다. 가격, 무게, 이익률처럼 조건을 빼면 뜻이 달라지는 지표는 일반 문장에서도 조건을 확인합니다. 예를 들어 적재 한도만 명시된 문서에서 로봇 자체의 무게를 묻는다면 답을 보류합니다.
- 기본 예시에서 **AR-200의 최대 적재 중량과 출하 단가를 각각 kg와 USD로 알려 주세요.** 라고 물으면 두 구절을 따로 인용합니다. 두 항목 중 하나라도 근거가 없으면 답 전체를 보류합니다. **2025년 1분기 매출과 순이익률을 각각 알려 주세요.** 에서는 두 항목 모두 같은 분기를 조회합니다. 두 번째 항목에 다른 모델명, 연도, 분기를 쓰면 해당 조건을 우선합니다. **그 모델의 충전 시간은?** 이라고 이어서 물을 때는 이전 질문 연결을 선택하세요. 한 모델이나 분기로 좁힐 수 없는 경우에는 모델명과 분기를 직접 적어 주세요.
- `make eval EVAL_ARGS="--sample-corpus --min-pass 1"`은 [제품 사양서](../data/sample_corpus/product_spec.md)와 [분기 보고서](../data/sample_corpus/quarterly_report.txt)를 원문 그대로 사용합니다. [기존 4문항](../data/sample_corpus_golden_ko.json)의 세션별 이전 질문만 연결합니다. 정답과 지정 파일은 채점 단계에서만 사용합니다.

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

[Compare retrievers](framework-benchmark.md#english) · [Community guide](community.md#english)

**Change files** supports text PDFs up to 100 pages, CSV and Markdown tables and XLSX. Files are parsed in the browser. Running a comparison sends extracted text and locations to the server. Limit PDFs and workbooks to 5 MiB each. Use the first row for headers. The browser skips hidden sheets, rows, columns and formulas, and reads raw cell values without display formatting. Scans and password-protected files are unsupported. Editing text detaches its locations. Citations refer to the extracted text, with original page numbers or sheet and cell addresses when available.

**Export → View report** opens a read-only summary on the public Playground. Anyone with the link can read or change the encoded metrics and outcomes. The link omits document names, text, questions, answers, model IDs and credentials. The summary does not re-run the models. Review full JSON files separately before sharing.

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

### Use cases

[Customer support](https://demo-frontend-production-3c93.up.railway.app/playground?example=support) · [Product specifications](https://demo-frontend-production-3c93.up.railway.app/playground?example=specs) · [Internal policies](https://demo-frontend-production-3c93.up.railway.app/playground?example=policy)

Each link loads fictional Korean documents and runs one question. Select **Benchmark** and **Evaluate** to check four grounded answers and two abstentions. The support case distinguishes Saturday from weekday hours. The specifications case separates MX-12 (35 kg) from MX-120 (120 kg). Two expense policies disagree about required receipts, so the reader should abstain. These examples demonstrate the interface and are excluded from independent evaluation.

### Review difficult cases

Select **Constraints · 30 cases** and run **Benchmark**. Filter failures, different answers or source files, and newly failing questions. Search within the filtered questions. Original case numbers stay stable. **Trace** shows missing terms, document scope and rejected candidates. Equally specific key/value matches with conflicting values are checked before truncating to top K. This rule does not detect every conflict in prose.

For Korean questions asking for two fields with `각각`, both fields need evidence. A single product code, year or quarter in the first field also applies to the second unless that field supplies its own value for that qualifier.

A minimum coverage of 50% or higher requires all normalized field constraints on key/value lines. Lower thresholds allow partial matches. The same constraint check applies to selected metrics in prose, including prices, weights, margins and costs. For example, payload capacity alone cannot establish the weight of the machine. Identifiers, numeric qualifiers, extrema and supported units are checked separately. A short document heading can qualify a row. An unambiguous reporting year and quarter can supply scope in Korean search. Search uses a small glossary, so review matches where the domain makes similar terms mean different things.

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

A single interactive question can omit labels. Batch questions require an expected answer or `abstain: true`. Source is optional. Use unique names and up to 10 UTF-8 text documents, 80,000 characters per file, 100,000 total, 1,500 passages per configuration and 1 MiB per JSON request. Each experiment accepts 1–3 configurations, 1–30 questions and at most 30 model invocations. For a single answer the model returns JSON with `passage`, `answer` and `start` or just `{"abstain":true}`. The index and start are zero-based relative to the accepted passages. Offsets in returned evidence use Unicode code points in the full file with exclusive ends.

For an explicit two-field Korean question with `각각`, the engine looks up both fields separately. Top K applies per field. The reader receives a single request containing two ordered passage lists and must return `{"parts":[{"passage":0,"answer":"…","start":0},{"passage":0,"answer":"…","start":0}]}` or `{"abstain":true}`. Each index is local to its corresponding list. Each part must pass exact span verification. A successful pair has two ordered `citations` and a null `evidence`. Use `source` and `second_source` to require both files. For a follow-up, `previous_question` can provide a unique product identifier or quarter. Other cases never supply implicit context. Replay payloads can contain the previous question, so review them before sharing.

**Export** can save a report, the complete replay payload or one effective configuration with documents and questions. Reports include retrieved text. Saved browser configurations include only parameters, reader IDs and price estimates. Review the data before sharing. With the standalone server running, try the following in a second terminal. Use new output paths because existing reports are protected.

```bash
make eval EVAL_ARGS="--sample-corpus --min-pass 1"
make eval EVAL_ARGS="--dataset frontend/src/playground/counterexamples.json"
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
| B · Glossary and reranking | 665 / 750 | 250 / 250 | 0 |

Before the retrieval update the glossary configuration scored 625 / 750 on the same answerable cases. The 40 additional passes come from a repeated inspection-interval paraphrase. Unresolved warranty and leave paraphrases account for the remaining 85 misses. The [30 counterexamples](../frontend/src/playground/counterexamples.json) check separate failure modes such as misleadingly similar charges, years and conflicting values. Both sets are development fixtures.

See the [generator](../scripts/playground_korean.py), [evaluation tests](../tests/unit/test_playground_eval.py) and [separate public-data experiments](release-readiness/rag-quality-results.md). For the existing evaluation paths, use `make rag-quality-smoke` for offline tests or `make eval-internal` for the OpenRouter judge with [its own sample format](../data/eval_set.json).
