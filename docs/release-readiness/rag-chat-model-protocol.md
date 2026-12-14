# 한국어 문서 채팅 모델 비교 계획

2026년 12월 15일에 [문항과 자료의 지문](rag-chat-model-panels.json)을 고정했다. 이미 결과를 본 [기존 평가](rag-chat-results.md)는 개발 중 회귀 검사에만 쓴다.

## 성공 조건

한 번의 독립 평가에서 **같은 모델과 같은 코드**가 아래 네 기준을 모두 충족해야 한다. 평균이나 반올림한 백분율로 통과 여부를 정하지 않는다.

| 자료 | 검색 대상 | 근거 정답 최소 건수 | 올바른 보류 최소 건수 |
|---|---|---:|---:|
| KLUE-MRC | 한국어 기사 512개 | 32/40 | 32/40 |
| TyDi QA Primary 한국어 | 위키백과 기사 80개의 모든 비어 있지 않은 공식 문단 | 16/20 | 16/20 |

- 실제 비스트리밍 `/chat`에 `use_agent=true`로 요청한다. 질문마다 새 세션을 사용한다. 검색 도구, 한국어 라우팅, 문서 에이전트, 인용 검증과 공개 응답 변환을 거친다. 세션은 메모리에 저장하고 분석 이벤트 전송은 끈다.
- [엄격 채점기](../../scripts/rag_growth_ko_eval.py)의 기존 판정을 유지한다. 정답 표현, 검색된 출처, 인용문 원문 일치, 주석이 가리키는 위치와의 겹침을 모두 검사한다. 보류는 검색에 성공한 뒤 출처 없이 근거 부족을 명시한 응답만 인정한다. 검색 차단, 모델 실패, 인용 누락은 분모에 남긴다.
- 우선 평가 모델은 Gemma 4 12B IT Q4_K_M이다. 별도 비교 모델은 EXAONE 3.5 7.8B Instruct Q4_K_M이다. 같은 문항에서 모델별 최고 점수를 조합하지 않는다. 비교 모델의 결과를 보고 후보를 바꾸면 다음 미사용 묶음에서 다시 검증한다.
- `round-1`부터 순서대로 사용한다. 한번 채점한 자료는 회귀용으로만 쓴다. 후보의 정답 또는 보류 건수가 비교 기준보다 줄거나 오류가 늘면 채택하지 않는다. 실패와 오류도 기록한다.

## 독립성의 범위

