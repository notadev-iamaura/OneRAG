# 한국어 문단 검색 및 독해 전이 평가

기존 120문항과 겹치지 않는 공개 자료에서 검색과 답변을 따로 측정한다. 이 실험의 문항 선택과 채점 기준은 첫 답변을 받기 전에 고정했다. 동일 문항을 다시 평가하면 회귀 검사로 기록한다.

## 자료와 범위

- [LG CNS KorQuAD 2.0](https://huggingface.co/datasets/LGCNS/KorQuAD_2.0/tree/383f6a3d4efd5f238b4df7181d0af182f0ea8ff1/data)의 공식 검증 질문 80개를 사용했다. [배포 안내](https://korquad.github.io/)에 따라 원문과 개별 인용문은 재배포하지 않는다.
- 한 제목에서 서로 다른 문단을 참조하는 질문 두 개를 고른다. 한 문단은 색인에 넣고 다른 문단은 제외한다. 다른 제목에서 가져온 배경 문단 40개를 추가한다. HTML 태그를 제거한 본문에서 답의 시작과 끝을 다시 대조한다.
- 정답이 있는 문항 40개는 정답 문자열, 출처, 주석과 겹치는 답의 위치, 주석을 포함한 원문 인용까지 맞아야 한다. 보류 40개는 원래 답이 있는 질문에서 근거를 제외해 만들었다. 유니코드와 대소문자를 정규화하고 공백과 구두점을 제거한 뒤에도 보류 문항의 정답이 어떤 제목과 본문에도 나타나지 않아야 한다. 해석상 같은 뜻의 다른 표현이 남을 수 있다.
- KorQuAD 1 학습·검증, KLUE-MRC 학습·검증, TyDi Primary 한국어 검증 및 학습 파일 2~11의 제목과 질문, 과거에 사용한 위키백과 파일의 전체 제목을 중복 검사에 사용한다. TyDi 1번 파일은 열지 않았다. 기반 모델의 사전 학습 노출까지 배제할 수는 없다.
- 이 결과는 별도 문단 전이 실험이다. 공식 KorQuAD 리더보드 평가와 KLUE·TyDi 독립 평가에 합산하지 않는다. 실험용 독해기의 기본 적용은 계속 보류한다.

## 문서 채팅 전이 결과

실험용 독해기의 120문항 설정을 고정한 다음 새 80문항으로 `/chat`을 한 번 실행했다. 모델과 실행기의 SHA-256이 회귀 검사 때와 같음을 실행 전후 확인했다. [공개 집계](release-readiness/korquad-focused.json)에서 **근거 정답 22/40, 올바른 보류 38/40**을 기록했다. 근거 정답률이 55%여서 실험용 독해기를 서비스 기본으로 채택하지 않았다.

- 정답 문항 40개 중 37개에서 근거 문단을 상위 8개 안에 찾았다. 검색된 37건 중 22건에서 답과 인용 위치까지 맞혔다. 역사 질문 2건은 보안 규칙이 ‘공격’이라는 단어를 감지해 검색 전에 차단했다.
- 보류 문항에서는 올바른 보류 38건, 오답 1건, 검색 결과가 없는 실패 1건이었다. 위의 차단까지 총 3건을 처리 실패로 분모에 남겼다.
- 원문과 모델 응답은 공개 저장소에 올리지 않는다. 실험용 생성 독해기 코드는 별도 연구 브랜치에 보관한다. 이 실험과 아래 공개 검색기 비교는 독해기와 검색 깊이가 다르다.

## 공통 독해기로 검색기 비교

각 검색기에 같은 제목과 문단 80개를 제공했다. 정답을 보지 않고 후보를 최대 3개 선택했다. 순번마다 검색기 실행 순서를 바꿨다. [공개 비교 결과](release-readiness/korquad-comparison.json)의 독해기는 모두 `checked_korean_span`으로 동일하다. 검색 후보가 없을 때는 독해기 호출 없이 실패로 집계했다. 표의 ‘빈 검색’은 정답 문항과 보류 문항에서 각각 후보가 없었던 건수다.

| 검색 구성 | 1위 적중 | 상위 3개 적중 | 근거 정답 | 올바른 보류 | 빈 검색 (정답 / 보류) |
|---|---:|---:|---:|---:|---:|
| OneRAG 문서 채팅 BM25 | 39/40 | 39/40 | 23/40 | 38/40 | 0 / 1 |
| OneRAG Playground | 19/40 | 19/40 | 13/40 | 2/40 | 21 / 37 |
| LangChain Community BM25 | 36/40 | 40/40 | 24/40 | 34/40 | 0 / 3 |
| LlamaIndex BM25 | 35/40 | 39/40 | 23/40 | 34/40 | 0 / 3 |

- Playground의 한국어 검색·재정렬과 두 외부 BM25는 같은 용어 집합을 사용했다. 이 세 방식의 첫 결과를 확인한 뒤 문서 채팅용 구성을 추가해 전체를 재실행했다. 앞선 세 방식의 검색 순위와 집계는 그대로였다. 추가 구성은 Kiwi 형태소 분석, 제목 연결과 정확한 명칭 우선 설정을 사용했다. 최종 채점은 동일하지만 토큰화와 검색 정책의 차이도 포함된다.
- 문서 채팅용 BM25에서 1위로 찾은 정답 문단 39개 중 23개만 최종 근거 정답으로 이어졌다. LangChain과 정답 수 차이는 1건이다. 보류 여부까지 합산해 프레임워크 전체 성능으로 일반화하지 않는다.
- Playground는 제품 번호와 수치 조건이 중요한 예시를 기준으로 설정됐다. 후보가 하나도 없는 58건을 다시 확인했다. 첫 후보가 질문 용어 일치 기준에 못 미친 경우가 47건, 제약 조건을 충족하지 못한 경우가 6건, 후보 자체가 없는 경우가 5건이었다. 화면에서 ‘근거 부족’이 보여도 이 평가에서는 빈 검색을 올바른 보류로 인정하지 않는다. [기존 예시 56문항](framework-benchmark.md)과 분리해 해석한다.
- 직접 검색 비교에서는 같은 질문을 모두 검색기에 전달한다. 위의 채팅 평가와 달리 보안 라우터를 거치지 않는다. 문서 채팅용 검색 순위를 대조한 결과 보안 규칙에서 차단된 2건을 제외한 78건에서 상위 3개가 일치했다.

## 2.1.0 후보 회귀 검사 · 2026년 12월 24일

[기존 측정 시점](https://github.com/notadev-iamaura/OneRAG/tree/fc0dbca8980e84fe85362b528583c33adb808a59)의 80문항을 다시 사용했다. 원래 문단, 질문, 정답, 순서와 채점 기준을 유지했다. 아래는 [후보 버전의 집계](release-readiness/korquad-regression-2.1.json)다. 앞 표는 당시 결과를 보존한 것이다.

| 검색 구성 | 1위 적중 | 상위 3개 적중 | 근거 정답 | 올바른 보류 | 빈 검색 (정답 / 보류) |
|---|---:|---:|---:|---:|---:|
| OneRAG Playground | 21/40 | 21/40 | 15/40 | 2/40 | 19 / 37 |
| OneRAG 문서 채팅 BM25 | 39/40 | 39/40 | 23/40 | 38/40 | 0 / 1 |
| LangChain Community BM25 | 36/40 | 40/40 | 24/40 | 34/40 | 0 / 3 |
| LlamaIndex BM25 | 35/40 | 39/40 | 23/40 | 34/40 | 0 / 3 |

- Playground에서 의문사를 모두 검색 조건에서 빼면 추가로 찾은 5건 중 2건이 오답이었다. 나머지 조건을 모두 확인하거나 문서 제목 등으로 범위를 확인할 수 있을 때만 별도로 처리했다. 기존에 후보가 있던 22건의 순위는 같고, 새로 찾은 2건은 정답과 근거가 모두 맞았다. 빈 검색 56건은 계속 실패로 집계했다.
- [Kiwi 0.23.2 비교](release-readiness/korquad-kiwi-0.23.2.json)에서는 문서 검색 80건 중 12건에서 검색 순서나 후보가 바뀌었다. 1위 적중은 39건에서 40건, 근거 정답은 23건에서 24건으로 늘었지만 올바른 보류가 38건에서 37건으로 줄었다. 2.1.0의 잠금 파일은 Kiwi 0.22.2를 유지하고 신규 설치도 0.23 미만으로 제한했다. 다른 0.23 버전은 평가하지 않았다.
- 실험용 독해기의 과거 오류도 별도로 확인했다. 이전에 차단됐던 역사 질문 2건과 빈 검색 1건, 보류해야 했던 질문에 답한 1건이 같은 방식으로 실패했다. 운영 정책과 채팅 기본값은 유지했다.

## 표본 재구성

아래 이름으로 공개 원본을 같은 디렉터리에 둔다. [표본 생성기](../scripts/rag_korquad_panel.py)는 원본 파일의 SHA-256을 검사한다. 파일 이름은 아래 표의 순서대로 지정한다.

| 출처 | 파일 |
|---|---|
| [KorQuAD 2 검증](https://huggingface.co/datasets/LGCNS/KorQuAD_2.0/tree/383f6a3d4efd5f238b4df7181d0af182f0ea8ff1/data) 0~4번 | `kor2.parquet`, `kor2part1.parquet` ~ `kor2part4.parquet` |
| [KorQuAD 1](https://huggingface.co/datasets/LGCNS/KorQuAD_1.0/tree/2d3ba36c08285667dc527d8e5d88e3f196e21fa0/data) 학습과 검증 | `kor1train.parquet`, `kor1dev.parquet` |
| [KLUE-MRC](https://huggingface.co/datasets/klue/klue/tree/349481ec73fff722f88e0453ca05c77a447d967c/mrc) 학습과 검증 | `klue.parquet`, `klueval.parquet` |
| [TyDi QA Primary](https://huggingface.co/datasets/google-research-datasets/tydiqa/tree/da78f23f9119363459acbaf46bf89426ff26c259/primary_task) | 검증 파일은 `tydival.parquet`, 학습 파일 2~11은 원래 이름 그대로 |
| [한국어 위키백과](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.ko) 0번 | `wiki.parquet` |

저장소 루트에서 `DATA`와 비공개 저장 경로 `PRIVATE`를 지정한다. 매번 새 출력 경로를 사용한다. 첫 명령으로 고정한 표본 지문은 `a7ec77c9c1ed0e351ff5574e05e50c1c7969b3d4408bcf5252c52dae2d64e14d`다.

```bash
uv run --frozen --with pyarrow==22.0.0 python -m scripts.rag_korquad_panel \
  --sources "$DATA" --private-panel "$PRIVATE/panel.json"
uv run --no-project --python 3.11 --with-requirements scripts/requirements-rag-frameworks.txt \
  python -m scripts.rag_korquad_benchmark --private-panel "$PRIVATE/panel.json" \
  --output "$PRIVATE/rankings.json"
```

[독해기와 검증기](release-readiness/rag-chat-results.md#준비)의 경로를 지정한다. Apple GPU에서 아래 명령으로 재현한다. CPU는 MLX 설치 옵션과 `--mlx-encoder`를 생략하고 `--device cpu`로 실행할 수 있다. 장치나 정밀도가 바뀌면 경계에 있는 판정도 달라질 수 있다.

```bash
uv run --frozen --extra local-embedding --with mlx==0.31.2 python -m scripts.rag_korquad_benchmark \
  --private-panel "$PRIVATE/panel.json" --rankings "$PRIVATE/rankings.json" \
  --reader-dir "$READER" --verifier-dir "$VERIFIER" --device mps --mlx-encoder --document-search \
  --output "$PRIVATE/scores.json"
```

## English

The [2.1 regression](release-readiness/korquad-regression-2.1.json) reuses the original 80 questions. Limiting how question words affect Korean search recovered two grounded answers. The Playground still returned no candidates on 56 questions. All count as failures. With Kiwi 0.23.2, document BM25 gained one grounded answer but lost one correct abstention. The release keeps 0.22.2 in the lockfile. The following paragraphs describe the original evaluation.

We froze 40 pairs of official KorQuAD 2 validation questions from distinct articles and added 40 background paragraphs. For each pair, we indexed the evidence for one question and withheld the other paragraph. The omitted answer does not occur in the normalized index. These are constructed abstention tests. The source dataset has no such labels for these questions.

The experimental chat reader scored 22/40 on exact grounded answers and 38/40 on abstention. Routing blocked two history questions before retrieval. A third question had no matches. All three remain failures.

The separate four-way comparison in the table above uses a shared non-generative reader and up to three candidates per question. OneRAG document BM25 scored 23/40 and 38/40. LangChain Community BM25 scored 24/40 and 34/40. LlamaIndex BM25 scored 23/40 and 34/40. The Playground settings scored 13/40 and 2/40, with 58 empty searches counted as failures. We added native document BM25 as a follow-up after inspecting the first three configurations and confirmed their rankings and totals were unchanged. These results apply to the specified pipelines and sample. See the [aggregate results](release-readiness/korquad-comparison.json) and [experimental chat report](release-readiness/korquad-focused.json).
