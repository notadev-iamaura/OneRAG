# OneRAG에 기여하기

[반례 제보](https://github.com/notadev-iamaura/OneRAG/issues/new?template=playground_case.yml) · [도입 사례 공유](https://github.com/notadev-iamaura/OneRAG/issues/new?template=adoption.yml) · [English](#english)

## 첫 기여와 후속 검증

[제품 사양 예시 열기](https://demo-frontend-production-3c93.up.railway.app/playground?example=specs)에서 **한국어 검색**의 결과를 확인한다. 첫 질문은 `MX-12`의 적재 중량과 `35 kg` 인용이 일치해야 한다. 질문에서 모델 번호만 `MX-123`으로 바꿔서 다시 실행한다. 이번에는 근거가 없으므로 보류해야 한다. 이처럼 조건을 하나만 바꾸면 어떤 변경에서 오류가 생겼는지 확인하기 쉽다.

1. [공개 Playground](https://demo-frontend-production-3c93.up.railway.app/playground?example=specs)에서 모델 번호가 비슷한 제품을 비교한다. 직접 만든 가상 자료로 틀린 답변이나 근거 없는 답변을 재현해도 좋다. 비공개 자료는 개인 환경에서만 사용한다.
2. [기존 이슈](https://github.com/notadev-iamaura/OneRAG/issues)를 확인한다. 같은 문제가 없으면 위 반례 양식에 가상 문서 한 줄, 질문, 예상 인용 또는 보류 이유, 실제 결과와 설정을 적는다. GitHub 이슈는 공개된다. 보고서 링크, 고객 정보, 내부 자료와 키는 넣지 않는다. 보안 문제는 [비공개로 신고한다](../SECURITY.md).
3. 코드를 기여하려면 [품질 테스트](../tests/unit/test_playground_quality.py)에 재현 테스트를 추가한다. 같은 설정에서 맞아야 할 질문과 보류해야 할 질문을 한 쌍으로 검증한다. 제보자는 수정 후 다른 모델명이나 날짜로 다시 확인하고, 결과와 버전을 원래 이슈 또는 연결된 후속 PR에 남길 수 있다.

```bash
ENVIRONMENT=test uv run pytest -q tests/unit/test_playground_quality.py
uv run python -m scripts.playground_eval --dataset frontend/src/playground/specs.json
```

유지관리자는 재현 여부와 범위를 이슈에 남긴다. 변경 전후 결과가 확인되면 수정 PR과 테스트를 연결한다. 후속 PR은 독립된 개선이 있는 경우에만 제안한다. 동일한 변경을 쪼개서 집계를 늘리지 않는다.

## 운영 사례

**프로젝트 자체 운영** · [OneRAG Playground](https://demo-frontend-production-3c93.up.railway.app/playground)는 실제 공개 서비스다. 예시 문서로 검색 결과와 보류 이유를 확인하고 같은 문서에서 조건을 바꿔 비교한다. 공개 서버에서 제공하는 기능과 제약은 [운영 안내](playground.md)에 있다. 예시의 고객센터·제품·사내 규정 문서는 가상 자료다.

**외부 도입** · 2026년 12월 17일 현재 실제 사용과 게재 동의를 함께 확인한 공개 사례는 0건이다. 외부 이용자 수는 알 수 없다. 저장소 소개, 별, 포크, 연동 PR은 도입 사례로 세지 않는다.

실사용자는 [도입 사례 양식](https://github.com/notadev-iamaura/OneRAG/issues/new?template=adoption.yml)에서 시범 운영과 운영 중인 서비스를 구분한다. 이름이나 회사명 없이 업무, 버전, 확인 방법과 한계를 설명해도 된다. 수치를 공개할 때는 측정 기간과 분모를 명시한다.

- 공개 이슈 등록과 이 문서에 싣는 일은 별도다. 유지관리자는 사용자 본인의 공개 설명, 실제 시범 운영 또는 서비스 운영 여부, 게시할 한 문장과 게재 동의를 원문에서 확인한다.
- 사용자가 승인한 문구와 이슈 링크를 한 번만 싣는다. 같은 사례의 업데이트는 기존 항목을 수정한다. 사용 중단과 동의 철회는 원래 이슈에서 확인하고 목록을 갱신한다. 로고 사용이나 추천 문구로 확대하지 않는다.

## 외부 기여 현황

2026년 12월 17일, [#184](https://github.com/notadev-iamaura/OneRAG/pull/184)까지 공개 PR 182건을 확인했다. 저장소 소유자와 봇을 제외한 개인 계정 4개가 5건을 제안했다. 2건 이상을 제출한 계정은 1개다. [#5](https://github.com/notadev-iamaura/OneRAG/pull/5), [#138](https://github.com/notadev-iamaura/OneRAG/pull/138), [#141](https://github.com/notadev-iamaura/OneRAG/pull/141), [#170](https://github.com/notadev-iamaura/OneRAG/pull/170)이 병합됐다. [#171](https://github.com/notadev-iamaura/OneRAG/pull/171)은 제출만 집계했다. 서로 다른 PR이 두 번 이상 병합된 외부 작성자는 0명이다.

아래 명령은 실행 시점의 모든 페이지를 읽는다. 작성자를 확인할 수 없는 PR은 별도로 세고 결과에 계정 이름은 넣지 않는다.

```bash
set -o pipefail
gh api --paginate 'repos/notadev-iamaura/OneRAG/pulls?state=all&per_page=100' \
  --jq '.[] | {number,author:.user.login,type:.user.type,merged:(.merged_at != null)}' \
  | python3 -m scripts.community_report
```

## English

[Open the product specs](https://demo-frontend-production-3c93.up.railway.app/playground?example=specs). With Korean search, check that the MX-12 answer quotes 35 kg. Change only the model to MX-123 and check that the system abstains. If a fix changes either outcome, record the setting and result on the original issue. Use the optional follow-up field to link a distinct new failure to a prior issue or PR.

[Report a counterexample](https://github.com/notadev-iamaura/OneRAG/issues/new?template=playground_case.yml) with fictional inputs, one question, the expected source or abstention, and the observed result. Check existing issues first. Never include a report link, real ticket, log or credential. For a first patch, add a failing case and a nearby positive control to the [quality tests](../tests/unit/test_playground_quality.py). Verify the fix with a different date or product number. Link the test and follow-up evidence to the original issue.

[Share a deployment](https://github.com/notadev-iamaura/OneRAG/issues/new?template=adoption.yml) only when authorized to post publicly. The optional listing needs separate consent and approved wording. Maintainers check the use stage, evidence and limitations before listing a pilot or production workflow once. Request an update or withdraw listing permission on the original issue. Our hosted Playground is first-party. No external deployment has been verified for listing as of December 17, 2026.

The GitHub CLI command above counts submissions and merges separately, excluding the repository owner and bots. Through PR #184, four outside authors submitted five PRs. One submitted twice. Four PRs were merged, one per author.
