"""Regression checks for evidence provenance, conflicting keys and explicit question context."""

import json
from typing import Any

import pytest

from app.modules.core.evaluation.playground import Experiment, compare
from scripts.playground_eval import SAMPLE, bundled_corpus


def make_case(question: str, *texts: str, **settings: Any) -> Experiment:
    return Experiment.model_validate(
        {
            "documents": [{"name": f"{i}.txt", "text": s} for i, s in enumerate(texts)],
            "cases": [{"question": question}],
            "pipelines": [{"search": "korean", "rerank": True, **settings}],
        }
    )


def check_spans(run: Experiment, row: dict[str, Any]) -> None:
    files = {d.name: d.text for d in run.documents}
    spans = row.get("citations") or [row["evidence"]]
    values = []
    for evidence in spans:
        original = files[evidence["source"]]
        assert original[evidence["quote_start"] : evidence["quote_end"]] == evidence["quote"]
        values.append(original[evidence["answer_start"] : evidence["answer_end"]])
    assert row["answer"] == ", ".join(values)


@pytest.mark.parametrize("ending", ["누구야", "누구일까요", "뭐야", "무엇일까"])
@pytest.mark.asyncio
async def test_korean_question_endings_are_not_field_constraints(ending: str) -> None:
    run = make_case(f"해설 담당자는 {ending}?", "해설 담당자: 박지민", min_coverage=1)
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["answer"] == "박지민"
    check_spans(run, row)


@pytest.mark.parametrize("question", [
    "누구야?", "해설 야간 담당자는 누구야?", "2028년 해설 담당자는 누구야?",
    "해설 담당자는 누구든지?", "AR-12 해설 담당자는 누구야?",
])
@pytest.mark.asyncio
async def test_korean_questions_still_need_a_matching_subject_and_constraints(question: str) -> None:
    row = (await compare(make_case(question, "해설 담당자: 박지민")))["results"][0]["rows"][0]
    assert row["status"] == "insufficient" and not row["evidence"]


@pytest.mark.asyncio
async def test_korean_question_word_has_no_bonus_and_keeps_keyword_comparison() -> None:
    text = "해설 담당자: 박지민"
    natural = make_case("해설 담당자는 누구야?", text)
    direct = make_case("해설 담당자는?", text)
    keyword = make_case("해설 담당자는 누구야?", text, search="keyword")
    row = (await compare(natural))["results"][0]["rows"][0]
    ref = (await compare(direct))["results"][0]["rows"][0]
    assert row["trace"][0]["score"] == ref["trace"][0]["score"]
    assert (await compare(keyword))["results"][0]["rows"][0]["status"] == "insufficient"


@pytest.mark.asyncio
async def test_question_words_cannot_promote_an_unscoped_partial_match() -> None:
    run = make_case("야간 해설은 누구야?", "해설은 박지민이 맡는다.")
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["status"] == "insufficient" and row["reason"] == "low_coverage"


@pytest.mark.asyncio
async def test_document_heading_can_anchor_a_korean_question() -> None:
    run = make_case(
        "박물관 행사에서 해설을 맡은 담당자는 누구야?",
        "박물관 행사\n해설은 박지민이 맡는다.",
        min_coverage=0.6,
    )
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["status"] == "matched"
    check_spans(run, row)


@pytest.mark.asyncio
async def test_bundled_documents_require_independent_citations_and_explicit_context() -> None:
    payload = bundled_corpus()
    last_context = payload["cases"][-1].pop("previous_question")
    independent = await compare(Experiment.model_validate(payload))
    last = independent["results"][0]["rows"][-1]
    assert last["reason"] == "needs_context" and not last["passed"] and not last["trace"]
    payload["cases"][-1]["previous_question"] = last_context
    run = Experiment.model_validate(payload)
    report = await compare(run)
    assert report["dataset"] != independent["dataset"]
    rows = report["results"][0]["rows"]
    assert [r["answer"] for r in rows] == ["50 kg", "18%", "50 kg, 980 USD", "3200"]
    for row in rows:
        assert row["passed"]
        check_spans(run, row)
    assert rows[2]["evidence"] is None
    assert [e["source"] for e in rows[2]["citations"]] == [
        "product_spec.md",
        "quarterly_report.txt",
    ]
    assert "ar-200" in rows[3]["resolved_question"].lower()


@pytest.mark.asyncio
async def test_counterexamples_require_matching_conditions_and_absence() -> None:
    dataset = json.loads(SAMPLE.with_name("counterexamples.json").read_text())
    dataset.update(pipelines=[{}, {"search": "korean", "rerank": True}], fixed_context=False)
    run = Experiment.model_validate(dataset)
    for i, group in enumerate((await compare(run))["results"]):
        summary = group["summary"]
        assert summary["abstained"] == summary["unanswerable"] == 13
        assert summary["correct"] >= (12, 17)[i]
        assert summary["errors"] == 0
        for row in group["rows"]:
            if row["status"] == "matched":
                check_spans(run, row)


