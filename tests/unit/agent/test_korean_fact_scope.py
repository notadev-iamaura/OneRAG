"""Limit Korean evidence to the subject, event and scope of the actual request."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.generation.korean_fact_scope import unsupported_scope
from app.modules.core.generation.korean_joint_reader import (
    Reading,
    _ask,
    _comparison_sentence,
    prompt,
    rerank,
    resolve,
)
from app.modules.core.generation.korean_question_constraints import relation_supported
from app.modules.core.generation.korean_source_focus import named_birth_record
from app.modules.core.generation.korean_span_reader import _cited_span


def sample(text, answer, *others, title="새벽별", key="p", score=16):
    def span(which, margin):
        a = text.index(which)
        return _cited_span(text, 0, key, a, a + len(which), margin)

    return Reading(
        {"id": key, "content": text, "title": title},
        span(answer, score),
        5,
        tuple(span(x, score - 1) for x in others),
    )


def literal(question, item, word):
    return resolve(question, [item], prompt(question, [item])[1], "[1] " + word)


@pytest.mark.parametrize(
    ("q", "body", "word"),
    [
        (
            "한반도 전역에서 가장 흔한 나무는?",
            "한라산 전역에서 가장 흔한 나무는 소나무다.",
            "소나무",
        ),
        (
            "새봄상가에서 한빛상가로 이름을 변경한 단지는?",
            "동산동의 한빛상가가 ‘새봄상가’로 이름을 바꿨다.",
            "동산동",
        ),
        (
            "새봄에서 한빛으로 명칭을 변경한 학교는?",
            "한빛학교가 새봄학교로 명칭을 변경했다.",
            "한빛학교",
        ),
        ("작년 마을에 온 관광객은 몇 명인가?", "작년 8월에는 단체로 340명이 왔다.", "340명"),
        ("나무재단이 설립된 날짜는?", "재단은 지난달 중순 설립됐다.", "지난달 중순"),
        ("이 합금의 밀도는 얼마인가?", "합금은 금속을 3개 포함한다.", "3개"),
        ("어느 나라에서 시작했나요?", "산솔인, 물빛인을 제외한 사람들의 풍습이다.", "산솔"),
        ("물빛고등학교는 어느 지역에 있나?", "별빛상업학교에 입학했다.", "별빛"),
        ("부담을 키울 위험이 있는 과목은?", "필수 과목은 과학이다.", "과학"),
    ],
)
def test_unsupported_constraints_block_a_literal_even_if_both_readers_choose_it(q, body, word):
    assert unsupported_scope(q, word, body, body.index(word), "새벽별")
    assert literal(q, sample(body, word), word) is None


@pytest.mark.parametrize(
    ("q", "body", "word"),
    [
        (
            "한반도 전역에서 가장 흔한 나무는?",
            "한반도 전역에서 가장 흔한 나무는 소나무다.",
            "소나무",
        ),
        (
            "한빛상가에서 새봄상가로 이름을 변경한 단지는?",
            "동산동의 한빛상가가 새봄상가로 이름을 바꿨다.",
            "동산동",
        ),
        (
            "한빛에서 새봄으로 이름을 변경한 카페는?",
            "다른 한빛학교가 새봄고교로 이름을 바꿨다.",
            "한빛학교",
        ),
        ("작년 8월에 온 사람은 몇 명인가?", "작년 8월에는 성인 340명이 방문했다.", "340명"),
        ("작년의 방문자는 몇 명인가?", "작년 8월부터 12월까지 연간 340명이 방문했다.", "340명"),
        ("작년 방문자는 몇 명인가?", "작년 8월에는 문을 닫았다. 방문객은 340명이다.", "340명"),
        ("완공 날짜는?", "완공 날짜는 4월 10일이다.", "4월 10일"),
        ("준공 시기는?", "지난달 말 완공됐다.", "지난달 말"),
        ("그 재료의 밀도는 얼마인가?", "재료의 밀도는 2.6 g/cm³이다.", "2.6 g/cm³"),
        ("어느 나라를 제외했나?", "가온을 제외한 나라가 참여했다.", "가온"),
        ("피해가 커질 우려가 있는 지역은?", "산솔에서는 피해가 발생할 수 있다.", "산솔"),
        ("샛별초등학교는 어디에 있나요?", "샛별초등학교는 서울에 있다.", "서울"),
    ],
)
def test_scope_checks_leave_matching_or_ambiguous_conditions_to_the_reader(q, body, word):
    assert not unsupported_scope(q, word, body, body.index(word), "새벽별")


@pytest.mark.parametrize(
    ("question", "suffix"),
    [
        ("예약은 며칠까지 가능한가?", "까지"),
        ("발권은 언제부터 가능한가요?", "부터"),
    ],
)
def test_day_endpoint_must_retain_its_unit_and_an_independent_boundary(question, suffix):
    day = "18일"
    long = day + suffix
    item = sample("예약은 " + long + " 가능하다.", day, long)
    row = literal(question, item, long)
    assert row["answer"] == item.document["content"][row["start"] : row["end"]] == day
    assert row["quote"] == item.document["content"]
    assert literal("예약은 언제부터 언제까지인가?", item, long)["answer"] == long
    assert literal(question, replace(item, alternatives=()), long)["answer"] == long


def test_adjacent_repeat_requires_a_named_owner_and_retains_the_original_claim():
    q = "고객 참여를 강조하는 푸른상사의 경영 원칙은?"
    text = "임직원은 상생경영을 실천하겠다고 밝혔다.푸른상사의 상생경영은 위원회로 이어졌다."
    item = sample(text, "상생경영")
    row = literal(q, item, "상생경영")
    assert row["start"] == text.rindex("상생경영")
    assert row["quote"] == text and text[row["start"] : row["end"]] == "상생경영"
    for modified in (text.replace("푸른상사", "푸른연구소"), text.replace("위원회", "다른 위원회")):
        result = literal(q, sample(modified, "상생경영"), "상생경영")
        assert result["start"] == modified.index("상생경영")


def test_academic_definition_keeps_the_attached_explanation_but_not_another_claim():
    q = "별빛학이란 무엇인가?"
    short = "광학의 한 분야"
    full = short + "로서, 특히 별의 빛을 관측하는 학문"
    item = sample("별빛학은 " + full + "이다.", full, short, title="별빛학")
    row = literal(q, item, short)
    assert row["answer"] == full and row["quote"] == item.document["content"]
    assert literal("별빛학은 어느 분야인가?", item, short)["answer"] == short
    assert literal(q, replace(item, support=0, span=replace(item.span, score=2)), short) is None


def test_corroborated_birthday_needs_the_exact_person_date_and_source():
    q = "다니엘 레이의 생일은 언제인가요?"
    date = "1923년 5월 12일"
    born = sample("레이는 " + date + "에 태어났다.", date, key="a")
    record = sample(
        "다니엘 레이(Daniel Ray, " + date + " ~ 2003년 8월 22일)는 작가다.",
        "5월 12일",
        date,
        key="b",
    )
    selected = vars(born.span)
    source, row = named_birth_record(q, selected, [born, record])
    assert source is record and row["answer"] == date and row["source_id"] == "b"
    assert source.document["content"][row["start"] : row["end"]] == date
    assert not named_birth_record(q, selected, [born, replace(record, alternatives=())])
    assert not named_birth_record(q, selected, [born, replace(record, support=0)])
    assert not named_birth_record(q.replace("다니엘", "에린"), selected, [born, record])
    assert not named_birth_record("다니엘 레이의 사망일은?", selected, [born, record])


def test_explicit_landmark_relationship_outweighs_a_generic_station_entry():
    q = "한빛 공장과 가까운 역은?"
    weak = sample("산들 역은 지역 철도의 역이다.", "산들 역")
    direct = sample("한빛 공장 (푸른 역 인접) 방향으로 이어진다.", "푸른 역", key="b")
    assert rerank(q, [weak, direct]) == [direct]
    assert literal(q, direct, "푸른 역")["answer"] == "푸른 역"
    confirmed = sample(direct.document["content"], "푸른 역", "푸른")
    assert literal(q, confirmed, "푸른 역")["answer"] == "푸른"
    assert literal("기록된 장소 이름은?", confirmed, "푸른 역")["answer"] == "푸른 역"
    assert not relation_supported(q.replace("한빛", "한강"), direct.span.quote, "푸른 역")
    assert not relation_supported(q.replace("가까운", "가장 가까운"), direct.span.quote, "푸른 역")


def test_place_of_origin_needs_a_locative_statement():
    q = "이 강물이 나오는 곳은?"
    assert relation_supported(q, "샘터에서 나온 물이 강으로 흐른다.", "샘터")
    assert not relation_supported(q, "물의 성분을 무기질이라고 한다.", "무기질")
    assert not relation_supported(q, "샘터에서 나온 물은 아니다.", "샘터")


def test_first_activity_is_distinct_from_formation_and_a_planned_debut():
    q = "별빛의 첫 활동 시기는 언제인가?"
    when = "1988년 6월"
    text = when + " 서울에서 첫 공연을 했다."
    assert relation_supported(q, text, when)
    assert not relation_supported(q, text.replace("했다", "취소했다"), when)
    assert not relation_supported("별빛의 결성일은?", text, when)
    assert not relation_supported(q, "1988년에 결성되었다.", "1988년")


@pytest.mark.asyncio
async def test_direct_contrast_requires_both_subjects_and_a_valid_verdict():
    q = "푸른차와 초록차의 차이는 무엇인가?"
    sentence = "발효하는 푸른차와는 달리 초록차는 볶거나(고온 처리) 찐다."
    item = sample(sentence, "발효하는 푸른차")
    model = AsyncMock()
    model.generate_text.return_value = "YES"
    literal_value, refs = await _ask(model, q, [item])
    row = resolve(q, [item], refs, literal_value)
    assert row["answer"] == row["quote"] == sentence
    assert model.generate_text.call_args.kwargs["require_complete"]
    model.generate_text.return_value = "NO"
    negative, _ = await _ask(model, q, [item])
    assert negative == "NONE" and resolve(q, [item], refs, negative) is None
    model.generate_text.return_value = "아마도"
    with pytest.raises(ValueError, match="verdict"):
        await _ask(model, q, [item])


def test_comparison_cannot_reuse_a_partial_or_ambiguous_statement():
    question = "콩물과 두유의 차이점은?"
    line = "콩물과 달리 두유는 첨가물이 있다."
    item = sample(line, "첨가물")

    def find(q, *items):
        return _comparison_sentence(q, prompt(q, list(items))[1])

    assert find(question, item) == "1"
    assert find("두유와 콩물의 차이는?", item) == "1"
    assert find("콩물과 우유의 차이는?", item) is None
    assert find(question, replace(item, support=0)) is None
    assert (
        find(question, item, replace(item, document={**item.document, "title": "다른 자료"}))
        is None
    )
    for bad in (
        "검은" + line,
        line[:-1],
        "콩물과 달리 두유는 첨가물(고형분이 있다.",
        "콩물과 달리 두유는 첨가물이 있다는 말은 오해다.",
    ):
        assert find(question, sample(bad, "첨가물")) is None
