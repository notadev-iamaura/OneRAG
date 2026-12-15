"""Check the roles, conditions and original character positions of a short answer."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.generation.korean_joint_reader import Reading, prompt, read, rerank, resolve
from app.modules.core.generation.korean_literal_choice import locate
from app.modules.core.generation.korean_span_reader import _cited_span


def document(text, answer, title="안내", key="S1"):
    start = text.index(answer)
    span = _cited_span(text, 0, key, start, start + len(answer), 18)
    return Reading({"id": key, "title": title, "content": text}, span, 5)


def extract(question, item, raw):
    _, refs = prompt(question, [item])
    row = resolve(question, [item], refs, locate(question, refs, raw))
    if row:
        body = item.document["content"]
        assert row["answer"] == body[row["start"] : row["end"]]
        assert row["quote"] == body[row["quote_start"] : row["quote_end"]]
        assert row["quote_start"] <= row["start"] < row["end"] <= row["quote_end"]
    return row


@pytest.mark.parametrize(
    "question, statement, proposal, model, expected",
    [
        (
            "기계는 무엇에 의해 움직이나요?",
            "장치는 수압에 의해 움직인다.",
            "수압",
            "수압에 의해 움직인다",
            "수압",
        ),
        (
            "현행 길이는 몇 cm인가?",
            "표준 길이를 현행 17cm에서 18cm로 조정한다.",
            "17cm",
            "현행 17cm",
            "17cm",
        ),
        (
            "대여는 최대 몇 시간 가능한가?",
            "대여 기간은 6시간 이하로 제한한다.",
            "6시간",
            "6시간 이하",
            "6시간",
        ),
        ("기한은 얼마인가?", "기한은 5개월 이하다.", "5개월", "5개월 이하", "5개월 이하"),
        ("최대 몇 년인가?", "기간은 3년 이상이다.", "3년", "3년 이상", "3년 이상"),
    ],
)
def test_short_answer_with_same_occurrence_and_explicit_question_condition(
    question, statement, proposal, model, expected
):
    assert extract(question, document(statement, proposal), model)["answer"] == expected


@pytest.mark.parametrize("joiner", [" 또는 ", "/", " 혹은 "])
@pytest.mark.asyncio
async def test_uncertain_dates_do_not_become_definite_through_the_fast_path(joiner):
    text = f"기록에는 1450년 5월 14일{joiner}6월 16일로 적혀 있다."
    item = document(text, "6월 16일")
    alternative = replace(document(text, "1450년").span, score=1)
    model = AsyncMock()
    assert (
        await read(model, "기록된 날짜는 언제인가?", [replace(item, alternatives=(alternative,))])
        is None
    )
    model.generate_text.assert_not_awaited()
    assert extract("기록된 날짜는 언제인가?", item, "6월 16일") is None


def test_unrelated_alternatives_and_complete_date_ranges_are_safe():
    item = document("신청은 4월 1일 또는 2일, 최종 발표는 4월 9일이다.", "4월 9일")
    q = "최종 발표는 언제인가?"
    assert extract(q, item, "4월 9일")["answer"] == "4월 9일"
    item = document("최종 발표는 5월 1일 또는 5월 2일이다.", "5월 1일")
    assert extract(q, item, "5월 1일 또는 5월 2일")["answer"] == "5월 1일 또는 5월 2일"
    item = document("접수는 6월 1일부터 6월 5일까지다.", "6월 1일")
    assert extract("접수 시작은 언제인가?", item, "6월 1일")["answer"] == "6월 1일"


def test_parent_field_belongs_to_owner_and_not_the_child_in_the_table():
    item = document("아버지: 한가람\n장녀: 한하늘 (작가)", "한가람", "한여름")
    other = document("한하늘의 아버지는 한여름이다.", "한여름", "한하늘", "S2")
    q = "한하늘 작가의 아버지는 누구인가?"
    assert rerank(q, [item, other]) == [other]
    assert extract(q, item, "한가람") is None
    assert extract("한여름의 아버지는 누구인가?", item, "한가람")["answer"] == "한가람"


@pytest.mark.parametrize(
    "q, mention, first, direct, second",
    [
        (
            "가온의 고향은 어디인가?",
            "가온은 한국의 예술가다.",
            "한국",
            "가온은 남원에서 태어났다.",
            "남원",
        ),
        (
            "가온의 초대 왕은 누구인가?",
            "노을은 가온의 마지막 군주다.",
            "노을",
            "한별이 가온을 건국했다.",
            "한별",
        ),
    ],
)
def test_rank_explicit_relation_above_nearby_facts_only_with_passage_support(
    q, mention, first, direct, second
):
    a = document(mention, first, "가온")
    b = document(direct, second, "가온", "S2")
    assert rerank(q, [a, b]) == [b]
    assert rerank(q, [a, replace(b, support=-1)]) == [a]


def test_numbered_office_requires_the_ordinal_and_full_name_in_same_sentence():
    text = "여왕 은하 2세(영어: Stella MD. II)는 제12대 여왕이다. 그 뒤에 다른 인물이 있다."
    item = document(text, "은하 2세", "여왕 은하 2세")
    row = extract("제12대 여왕은 누구인가?", item, "은하 2세")
    assert row["answer"] == item.document["title"]
    assert row["quote"] == text.split(" 그 뒤")[0]
    assert extract("제2대 여왕은 누구인가?", item, "은하 2세") is None


def test_no_cross_sentence_or_cross_line_extension_for_an_unfinished_parenthesis():
    text = "재단의 이름은 소망(옛 이름: AB.\n별도 항목)이다."
    item = document(text, "소망")
    row = extract("재단의 이름은 무엇인가?", item, "소망")
    assert row["quote"] == text.splitlines()[0]