@pytest.mark.asyncio
@pytest.mark.parametrize("order", [False, True])
async def test_disagreement_is_detected_before_top_k_and_before_model_call(order: bool) -> None:
    docs = ["지원 상한: 100원", "지원 상한: 200원"]
    calls = []

    async def reader(*args: str) -> str:
        calls.append(args)
        return '{"abstain":true}'

    run = make_case("지원 상한은?", *(docs[::-1] if order else docs), top_k=1, model="openai/test")
    row = (await compare(run, reader))["results"][0]["rows"][0]
    assert row["reason"] == "conflicting_evidence" and not calls
    assert len(row["trace"]) == 1 and len(row["trace"][0]["conflict_sources"]) == 2
    assert row["tokens"] == 0 and row["evidence"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("text", "question", "wanted"),
    [
        ("🤖 가격: 35 USD | 속도: 16 m/s", "속도는?", "16 m/s"),
        ("첫 줄\r\n  💡 수량: 12개； 보증기간：2년", "보증 기간은?", "2년"),
        ("웹 주소: https://example.org:4567/a", "웹 주소는?", "https://example.org:4567/a"),
        ("The office closes at 14:30 UTC.", "office closes?", "The office closes at 14:30 UTC."),
        ("운영 시간: 09:00~15:00", "운영시간은?", "09:00~15:00"),
        ("가이드 요금: 50원\n가이드 요금: 50원", "가이드 요금은?", "50원"),
        ("# PW-7 manual\nPayload capacity: 45 kg", "PW-7 탑재 무게는?", "45 kg"),
        ("2024년 가입 인원: 10명\n2023년 가입 인원: 8명", "2023년 가입 인원은?", "8명"),
    ],
)
async def test_exact_quotes_preserve_unicode_and_field_boundaries(
    text: str, question: str, wanted: str
) -> None:
    run = make_case(question, text)
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["answer"] == wanted
    check_spans(run, row)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("text", "question"),
    [
        ("# PW-7 manual\nPW-8 battery life: 30 h", "PW-7 battery life?"),
        ("# PW-7 manual\nPW-8 specs\nPayload capacity: 45 kg", "PW-7 탑재 무게는?"),
        ("상품 설명: 보증 기간은 별도 공지", "보증 기간은?"),
        ("2022년 기본 수당: 3만원", "2023년 기본 수당은?"),
        ("2026년 3분기 매출: 8억원", "2026년 1분기 매출은?"),
        ("주소: " + "가" * 120, "주소는?"),
        ("최대 전압: 50V", "최저 전압은?"),
        ("동작 속도: 20 km/h", "동작 속도와 전압을 각각 알려 주세요."),
    ],
)
async def test_irrelevant_values_never_become_evidence(text: str, question: str) -> None:
    row = (await compare(make_case(question, text, chunk_size=80)))["results"][0]["rows"][0]
    assert row["status"] == "insufficient" and row["answer"] == "" and row["evidence"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("search", ["keyword", "korean"])
async def test_duration_question_keeps_the_plan_constraint(search: str) -> None:
    text = "Basic plan retention period: 7 days\nGold plan retention period: 365 days"
    run = make_case("How long is the basic plan retention period?", text, search=search)
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["answer"] == "7 days"
    check_spans(run, row)
    missing = make_case("How long is the enterprise plan retention period?", text, search=search)
    row = (await compare(missing))["results"][0]["rows"][0]
    assert row["status"] == "insufficient" and row["answer"] == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("search", ["keyword", "korean"])
@pytest.mark.parametrize(
    ("period", "expected"),
    [
        ("", "512원, 47%"),
        ("2분기 ", "512원, 50%"),
        ("2024년 2분기 ", "512원, 15%"),
        ("2024년 1분기 ", ""),
    ],
)
async def test_paired_fields_share_only_omitted_reporting_periods(
    search: str, period: str, expected: str
) -> None:
    question = f"2025년 1분기 매출과 {period}순이익률을 각각 알려 주세요."
    run = make_case(
        question,
        "2025년 1분기 매출: 512원",
        "2024년 2분기 순이익률: 15%\n2025년 2분기 순이익률: 50%\n2025년 1분기 순이익률: 47%",
        search=search,
        top_k=1,
    )
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["answer"] == expected
    if expected:
        check_spans(run, row)
    else:
        assert row["status"] == "insufficient" and row["failed_part"] == 2


@pytest.mark.asyncio
async def test_paired_fields_never_mix_periods_when_one_value_is_missing() -> None:
    run = make_case(
        "2025년 1분기 매출과 순이익률을 각각 알려 주세요.",
        "2025년 1분기 매출: 512원",
        "2024년 1분기 순이익률: 15%",
    )
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["status"] == "insufficient" and row["failed_part"] == 2
    assert not row["answer"] and not row.get("citations")


@pytest.mark.asyncio
async def test_pair_separator_is_not_a_syllable_in_a_noun() -> None:
    run = make_case(
        "사과 단가와 배 단가를 각각 알려 주세요.", "사과 단가: 1,000원 | 배 단가: 2,000원"
    )
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["answer"] == "1,000원, 2,000원"
    check_spans(run, row)


@pytest.mark.asyncio
async def test_paired_reader_is_all_or_nothing_and_stays_within_one_call() -> None:
    run = make_case(
        "중량과 가격을 각각 알려 주세요.", "중량: 2 kg", "가격: 15 USD", model="ollama/test"
    )
    calls = []
    answers = [
        {"passage": 0, "answer": "2 kg", "start": 4},
        {"passage": 0, "answer": "15 USD", "start": 4},
    ]

    async def reader(model: str, prompt: str) -> str:
        calls.append(prompt)
        return json.dumps({"parts": answers})

    row = (await compare(run, reader))["results"][0]["rows"][0]
    assert len(calls) == 1 and row["answer"] == "2 kg, 15 USD"
    check_spans(run, row)
    answers[1]["start"] = 2
    row = (await compare(run, reader))["results"][0]["rows"][0]
    assert row["status"] == "error" and row["answer"] == "" and not row.get("citations")


@pytest.mark.asyncio
async def test_ambiguous_prior_does_not_leak_into_prompt_or_other_cases() -> None:
    calls = []

    async def model(name: str, prompt: str) -> str:
        calls.append(prompt)
        return '{"abstain":true}'

    payload = make_case("그 모델의 색상은?", "PW-7 색상: 흰색", model="openai/test").model_dump()
    payload["cases"][0]["previous_question"] = "PW-7과 PW-9 비교"
    result = await compare(Experiment.model_validate(payload), model)
    assert result["results"][0]["rows"][0]["reason"] == "needs_context" and not calls
    payload["cases"][0]["previous_question"] = "PW-7 기타 개인용 메모"
    await compare(Experiment.model_validate(payload), model)
    assert len(calls) == 1 and "pw-7" in calls[0] and "개인용" not in calls[0]


@pytest.mark.asyncio
async def test_second_source_is_graded_separately_without_affecting_search() -> None:
    payload = bundled_corpus()
    payload["cases"][2]["second_source"] = "product_spec.md"
    report = await compare(Experiment.model_validate(payload))
    row = report["results"][0]["rows"][2]
    assert row["answer"] == "50 kg, 980 USD"
    assert not row["passed"] and row["reason"] == "wrong_source"
    assert report["results"][0]["summary"]["retrieved"] == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("DG-90 무게는?", "18 kg"),
        ("DG-90 적재 한도는?", "72 kg"),
        ("DG-90의 탑재 무게는?", "72 kg"),
        ("DG-90의 출시 가격은?", ""),
        ("DG-90 launch price?", ""),
        ("DG-90 list price?", ""),
        ("DG-90 unit price in USD?", "329 USD"),
    ],
)
async def test_product_weight_and_price_qualifiers(question: str, expected: str) -> None:
    run = make_case(
        question,
        "# DG-90\nPayload capacity: 72 kg\nWeight: 18 kg",
        "The DG-90 shipped at a unit price of 329 USD.\nDG-90 was unveiled at launch in May.",
    )
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["answer"] == expected
    if expected:
        check_spans(run, row)
    else:
        assert row["status"] == "insufficient"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "text"),
    [
        ("DG-90 무게는?", "# DG-90\nPayload capacity: 72 kg"),
        ("DG-90의 중량은?", "# DG-90\nBattery capacity: 120 Wh"),
        ("순이익률은?", "Gross profit margin was 12%."),
        ("영업비용은?", "Total travel costs were 150 USD."),
    ],
)
async def test_distinct_business_terms_do_not_collapse(question: str, text: str) -> None:
    row = (await compare(make_case(question, text)))["results"][0]["rows"][0]
    assert row["status"] == "insufficient"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "text", "wanted"),
    [
        ("순이익률은?", "Net profit margin was 7.5% and costs were 40 USD.", "7.5%"),
        ("직원수는?", "Headcount rose to 84 employees in 3 offices.", "84"),
        ("펌웨어 버전은?", "Firmware version is 4.1.7, released on 2025-07-07.", "4.1.7"),
        ("보증 기간은?", "The warranty period is 36 months after registration.", "36 months"),
        (
            "순이익률은?",
            "Net profit margin rose from 4% to 6%.",
            "Net profit margin rose from 4% to 6%.",
        ),
        (
            "순이익률은?",
            "Net profit margin was flat and expenses rose by 4%.",
            "Net profit margin was flat and expenses rose by 4%.",
        ),
        (
            "보증 기간은?",
            "The warranty period is up to 36 months.",
            "The warranty period is up to 36 months.",
        ),
        ("충전 시간은?", "Charging time: up to 8 hours", "up to 8 hours"),
    ],
)
async def test_unambiguous_prose_quantities_keep_full_citations(
    question: str, text: str, wanted: str
) -> None:
    run = make_case(question, text)
    row = (await compare(run))["results"][0]["rows"][0]
    assert row["answer"] == wanted
    check_spans(run, row)
    assert row["evidence"]["quote"] == text