[KLUE 공식 train](https://huggingface.co/datasets/klue/klue/tree/349481ec73fff722f88e0453ca05c77a447d967c/mrc)과 [TyDi 공식 train](https://huggingface.co/datasets/google-research-datasets/tydiqa/tree/da78f23f9119363459acbaf46bf89426ff26c259/primary_task)에서 프로젝트의 개발과 평가에 쓰지 않은 문항을 따로 예약했다. KLUE의 공식 validation과 TyDi의 공식 validation, TyDi 학습 파일 0과 1은 제외했다.

이전 평가 입력 44개 파일과 기존 채팅 평가 목록, 저장된 과거 평가·보정 기록의 KLUE 문항 ID, 복원 가능한 로컬 학습 자료도 대조했다. 추가로 확인한 과거 보정 문항 4건과 겹치는 초기 예약안은 예측하기 전에 폐기했다. KLUE 학습 분할에서 과거 기록과 복원 자료로 확인한 ID는 4,863개다. 질문, 제목, 본문, TyDi 문단을 정규화해 중복을 제외했다. KLUE 기사는 연속 다섯 어절 집합의 자카드 유사도가 0.8 이상인 경우도 제외했다.

과거 임시 파일 중 일부가 남아 있지 않아 이전 혼합 학습 자료 전체를 동일하게 복원하지는 못했다. 그 가중치는 사용하지 않는다. 공개 모델의 학습 과정에서 해당 문서를 보았을 가능성은 남는다. 특히 근거 판별기의 모델 카드에는 KLUE와 TyDi가 적혀 있다. 이 검사는 확인 가능한 프로젝트 이력을 기준으로 한 독립 평가다.

기존 TyDi validation에서 이런 중복을 모두 제외하면 새 정답 문항이 남지 않았다. 이번 train 자료는 공식 주석이 하나다. 세 명의 합의를 요구한 이전 표본과 수치를 직접 비교하지 않는다. 예·아니오를 제외하고, 보류는 원 기사에서 문단과 답이 모두 미지정인 경우로 한정한다. [복원 코드](../../scripts/rag_chat_panels.py)는 공식 UTF-8 위치를 유니코드 문자 위치로 바꾸고 [별도 검사](../../scripts/rag_evidence_holdouts_verify.py)로 문단과 정답 구절을 원본과 대조한다.

| 묶음 | TyDi 학습 파일 번호 | 문단 수 |
|---|---:|---:|
| `round-1` | 2 | 3,217 |
| `round-2` | 3 | 2,738 |
| `round-3` | 4 | 3,720 |

## 비교 방법

기존 `checked_korean_span`은 KLUE 기사 한 개 또는 TyDi 문단 세 개를 검사한다. 새 `joint_korean_span`은 기사 두 개 중 한 개, 또는 문단 여덟 개 중 세 개를 선택한다. 독해 점수와 근거 판별 점수, 검색 순위, 질문 주체에 관한 단서를 함께 사용한다. 모델이 고른 문장과 답은 원문에서 다시 대조한다.

TyDi에서는 기존 검색 결과로 기준 모델을 한 번 더 측정한다. 기존 방식은 키워드 검색과 E5의 순위에 각각 `1/(60 + 순위)`를 더한다. 새 방식은 키워드에 `1/(5 + 순위)`, E5에 `2/(5 + 순위)`를 더한다. 순위는 0부터 시작한다. 독해 방식끼리 비교할 때는 두 방식 모두 새 검색을 사용하고 검색 도구의 문단 ID와 순서가 완전히 같아야 한다. 검색과 독해 모두 기본 설정을 유지한다.

## 재현

[기존 모델 준비 안내](rag-chat-results.md#준비)의 `READER`, `VERIFIER`, `E5` 경로와 `DATA`를 설정한다. `DATA` 아래에 `klue-train.parquet`과 `train-00002-of-00012.parquet`을 둔다. 아래 예는 첫 묶음용이다. `GGUF`는 로컬 모델 파일의 절대 경로다. 모델 파일, 원문, 개별 답변은 공개 결과에 넣지 않는다.

| 로컬 별명 | 모델 파일 SHA-256 |
|---|---|
| `onerag-gem` | `0a270ec9fe6b34f4a0d33992b6135117b484ebc4766ab76b51d4ae8c457e4c42` |
| `onerag-exa` | `a7c3f650fd76a2c7cc2f062780c2d7c4a247a89e2d60e7c031c0c9cb26b8954e` |

```sh
llama-server -m "$GGUF" --alias onerag-gem --host 127.0.0.1 --port 18778 \
  -c 4096 -np 1 --cache-ram 0 -fa on --reasoning off --no-ui --no-warmup
```

서버를 켠 상태에서 별도 터미널로 아래 명령을 실행한다. 먼저 로컬 모델 별명, 파일 경로와 해시가 일치하는지 확인한다. 결과는 새 경로에만 쓴다.

```sh
compare_panel() {
  uv run --frozen --extra local-embedding --with pyarrow==22.0.0 \
    python -m scripts.rag_chat_model_comparison \
    --round round-1 --dataset "$1" --source "$DATA/$2" --device mps \
    --reader-dir "$READER" --verifier-dir "$VERIFIER" --embedding-dir "$E5" \
    --model-file "$GGUF" --model-alias onerag-gem --port 18778 \
    --gguf-sha256 0a270ec9fe6b34f4a0d33992b6135117b484ebc4766ab76b51d4ae8c457e4c42 \
    --output "output/round-1-gem-$1.json"
}
compare_panel klue klue-train.parquet
compare_panel tydi train-00002-of-00012.parquet
```

실행 종료 코드 0은 해당 자료에서 통과, 1은 기준 미달, 2는 응답 오류가 포함된 경우를 뜻한다. 실행 설정과 입력을 확인하지 못하면 결과 파일을 만들지 않는다. 다른 모델을 비교할 때는 로컬 파일, 별명, 해시와 출력 경로를 함께 바꾼다. 응답 시간은 각 요청 전체의 중앙값과 95백분위수를 밀리초로 기록하며, 장비와 동시에 실행하는 작업의 영향을 받는다.
