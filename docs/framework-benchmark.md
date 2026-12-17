# 같은 문서와 모델로 검색기 비교하기

[채점 결과](release-readiness/framework-comparison.json) · [실행 코드](../scripts/rag_framework_benchmark.py) · [공개 예시](../frontend/src/playground/) · [English](#english)

[KorQuAD 2 공개 자료 80문항 비교](korquad-transfer.md)에서는 문서 채팅용 BM25와 Playground 검색을 구분한다. 아래 예시와 문서 형식, 독해기, 보류 조건이 다르므로 결과를 합산하지 않는다.

같은 문서에서 검색 방법을 바꾸면 읽을 근거가 어떻게 달라지는지 측정한다. 공개 Playground의 기본 예시, 고객센터, 제품 사양, 사내 규정, 조건과 충돌을 사용한다. 예시 5종은 각각 독립된 색인을 쓴다. 문서 14개에서 나눈 65개 구절과 56개 질문을 고정했다. 정답이 있는 질문은 35개이고 올바른 대응이 보류인 질문은 21개다.

## 2026년 12월 17일 결과

로컬 Gemma 4 12B IT Q4_K_M을 검색기마다 56회씩, 총 168회 호출했다. 형식 오류는 없었다. 각 질문에서 먼저 실행하는 검색기를 순환했다.

| 검색기 | 1위 적중 | 상위 3개 적중 | 근거 정답 | 올바른 보류 | 합계 |
|---|---|---|---|---|---|
| OneRAG 한국어 검색 + 재정렬 | 35/35 | 35/35 | 34/35 | 21/21 | 55/56 |
| LangChain Community BM25 | 32/35 | 35/35 | 34/35 | 20/21 | 54/56 |
| LlamaIndex BM25 | 34/35 | 35/35 | 34/35 | 19/21 | 53/56 |

세 설정 모두 정답 근거를 상위 3개 안에 넣었지만 모델이 근거를 골라 답하는 단계에서 각각 1개씩 놓쳤다. 차이는 보류 문항에서 발생했다. OneRAG는 조건에 맞는 후보가 없는 21건에서 빈 목록을 전달했다. 두 BM25 설정은 56건 모두 후보를 전달했다. 총점 차이는 1~2문항이다.

## 비교 조건

1. 세 방식에 같은 구절 경계와 문서 순서를 적용한다. 한국어 용어 사전과 제목 문맥도 공유한다. 두 BM25 검색기는 문장부호나 한 글자 단어가 토큰화 과정에서 사라지지 않게 같은 용어 집합을 ASCII 문자열로 변환해 받는다. 질문과 정답표는 분리한다.
2. OneRAG는 Playground의 한국어 검색, 재정렬, 조건·충돌 검사를 사용한다. [LangChain Community BM25](https://reference.langchain.com/python/langchain-community/retrievers/bm25/BM25Retriever/from_texts)는 rank-bm25를, [LlamaIndex BM25](https://developers.llamaindex.ai/python/framework-api-reference/retrievers/bm25/)는 bm25s를 사용한다. 공통 용어가 하나도 없으면 빈 목록을 반환한다. 각 검색기의 후보는 최대 3개다.
3. 모델은 모든 요청에서 질문, 파일명, 후보 원문만 받는다. 모델에는 순번 하나를 고르게 하며, 조건이 맞지 않거나 충돌하는 경우 0을 반환하게 한다. 후보가 없어도 같은 방식으로 요청한다. 순번을 선택하면 세 방식 모두 같은 원문 추출 함수로 값을 읽는다.
4. 정답은 값과 지정 출처가 둘 다 맞아야 인정한다. 보류는 0을 명시했을 때만 인정한다. 범위 밖의 선택, 잘린 응답, 잘못된 형식은 오류다. 모델 서버가 바뀌거나 통신이 끊기면 실행을 중단한다.
5. 첫 순위와 상위 3개 적중은 정답 근거가 해당 순위 안에 있는 질문 수다. 최종 근거 정답은 모델이 올바른 근거를 고른 질문 수다. '빈 목록'은 검색기의 판단이고 '올바른 보류'는 모델의 최종 판단이다.

이 문항은 OneRAG를 개발하면서 이미 확인한 예시다. 조건 필터를 포함한 OneRAG 설정과 두 라이브러리의 BM25 설정 차이를 보여 준다. 필터를 두 BM25 구성에 따로 추가하지 않았다. 프레임워크 전체, 일반적인 한국어 성능, 실서비스 처리량에 대한 순위로 해석할 수 없다.

## 재현

저장소 루트에서 별도 환경으로 실행한다. 앱의 의존성과 잠금 파일은 유지한다. 아래 두 실행은 새 출력 경로가 필요하다.

```bash
uv run --no-project --python 3.11 --with-requirements scripts/requirements-rag-frameworks.txt \
  python -m scripts.rag_framework_benchmark --retrieval-only --output output/retrieval.json
```

모델까지 비교하려면 같은 로컬 GGUF 파일을 지정한다. 실행 전후에 서버가 보고하는 모델, 파일 경로, SHA-256을 확인한다. 아래 서버는 첫 번째 터미널에서 실행하고, 같은 환경 변수를 지정한 두 번째 터미널에서 벤치마크를 실행한다.

```bash
llama-server -m "$GGUF" --alias onerag-gem --host 127.0.0.1 --port 18778 \
  -c 4096 -np 1 --cache-ram 0 -fa on --reasoning off --no-ui --no-warmup --no-cache-prompt
```

```bash
uv run --no-project --python 3.11 --with-requirements scripts/requirements-rag-frameworks.txt \
  python -m scripts.rag_framework_benchmark --model-file "$GGUF" \
  --gguf-sha256 "$SHA256" --output output/model-comparison.json
```

[비교 전용 설치 목록](../scripts/requirements-rag-frameworks.txt)의 LangChain Community 어댑터는 설치 버전에서 지원 종료 안내를 출력한다. 이 어댑터는 실험 환경에서만 사용한다. 서버 빌드나 하드웨어에 따라 생성 결과는 달라질 수 있다.

## English

The [80-question external comparison](korquad-transfer.md#english) includes both the native document index and the Playground retrieval settings. It uses a different reader and held-out paragraphs, so interpret it separately from the bundled examples.

Compare the same 56 bundled Playground questions, 14 documents and 65 passages. All three retrievers share Korean term normalization, headings and the same local GGUF reader. OneRAG adds constraint and conflict checks. The two BM25 integrations use their own ranking without these checks. Each reader call sees up to three passages. Zero means abstain. An invalid selection is an error. A grounded answer must match the exact value and the required source.

Gemma 4 12B IT Q4_K_M made 168 selections with no format errors. All configurations reached 34/35 grounded answers. OneRAG, LangChain Community BM25 and LlamaIndex BM25 correctly abstained on 21, 20 and 19 of 21 questions respectively. OneRAG's filters left no candidates in 21 cases. The BM25 configurations always supplied candidates. The one- to two-question gap is specific to these examples.

The JSON report records first and top-three retrieval hits, grounded answers out of 35, correct abstentions out of 21, error counts, input hashes and package versions. Run the first command for retrieval only. To include the local reader, set `GGUF` to the model path and `SHA256` to the expected digest, then run the server and comparison commands in separate terminals. Use a fresh output path. These are development fixtures and the results concern only the tested configurations.
