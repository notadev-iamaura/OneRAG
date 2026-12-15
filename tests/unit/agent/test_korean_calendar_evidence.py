from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.agent.extractive_reader import _quantity_conflict
from app.modules.core.generation.korean_calendar_evidence import remaining_conditions
from app.modules.core.generation.korean_joint_reader import Reading, read, rerank
from app.modules.core.generation.korean_span_reader import _cited_span


def doc(text, answer, key="A", title="연간 통계", support=5):
    a = text.index(answer)
    span = _cited_span(text, 0, key, a, a + len(answer), 17)
    return Reading({"id": key, "title": title, "content": text}, span, support)


async def answered(question, item, answer):
    model = AsyncMock()
    model.generate_text.return_value = answer
    row = await read(model, question, [item])
    if row:
        text = item.document["content"]
        assert row["quote"] == text[row["quote_start"] : row["quote_end"]]
        assert row["answer"] == text[row["start"] : row["end"]]
        assert row["quote_start"] <= row["start"] < row["end"] <= row["quote_end"]
        if _quantity_conflict(remaining_conditions(question, row), row["quote"]):
            return None
    return row


@pytest.mark.parametrize("adjective,expect", [("낮은", "2017년"), ("높은", "2016년")])
@pytest.mark.asyncio
async def test_duration_is_proven_by_every_year_in_the_cited_series(adjective, expect):
    q = f"2015년부터 3년간 부산의 취업률이 가장 {adjective} 해는?"
    text = "2017년 부산의 취업률은 70.1%였다. 2015년 71.3%, 2016년 74.5% 등 부산의 취업률 수치다."
    row = await answered(q, doc(text, "2015년"), "2015년")
    assert row["answer"] == expect
    assert row["quote"] == text
    assert _quantity_conflict(q, row["quote"])
    assert "3년" in remaining_conditions(q, {**row, "quote": "2015년 71.3%"})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "text",
    [
        "2015년 부산의 취업률은 71%였다. 2017년 부산의 취업률은 72%였다.",
        "2015년 71%, 2016년 71%, 2017년 74% 등 부산의 취업률 수치다.",
        "2015년 71%, 2016년 70%, 2017년 74% 등 부산의 취업률 전망이다.",
        "2015년 부산의 취업률은 71%였다. 2016년 서울의 취업률은 70%였다. 2017년 부산의 취업률은 74%였다.",
        "2015년 71%, 2016년 70%, 2017년 74% 등 부산의 실업률 수치다.",
        "2015년 71%, 2016년 70%, 2016년 75%, 2017년 74% 등 부산의 취업률 수치다.",
    ],
)
async def test_never_impute_missing_tied_or_incomparable_observations(text):
    q = "2015년부터 3년간 부산의 취업률이 가장 낮은 해는?"
    assert await answered(q, doc(text, "2015년"), "2015년") is None


@pytest.mark.asyncio
async def test_relative_year_needs_an_explicit_anchor_and_both_sentences_in_quote():
    text = "투자 현황이다. 연구소는 2015년에 문을 열었다. 그로부터 3년이 지난 시점에 연구원은 57명이 됐다."
    q = "2018년도 연구원은 몇 명인가?"
    item = doc(text, "57명")
    result = await answered(q, item, "57명")
    assert result["answer"] == "57명"
    assert "2015년" in result["quote"]
    assert "3년이 지난" in result["quote"]
    assert await answered(q.replace("2018", "2017"), item, "57명") is None
    assert await answered(q, replace(item, support=0), "57명") is None
    assert await answered(q, doc(text.replace("그로부터 ", ""), "57명"), "57명") is None
    assert await answered("2018년도 연구원 70명 중 몇 명인가?", item, "57명") is None


def test_specific_date_only_disambiguates_the_same_named_event_and_year():
    a = doc("1987년 행사가 개최되었다.", "1987년", title="책 축제")
    b = doc("책 축제는 1987년 8월 12일 개최되었다.", "1987년 8월 12일", "B", "책 축제")
    c = doc("책 축제는 1987년 10월 2일 개최되었다.", "1987년 10월 2일", "C", "책 축제")
    q = "책 축제는 언제 열렸나요?"
    assert rerank(q, [a, b])[0] is b
    assert rerank("책 축제는 몇 년에 열렸나요?", [a, b])[0] is a
    assert rerank(q, [a, b, c])[0] is a
    assert rerank(q, [a, replace(b, support=-1)])[0] is a
    assert rerank(q, [a, replace(b, document={**b.document, "title": "다른 행사"})])[0] is a
