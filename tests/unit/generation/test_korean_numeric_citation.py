from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.agent.extractive_reader import ExtractiveReaderConfig, extract_from_sources
from app.modules.core.generation.korean_numeric_citation import numeric_citation_offset


@pytest.mark.parametrize(("question", "quote", "answer", "use_last"), [
    ("최종 결제액은 얼마인가요?", "할인액은 9만원이고 최종 결제액도 9만원이다.", "9만원", True),
    ("보증금은 얼마인가요?", "보증금은 20만원이며 월세는 20만원입니다.", "20만원", False),
    ("올해 매출은 얼마인가?", "작년 매출은 4억원이고 올해 매출은 4억원이다.", "4억원", True),
])
def test_parallel_values_have_distinct_named_roles(question, quote, answer, use_last):
    first, last = quote.index(answer), quote.rindex(answer)
    assert numeric_citation_offset(question, quote, answer, first if use_last else last) == (last if use_last else first)


@pytest.mark.parametrize(("question", "quote"), [
    ("최종 결제액은 얼마인가요?", "할인액은 9만원이다. 최종 결제액은 9만원이다."),
    ("결제액은 얼마인가요?", "결제액은 9만원이고 결제액도 9만원이다."),
    ("최종 결제액은 얼마인가요?", "할인액은 9만원이고 임시 결제액은 9만원이다."),
    ("결제액은 얼마인가요?", "할인액은 9만원이고 결제액은 9만원이 아니다."),
    ("결제액은 얼마인가요?", "선금 9만원에 결제액은 9만원이다."),
    ("어떤 항목이 승인됐나?", "할인액은 9만원이고 결제액도 9만원이다."),
])
def test_preserves_selected_offset_for_other_questions_or_ambiguous_contexts(question, quote):
    first = quote.index("9만원")
    assert numeric_citation_offset(question, quote, "9만원", first) == first


@pytest.mark.asyncio
async def test_direct_reader_highlights_the_billed_amount_without_an_extra_model_call():
    body = "할인액은 9만원이고 최종 결제액도 9만원이다."
    model = SimpleNamespace(generate_text=AsyncMock(return_value="[1.1] 9만원"))
    result = await extract_from_sources(
        ExtractiveReaderConfig(implementation="generative", top_k=1), model,
        "최종 결제액은 얼마인가요?", {"S1": ({"title": "정산서"}, body)},
    )
    assert result is not None
    answer, source = result
    assert answer == "9만원" and source["answer_start"] == body.rindex(answer)
    assert body[source["answer_start"]:source["answer_end"]] == answer
    model.generate_text.assert_awaited_once()
