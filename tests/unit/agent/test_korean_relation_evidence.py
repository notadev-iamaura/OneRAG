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


def test_ask_for_the_entity_uses_the_verified_noun_in_the_same_mention():
    group = document("참여자는 저자들이었다.", "저자")
    assert extract("참여한 사람들은 누구인가?", group, "저자들")["answer"] == "저자"
    school = document("설립된 기관은 공립 새빛학교(옛 달빛학교)다.", "새빛학교")
    assert (
        extract("이 공립 기관의 명칭은?", school, "공립 새빛학교(옛 달빛학교)")["answer"]
        == "새빛학교"
    )
    duration = document("저장 기간은 4년 이하의 기간으로 한정한다.", "4년")
    assert extract("최대 몇 년인가?", duration, "4년 이하의 기간")["answer"] == "4년"


def test_explicit_roles_and_qualifiers_must_refer_to_the_subject():
    a = document("해안시 시장 (무소속)", "무소속", "시장")
    b = document("해안시 시장: 김바다.", "김바다", "시장", "S2")
    assert rerank("해안시의 시장은 누구인가?", [a, b]) == [b]
    q = "보람시의 공식 언어는 무엇인가?"
    assert extract(q, document("행사에서 프랑스어를 썼다.", "프랑스어"), "프랑스어") is None
    assert extract(q, document("공용어는 한국어다.", "한국어"), "한국어")["answer"] == "한국어"
    similar = document("바람 동굴은 관광지다.", "바람 동굴", "바람 동굴")
    assert extract("바람이란 무엇인가?", similar, "바람 동굴") is None


@pytest.mark.asyncio
async def test_short_description_only_overrides_refusal_for_the_same_explicit_comparison():
    a = document("새빛관 (개관 1984년) - 해안시에서 가장 오래된 공연장", "새빛관")
    strong = replace(a, span=replace(a.span, score=19))
    m = AsyncMock()
    m.generate_text.return_value = "NONE"
    result = await read(m, "해안시에서 가장 오래된 공연장은 어디인가?", [strong])
    assert result["answer"] == "새빛관"
    assert await read(m, "해안시에서 가장 오래된 도서관은 어디인가?", [strong]) is None
    weak = replace(a, alternatives=(replace(a.span, score=1),))
    await read(m, "해안시에서 제일 큰 공연장은 어디인가?", [weak])
    assert m.generate_text.await_count == 3


def test_adjacent_named_visitor_is_included_in_the_quote_for_a_repeated_day():
    text = "지난 12일 아침 미술관 입구. 새 전시가 시작됐다. 이가람 씨는 오전에 왔다. 미술관 순위는 12일 기준이다."
    q = "이가람씨가 미술관에 간 날짜는?"
    item = document(text, "12일")
    # Initially point the independent reader and the model at the reporting cut-off.
    a = text.rindex("12일")
    item = replace(item, span=_cited_span(text, 0, "S1", a, a + 3, 15))
    result = resolve(q, [item], prompt(q, [item])[1], "[4] 12일")
    assert result["start"] == text.index("12일")
    assert result["quote"] == text[: text.index(" 미술관 순위")]
    assert "이가람 씨" in result["quote"]


@pytest.mark.parametrize(
    "event", ["다음 날 이가람 씨가 왔다.", "13일 이가람 씨가 왔다.", "김여름 씨가 왔다."]
)
def test_repeated_date_cannot_cross_an_event_or_change_the_named_person(event):
    text = f"미술관 앞 12일. {event} 미술관 순위는 12일 기준이다."
    q = "이가람 씨가 미술관에 간 날짜는?"
    item = document(text, "12일")
    a = text.rindex("12일")
    item = replace(item, span=_cited_span(text, 0, "S1", a, a + 3, 15))
    result = resolve(q, [item], prompt(q, [item])[1], "[3] 12일")
    assert result["start"] == a


@pytest.mark.parametrize(
    "role, use_second", [("김 대표", True), ("최 대표", False), ("김 이사", False)]
)
def test_speaker_requires_the_same_name_role_and_specific_statement(role, use_second):
    body = f"김가온 이사가 보도했다. 김가온 대표는 행사를 열었다. {role}는 청년일자리 확대방안을 제안했다."
    q = "청년일자리 확대방안을 제안한 사람은 누구인가?"
    item = document(body, "김가온")
    result = resolve(q, [item], prompt(q, [item])[1], "[1] 김가온")
    assert result["start"] == (body.rindex("김가온") if use_second else 0)
    assert ("청년일자리" in result["quote"]) == use_second


def test_lexical_reranking_cannot_move_a_date_to_someone_elses_event():
    q = "이가람씨가 미술관에 간 날짜는?"
    text = "12일 아침 미술관 앞. 이가람 씨가 새 전시에 왔다. 다른 사람이 미술관에 간 날짜는 12일이었다."
    item = document(text, "12일")
    row = resolve(q, [item], prompt(q, [item])[1], "[1] 12일")
    assert row["start"] == 0
    assert "이가람 씨" in row["quote"]
    assert "다른 사람" not in row["quote"]
