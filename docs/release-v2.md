# OneRAG 2.1.0

[Playground 열기](https://demo-frontend-production-3c93.up.railway.app/playground) · [정식 릴리스](https://github.com/notadev-iamaura/OneRAG/releases/tag/v2.1.0) · [변경 기록](../CHANGELOG.md)

## 2.1에서 달라진 점

- [Playground](playground.md)에서 답변이 인용한 PDF 페이지나 표의 같은 행을 확인할 수 있습니다. 원문과 질문을 제외한 비교 요약을 링크로 공유할 수 있습니다.
- 여러 웹 검색 서비스를 설정하면 검색 결과가 비어 있을 때 다음 서비스로 넘어갑니다. 외부 서비스에 질의를 보내기 전에 사용 중인 서비스 목록을 확인하세요.
- 문서에 같은 금액이 반복되는 경우 인용할 위치를 더 엄격하게 확인합니다. 업로드 작업 상태를 JSON 파일에 저장할 때는 쓰기를 마친 뒤 기존 파일을 교체합니다.
- [실험용 독해기의 평가 결과](release-readiness/rag-chat-replay.md)는 공개 서버의 응답 시간이나 정답률을 나타내지 않습니다. 배포 패키지와 공개 Playground에는 해당 독해기를 포함하지 않습니다.

## 사용 목적에 따라 시작하기

- **설치 없이 체험**하려면 공개 Playground를 엽니다. 입력 문서와 질문이 공개 서버로 전송되므로 예시나 공개 자료만 사용하세요. 별도 키나 외부 모델 호출 없이 원문을 검색합니다.
- **내 컴퓨터에서 비교**하려면 릴리스의 `onerag-playground-2.1.0.zip`을 풀고 README가 있는 폴더에서 아래 명령을 실행합니다. Python 3.11 이상과 uv가 필요합니다. 첫 실행에는 의존성을 받기 위한 네트워크가 필요합니다. [로컬 화면](http://127.0.0.1:5017/playground)을 열고 [사용 사례](playground.md#사용-사례)를 선택하세요.
- **전체 서버와 모델 비교**에는 [소스 설치 방법](../README.md#시작하기)을 따릅니다. Python 휠과 소스 배포 패키지는 서버용입니다. 브라우저 화면과 Docker 구성까지 사용하려면 GitHub 소스 코드 또는 저장소를 사용하세요.

```sh
uv run --no-project --with-requirements requirements.txt python -m scripts.playground_server
```

## PDF 처리와 이미지 보안

서버와 경량 데모의 PDF 추출기는 pypdf 7.2.x를 사용합니다. 글꼴에 유니코드 매핑이 없는 한국어 PDF는 이전 버전과 마찬가지로 글자가 깨질 수 있습니다. 색인을 만들기 전에 원문과 추출 결과를 대조하세요.

서버의 `PDFLoader`에는 선택 기능이 있습니다. `extraction-quality` 추가 패키지를 설치하고 `ONERAG_PDF_QUALITY_GATE=true`를 설정하면 품질 검사에 실패한 문서를 PyMuPDF로 다시 읽습니다. 기본값으로는 50자 미만의 문서에 이 검사를 적용하지 않습니다. 짧은 예제의 경우 `ONERAG_PDF_QUALITY_MIN_CHARS=1`에서 복구를 확인했습니다. 경량 데모에는 이 기능이 없습니다.

Pillow 13.0.0의 [한시적 보안 예외](security/dependency-triage.md#temporary-exception-for-pillow-1300)는 CVE-2026-137940 한 건만 대상으로 하며 2027년 1월 23일 00시(UTC)에 만료됩니다.

## 1.x에서 이전하기

1. 기존 설정과 데이터 볼륨을 백업합니다. Weaviate 1.41.3에 기존 볼륨을 연결하기 전에 [이전 절차](weaviate-upgrade.md)를 따르세요.
2. 관리 기능과 업로드, OpenAI 호환 API에 사용할 `FASTAPI_AUTH_KEY`를 안전하게 설정합니다. 개발 환경에서도 보호된 기능에 키가 필요합니다. 업로드 토큰으로 문서를 삭제할 수 없습니다.
3. 기존 판정 기반 재정렬을 사용한다면 [재정렬 설정](RERANK_MODE.md)을 검토하세요. 기본 모드는 `legacy`입니다. Jev를 사용하려면 모드와 키를 명시합니다.
4. 기존 문서와 평가 문항으로 새 실패를 확인한 뒤 트래픽을 전환합니다. [한국어 평가 결과](release-readiness/rag-chat-results.md)와 [평가 재현 방법](release-readiness/rag-chat-replay.md)을 참고하세요. 실험용 독해기는 이번 릴리스에서 제외했습니다.

## English

The server and lightweight demo use pypdf 7.2.x. As before, verify Korean text in PDFs without a Unicode mapping. The server's optional PDF quality check can retry extraction with PyMuPDF. The [temporary Pillow exception](security/dependency-triage.md#temporary-exception-for-pillow-1300) covers only CVE-2026-137940 on 13.0.0 until 2027-01-23 00:00 UTC.

Version 2.1 adds page and row inspection and shareable comparison summaries. When a web search returns no matches, the next configured service can receive the query. The server also checks repeated amounts more carefully and writes complete upload job snapshots before replacing the previous file. Experimental reader measurements do not describe the public demo. The reader stays on a separate branch.

Try the hosted demo with public content only. For local comparisons, extract `onerag-playground-2.1.0.zip`, run the command above in the extracted folder with Python 3.11+ and uv, and open the local URL. The first run downloads dependencies. The Python wheel and source distribution contain the API server. Use the GitHub source for the full development setup.

Before upgrading, back up data and review [Weaviate volume migration](weaviate-upgrade.md), the server key requirement for protected endpoints and [reranking modes](RERANK_MODE.md). Compare known cases before switching traffic. Verify downloads against `SHA256SUMS` in the release.
