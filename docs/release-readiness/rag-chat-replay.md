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
