# 한국어 채팅 회귀 평가 재현

[기존 채팅 평가](rag-chat-results.md)의 두 설정 `original`과 `checked_korean_span`을 같은 검색 결과에서 비교한다. `--round`를 지정하면 1~16차에 이미 사용한 질문을 다시 채점한다. 이 결과로 새 질문에 대한 독립 성능을 주장할 수 없다. 실험용 생성 독해기는 이 비교에 포함하지 않는다.

## 입력 자료

[모델과 원본 준비 방법](rag-chat-results.md#준비)에 따라 `DATA`, `READER`, `VERIFIER`, `E5`를 지정한다. 원본 파일은 변환하지 않는다. 실행기는 원본과 문항 목록, 복원한 평가 자료의 해시를 확인한다.

- KLUE는 매회 정답이 있는 질문 40개와 없는 질문 40개를 쓴다. 질문과 정답은 모두 KLUE-MRC에서 가져온다. 1~3차에는 KLUE 기사만 쓴다. 4차부터 [한국어 위키백과](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.ko)의 `train-00000-of-00003.parquet`을 `--wiki-source`로 지정한다. 위키백과 배경 기사는 4차에 107개, 5~16차에 매회 432개로 전체 검색 대상은 512개다. 5차부터는 이전에 색인한 기사에서 뽑은 질문이 포함된다.
- TyDi는 [공식 Primary 학습 자료](https://huggingface.co/datasets/google-research-datasets/tydiqa/tree/da78f23f9119363459acbaf46bf89426ff26c259/primary_task)의 단일 주석 질문을 쓴다. 매회 정답이 있는 질문 20개와 없는 질문 20개, 기사 80개다. 16차 정답 문항 중 7개는 과거에 색인만 한 기사의 질문이다. 원래 평가의 검증 자료 36문항과 따로 집계한다.

| TyDi 회차 | `--source`에 지정할 경로 |
|---|---|
| 1~11 | 차례대로 2, 3, 4, 5, 6, 7, 5, 6, 8, 9, 10번 파일 하나씩. 2번 파일명은 `train-00002-of-00012.parquet`이다. |
| 12 | 11번 파일이 있는 디렉터리 |
| 13~16 | 2~11번 파일을 원래 이름으로 저장한 디렉터리 |

## 16차 실행

저장소 루트에서 실행한다. 출력 파일은 매번 새 경로를 지정한다. KLUE의 `--prefer-exact-mentions`는 두 설정에 동일하게 적용하는 검색 옵션이다. 생략하면 기본 BM25 순위를 사용한다.

```sh
uv run --frozen --extra local-embedding --with pyarrow==22.0.0 python -m scripts.rag_chat_benchmark \
  --dataset klue --round round-16 --source "$DATA/klue-train.parquet" \
  --wiki-source "$DATA/train-00000-of-00003.parquet" --prefer-exact-mentions \
  --reader-dir "$READER" --verifier-dir "$VERIFIER" --device mps --output output/round16-klue.json

uv run --frozen --extra local-embedding --with pyarrow==22.0.0 python -m scripts.rag_chat_benchmark \
  --dataset tydi --round round-16 --source "$DATA/tydi" --embedding-dir "$E5" \
  --reader-dir "$READER" --verifier-dir "$VERIFIER" --device mps --output output/round16-tydi.json
```

## 결과 해석

`scope=regression`에서 `quality_gate`가 참이려면 두 설정 모두 처리 오류가 없어야 한다. 후보의 근거 정답률과 올바른 보류율은 각각 80% 이상이어야 하며, 같은 분모에서 기존 설정보다 낮아진 지표가 없어야 한다. 반올림하지 않는다. 각 자료의 결과를 따로 확인한다.

집계 완료 후 종료 코드 0은 통과, 1은 기준 미달, 2는 처리 오류 포함을 뜻한다. 입력 오류로 실행이 중단되면 결과 파일이 생성되지 않을 수 있다. `--details`에는 질문별 답과 원문 인용이 들어가므로 별도의 비공개 디렉터리를 사용한다. `--round`를 생략하면 [원래 평가의 종료 기준](rag-chat-results.md#실행)을 유지한다.

## 같은 문항의 품질과 응답 시간 비교

기존 실행의 결과 두 벌을 다시 채점할 때는 아래 명령을 쓴다. 두 폴더에 각각 `klue.json`과 `tydi.json`을 둔다. 각 파일은 실행기가 저장한 문항별 응답 배열이다. 예를 들어 `--details` 폴더의 `klue.original.json`과 `klue.checked_korean_span.json`을 서로 다른 폴더의 `klue.json`으로 복사한다. TyDi도 같은 방식으로 준비한다. `PANELS`에는 해당 회차의 `klue.labels.json`, `klue.corpus.json`, `tydi.labels.json`, `tydi.corpus.json`이 있어야 한다.

```bash
uv run python -m scripts.rag_chat_regression \
  --panels "$PANELS" --before "$BEFORE" --after "$AFTER" \
  --output "$OUTPUT/reader-comparison.json"
```

- 문항 ID와 순서, 전체 검색 순위, 독해기에 전달된 문서 순서가 다르면 비교를 중단한다. 원문에서 인용과 답변의 위치를 확인하고 기존 채점기로 두 결과를 다시 채점한다. 실패한 요청도 분모에 남긴다.
- `gains`는 새로 맞힌 문항 수, `regressions`는 이전에 맞혔지만 실패한 문항 수다. 원문과 문항별 답변은 출력하지 않는다. 출력 파일은 새 이름을 사용한다.
- 합산 중앙값은 개별 요청 시간을 모두 모아 계산한다. 5초 목표는 반올림 전 값으로 판정한다. 같은 모델, 기기, 캐시 조건에서 예열 후 문항마다 실행 순서를 교대해야 속도 차이를 해석할 수 있다. 이 도구는 실행 당시의 기기와 캐시 조건까지 판별할 수 없다.
- 이미 결과를 확인한 문항의 재채점이므로 `independent`와 `release_eligible`은 항상 `false`다. 실험 기능의 기본 적용 여부는 새 독립 평가에서 별도로 판단한다.

## 16차 응답 속도와 정확도 확인

2026년 12월 17일에 이미 채점한 120문항을 Apple M4 24GB에서 다시 측정했다. 원문을 보낸 뒤 응답과 인용을 확인할 때까지의 `/chat` 시간을 합산한다. 검색 색인 생성과 모델 예열은 제외한다. 프롬프트 캐시와 답변 캐시를 사용하지 않는다. 새 독립 평가와 기본 설정 변경은 보류했다.

### 생성 모델을 쓰는 실험용 독해기

[기존 결과](rag-chat-latency-baseline.json)와 [MLX 가속 후 결과](rag-chat-latency-mlx.json)의 원본 자료 해시, 검색 순서, 응답 시간 필드를 뺀 전체 응답의 해시를 각각 확인했다. 정답과 보류 분모에는 검색 실패도 포함한다.

| 문항 | 근거 정답 | 올바른 보류 | 중앙값 전 → 후 | 가속 후 5초 이내 |
|---|---|---|---|---|
| KLUE | 33/40 | 38/40 | 10.29초 → 4.06초 | 42/80 |
| TyDi | 16/20 | 20/20 | 6.43초 → 3.91초 | 21/40 |
| 합산 | 49/60 | 58/60 | 9.65초 → 4.02초 | 63/120 |

- 동일한 Gemma 4 12B IT Q4_K_M과 두 한국어 RoBERTa 체크포인트를 사용했다. 질문 56건이 생성 모델을 호출했다. 95백분위는 32.47초에서 22.15초로 바뀌었다. 57건은 여전히 5초를 넘었다.
- TyDi와 KLUE를 각각 고정된 순서대로 한 번씩 실행했다. KLUE 59번째 질문에서 이전과 같은 검색 실패가 발생했다. 실패 시간을 무한대로 두어도 합산 중앙값은 4.06초다.
- 이전 기록과 이번 실행 사이에 기기 부하를 통제하지 못했다. 환경 전체의 전후 비교로 해석한다. 실험용 독해기는 별도 연구 브랜치에 유지한다. 공개 Playground의 응답 속도는 이 실험에 포함하지 않았다.

실험 실행자가 보관한 16차 자료와 응답 파일이 있으면 아래 명령으로 목표를 검사할 수 있다. `PANELS`에는 앞서 설명한 네 파일 외에 `klue.questions.json`과 `tydi.questions.json`도 필요하다. `AFTER`는 실험용 독해기의 두 응답 파일이 있는 폴더다.

```bash
uv run --frozen python -m scripts.rag_chat_latency \
  --panels "$PANELS" --responses "$AFTER" --output "$OUTPUT/latency.json"
```

자료, 질문 순서, 검색 순위, 실제 전달 문서, 원문 위치가 맞아야 채점한다. 각 자료의 근거 정답과 올바른 보류가 이전 이상이고 오류가 늘지 않은 상태에서 전체 120문항의 중앙값이 5초 이하여야 종료 코드 0을 반환한다. `identical_responses`는 문항별 답변과 인용까지 모두 같은지 표시한다.

### 메인에 포함된 비생성 독해기

[별도 교차 측정](rag-chat-latency-checked.json)에서는 `checked_korean_span`으로 기존 PyTorch MPS와 선택형 MLX 0.31.2 FP16을 문항마다 순서를 바꿔 실행했다. 두 검증기를 각각 예열하고 KLUE는 1개 기사, TyDi는 3개 문단을 전달했다. 응답은 시간 필드를 제외하고 120건 모두 일치했고 118건의 속도가 개선됐다. 중앙값은 1.14초에서 0.75초로 줄었다. 근거 정답과 올바른 보류는 KLUE 21/40과 33/40, TyDi 9/20과 17/20이다.

Apple GPU에서 위 16차 실행 예시의 `uv run` 옵션에 `--with mlx==0.31.2`를 추가하고, 평가 옵션에 `--device mps --mlx-encoder`를 지정한다. 이 옵션은 독해기와 검증기에만 적용된다. MLX는 벤치마크용 선택 설치이며 일반 설치와 서비스 기본 설정은 그대로다. 자료 원문과 개별 답변은 저장소에 올리지 않는다.
