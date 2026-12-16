# 한국어 문서 채팅의 근거 정답과 보류

2026년 12월 15일 · [평가 전 고정한 코드](https://github.com/notadev-iamaura/OneRAG/tree/87d4af5a827b7cc596edb470bebff48f57dd7659) · [검사 계획](rag-chat-protocol.md) · [점수와 파일 해시](rag-chat-results.json)

**근거 없는 답변은 줄었고, 근거 정답 수는 같았다.** 정답을 찾아야 하는 58문항에서 두 구성은 각각 34건씩 답과 출처, 인용 위치까지 맞혔다. 보류해야 하는 58문항에서 잘못 답한 수는 17건에서 8건으로 줄었다. 반대로 답할 수 있었던 문항에서 보류한 수는 7건에서 13건으로 늘었다. 새 방식은 선택 사항이며 기본 설정을 유지했다.

## 결과

| 별도로 고정한 문항 | 근거 정답 | 올바른 보류 | 처리 실패 | 개선 후 통과 |
|---|---:|---:|---:|---:|
| KLUE-MRC | 23 → 23 / 40 | 31 → 36 / 40 | 2 → 2 | 59/80 |
| TyDi QA 한국어 | 11 → 11 / 18 | 9 → 13 / 18 | 0 → 0 | 24/36 |

기존 `original`과 선택 설정 `checked_korean_span`을 비교했다. 두 구성에서 각 질문의 검색 결과 ID와 순서가 모두 같았다. 두 구성 모두 긴 문서 처리와 공개 인용 수정이 적용된 상태다. 두 자료에서 각각 근거 정답과 올바른 보류가 모두 80% 이상이어야 하는 목표는 **미달**이다. KLUE는 올바른 보류만 기준을 넘었다.

- KLUE에서는 정답 1건을 새로 맞히고 기존 정답 1건을 놓쳤다. 보류는 5건이 새로 통과했다. TyDi에서는 보류 4건이 새로 통과했다. 전체 116문항 중 74건에서 83건으로 늘었다. 제시한 답 중 엄격하게 맞은 비율은 34/67에서 34/52로 달라졌다.
- 개선 후 95% 윌슨 신뢰구간은 KLUE 근거 정답 42.2–71.5%, 보류 76.9–96.0%다. TyDi는 각각 38.6–79.7%, 49.1–87.5%다. 소표본이며 고객의 실제 질문 분포를 대표하지 않는다.
- KLUE에서 한 문항은 검색 전에 차단됐다. 다른 한 문항은 검색 후 검증 가능한 인용을 제공하지 못했다. 두 방식에서 각각 같은 두 문항을 실패로 계산했다. 한글 단어를 슬래시로 구분한 문구도 경로처럼 처리될 수 있다. 경로 보호는 유지했다. 그래서 이번 실행의 종료 코드는 KLUE 2, TyDi 1이다.
- 검색 순위만 보면 정답 문서가 판독 범위에 든 수는 KLUE 34/40, TyDi 15/18이다. 두 자료에서 정답이 있는 58문항 중 4건은 검색 상위 8건에 없었고 5건은 판독 범위 밖이었다. 기존 채점기는 응답 오류를 검색 성공으로 인정하지 않으므로 KLUE 검색 성공 집계는 33/40이다. 모든 문항을 정답률 분모에 포함했다.
- 개선 후 두 자료에서 답은 했으나 틀린 양성 문항 10건은 출처 불일치 4건, 답 표현 불일치 5건, 주석 위치 불일치 1건이다. 인용 위치는 같은 본문에 같은 답이 여러 번 등장할 때도 별도로 검사한다.

## 적용 범위

비스트리밍 채팅 API를 로컬에서 호출했다. 실제 문서 검색, 독해, 근거 검증, 응답 직렬화를 거쳤다. 세션과 이벤트 수집은 테스트용으로 분리했다. 외부 생성 API나 운영 서버를 호출하지 않았다. 응답 시간은 같은 기기에서 다른 검사와 겹쳤으므로 운영 지연을 추정하는 데 쓰지 않는다.

선택 모드는 `mcp.agent.require_evidence_quotes`를 켜고 로컬 한국어 모델을 준비한 뒤 다음과 같이 설정할 수 있다. 기존 설정에서 아래 항목만 병합한다. `cpu` 환경은 별도 배치 성능을 측정하지 않았다.

```yaml
mcp:
  agent:
    require_evidence_quotes: true
    extractive_reader:
      implementation: ko_encoder
      evidence_policy: checked_korean_span
      model_dir: /models/ko-reader
      sufficiency_model_dir: /models/ko-verifier
      device: cpu
      top_k: 1
```

개발 단계에서 사용한 자료는 위 표와 분리했다. 기존 KLUE 80문항에서 근거 정답은 21→22/40, 보류는 28→33/40이었다. 기존 TyDi 32문항에서 근거 정답은 6→6/16, 보류는 8→15/16이었다. 개발 자료에서 후보를 선택했다. 최종 평가에는 고정한 코드와 문항을 사용했다. 이번 최종 표본은 이후 회귀 검사에만 사용한다.

## 재현 방법

[검사 계획과 표본 선택 방법](rag-chat-protocol.md) · [고정 목록](rag-chat-holdout.json) · [평가 코드](../../scripts/rag_chat_benchmark.py)

이 실험은 `/chat`에 `use_agent=true`를 전달해 로컬 문서 에이전트를 검사한다. 독해기는 문서에서 짧은 답을 추출한다. 기본 채팅, 스트리밍, 외부 생성 모델이나 운영 인덱스를 사용한 결과로 일반화할 수 없다. 실험은 독립 프로세스에서 실행한다. 서버와 같은 프로세스에 가져와 실행하지 않는다.

이미 사용한 문항을 다시 채점하려면 [1~16차 회귀 평가 재현 방법](rag-chat-replay.md)을 따른다.

### 준비

공식 원본 두 파일을 아래 이름으로 받아 `DATA` 경로에 둔다. 실행기는 파일 해시와 문항·문서·주석을 복원한 결과의 해시를 모두 검사한다. 원본과 모델은 저장소에 포함하지 않는다.

| 파일 | 고정한 공개 버전 |
|---|---|
| `klue-train.parquet` | [KLUE-MRC train-00000-of-00001.parquet](https://huggingface.co/datasets/klue/klue/blob/349481ec73fff722f88e0453ca05c77a447d967c/mrc/train-00000-of-00001.parquet) |
| `tydi.parquet` | [TyDi QA Primary validation-00000-of-00001.parquet](https://huggingface.co/datasets/google-research-datasets/tydiqa/blob/da78f23f9119363459acbaf46bf89426ff26c259/primary_task/validation-00000-of-00001.parquet) |

아래 버전의 모델 설정, 토크나이저, safetensors 파일을 로컬 폴더에 준비한다. 모델 카드에 명시된 학습 자료와 사용 조건을 함께 확인한다.

| 환경 변수 | 모델 | 확인한 가중치 SHA-256 |
|---|---|---|
| `READER` | [oceann315/klue-roberta-large-korquad-v1](https://huggingface.co/oceann315/klue-roberta-large-korquad-v1/tree/2f75d2cc5144ac6719e86e96eca9215a94014f97) | `b55bdfc6c8ccc6a11aa3b8971474ba9b69ade8fbbf5f466808de1a7d8b3b1d2e` |
| `VERIFIER` | [mmetamong/ko-decision-roberta-large](https://huggingface.co/mmetamong/ko-decision-roberta-large/tree/4c38909ebec2e712d7c1d4e578847ad0ff7f6654) | `7b6ac5dbac2c1bad001f730b019d0e416ffdeb9e487a996fb36440323b605655` |
| `E5` | [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3) | `1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477` |

### 실행

저장소 루트에서 `DATA`, `READER`, `VERIFIER`, `E5`를 지정하고, 새 출력 파일명을 사용한다. 의존성을 처음 설치할 때는 인터넷 연결이 필요하다. 기록된 비교는 macOS의 MPS를 사용했다. 다른 기기에서는 `--device cpu` 또는 `--device cuda`로 바꿀 수 있으며 부동소수점 오차에 따라 순위와 판정이 달라질 수 있다.

```sh
uv run --frozen --extra local-embedding --with pyarrow==22.0.0 python -m scripts.rag_chat_benchmark \
  --dataset klue --source "$DATA/klue-train.parquet" --device mps \
  --reader-dir "$READER" --verifier-dir "$VERIFIER" --output output/chat-klue.json

uv run --frozen --extra local-embedding --with pyarrow==22.0.0 python -m scripts.rag_chat_benchmark \
  --dataset tydi --source "$DATA/tydi.parquet" --device mps --embedding-dir "$E5" \
  --reader-dir "$READER" --verifier-dir "$VERIFIER" --output output/chat-tydi.json
```

기본 결과에는 점수, 분모, 모델·표본 지문과 두 구성 간 새 통과 및 새 실패 수를 담는다. `--details`로 별도 디렉터리를 지정하면 원문 인용과 문항별 추론 결과가 포함되므로 공개 전 검토해야 한다. 결과를 읽을 때는 `statuses.error`, `no_retrieval`을 먼저 본다. 입력 오류나 처리 실패가 있는 경우는 정상 통과로 판정하지 않는다. 집계가 완료된 경우 종료 코드 0은 두 지표 모두 80% 이상, 1은 목표 미달, 2는 처리 오류가 포함된 비교를 뜻한다.
