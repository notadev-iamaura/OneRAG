"""Evidence must remain a complete, attributed slice of the same passage."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.generation.korean_joint_reader import Reading, prompt, read, rerank, resolve
from app.modules.core.generation.korean_source_focus import (
    agreed_source,
    biographical_date,
    different_designator,
    direct_definition,
    named_heading,
)
from app.modules.core.generation.korean_span_reader import _cited_span


def sample(body, answer, title="봄빛", key="a", *, score=18, support=5):
    a = body.index(answer)
    return Reading(
        {"id": key, "title": title, "content": body},
        _cited_span(body, 0, key, a, a + len(answer), score),
        support,
    )


def append_option(item, answer):
    doc = item.document
    option = sample(doc["content"], answer, doc["title"], doc["id"], score=item.span.score - 0.5)
    return replace(item, alternatives=(option.span,))


def checked(question, item, answer):
    return resolve(question, [item], prompt(question, [item])[1], "[1] " + answer)


def test_named_death_date_cannot_be_inferred_from_a_relatives_lifetime():
    q = "이서현은 몇 년도에 사망했나요?"
    unrelated = sample(
        "이서진(李書珍, 1915년 3월 5일 ~ 1991년 1월 1일)은 화가이다.", "1991년", "이서진"
    )
    linked = sample("1972년 2월 동생 이서현이 사망하였다.", "1972년", "이서진", "b")
    assert biographical_date(q, "이서진", vars(unrelated.span)) < 0
    assert biographical_date(q, "이서진", vars(linked.span)) > 0
    assert checked(q, unrelated, "1991년") is None
    assert rerank(q, [unrelated, linked]) == [linked]
    assert checked(q, linked, "1972년")["answer"] == "1972년"


def test_birth_and_death_dates_are_bound_to_opposite_ends_of_a_range():
    item = sample(
        "가람 이든(, 1941년 2월 3일 ~ 2010년 8월 1일)은 작가이다.", "1941년 2월 3일", "가람 이든"
    )
    for q, correct, wrong in (
        ("가람 이든은 언제 태어났나요?", "1941년 2월 3일", "2010년 8월 1일"),
        ("가람 이든 사망일은 언제인가요?", "2010년 8월 1일", "1941년 2월 3일"),
    ):
        assert checked(q, item, correct)["answer"] == correct
        assert checked(q, item, wrong) is None
    assert (
        biographical_date("가람 이든의 사망 원인은?", item.document["title"], vars(item.span)) == 0
    )


@pytest.mark.parametrize(
    "q,title,long,short,answer",
    [
        (
            "봄빛은 문화재 제 몇 호인가요?",
            "봄빛",
            "문화재 제17호로 지정된 뒤 수리했다.",
            "문화재 제17호로 지정되었다.",
            "제17호",
        ),
        (
            "봄빛은 언제 데뷔했나요?",
            "봄빛",
            "1993년 입학하고 1993년 데뷔했다.",
            "1993년 서울에서 데뷔했다.",
            "1993년",
        ),
        (
            "한빛 아담은 언제 태어났나요?",
            "한빛 아담 주니어",
            "한빛 아담은 1932년 5월 6일에 태어났다.",
            "한빛 아담 주니어(, 1932년 5월 6일 ~ 2002년 3월 17일)는 배우다.",
            "1932년 5월 6일",
        ),
    ],
)
@pytest.mark.asyncio
async def test_same_answer_prefers_one_unambiguous_occurrence(q, title, long, short, answer):
    # The longer number example deliberately has a different prefix so only the
    # short designation is a direct statement of the requested label.
    a = sample("그동안 " + long, answer, title, "a")
    b = sample(short, answer, title, "b")
    assert agreed_source(q, [a, b]) == b
    assert agreed_source(q, [a, a]) is None
    assert agreed_source(q, [a, replace(b, support=-1)]) is None
    assert agreed_source(q, [a, sample(short, answer, "다른 항목", "c")]) is None
    other = [sample("별개의 문서이다.", "문서", "항목", key, support=-7) for key in "cde"]
    model = AsyncMock()
    model.generate_text.return_value = answer
    row = await read(model, q, [a, b, *other])
    assert row["source_id"] == "b" and row["answer"] == answer
    assert row["quote"] == short and short[row["start"] : row["end"]] == answer


def test_a_time_condition_and_a_second_equal_candidate_prevent_reassignment():
    a = sample("다른 날에 제17호를 등록했다.", "제17호")
    b = sample("문화재 제17호로 지정했다.", "제17호", key="b")
    c = sample("문화재 제17호로 지정된 것이다.", "제17호", key="c")
    q = "봄빛은 문화재 제 몇 호인가요?"
    assert agreed_source(q, [a, b]) == b
    assert agreed_source(q, [a, b, c]) is None
    assert agreed_source("2001년 " + q, [a, b]) is None


def test_changed_designator_is_not_silently_matched_by_topic():
    q = "투명 ABS의 월 생산량은?"
    item = sample("지난달 투명 PVC를 150개 생산했다.", "150개")
    assert different_designator(q, item.span.quote)
    assert checked(q, item, "150개") is None
    assert not different_designator("투명 ABS 대신 생산한 소재는?", item.span.quote)
    assert not different_designator(q, "투명 PVC와 ABS를 함께 생산했다.")
    assert not different_designator(q, "PVC 소재와 불투명 ABS를 생산했다.")


@pytest.mark.parametrize(
    "question,raw,answer",
    [
        ("행사 마감 날짜는?", "5월 4일 오후 6시", "5월 4일"),
        ("행사 마감 날짜와 시각은?", "5월 4일 오후 6시", "5월 4일 오후 6시"),
        ("직영점의 수는?", "25개 직영점", "25개"),
        ("계약 조건은?", "25개 직영점", "25개 직영점"),
        ("포스터는 언제를 위한 것인가?", "새해 포스터", "새해"),
    ],
)
def test_question_extent_does_not_change_quote_or_split_a_unit(question, raw, answer):
    first = raw.split(" 오후")[0] if "오후" in raw else raw.split()[0]
    body = "안내에 " + raw + " 내용이 있다."
    item = sample(body, first)
    row = checked(question, item, raw)
    assert row["answer"] == answer == body[row["start"] : row["end"]]
    assert row["quote"] == body


def test_exact_definition_is_kept_with_the_named_subject_in_the_next_sentence():
    text = "가열하지 않고 바로 마시는 음료이다. 냉차 자체는 향이 은은하다."
    item = sample(text, "냉차")
    q = "가열하지 않고 바로 마시는 음료는 무엇인가요?"
    assert direct_definition(q, item)["quote"] == text
    assert direct_definition(q.replace("않고", "않거나"), item) is None
    assert direct_definition(q, replace(item, support=-1)) is None
    assert direct_definition(q, sample(text.replace("자체는", "대신"), "냉차")) is None


@pytest.mark.asyncio
async def test_model_heading_includes_the_brand_only_if_qualifiers_and_both_readings_agree():
    q = "가온의 3세대 GPU 이름은?"
    body = "가온 한빛 A2(Gaon A2)는 3세대 GPU 제품의 브랜드 이름이다."
    item = sample(body, "한빛 A2", "가온 한빛 A2")
    assert named_heading(q, item) is None
    both = append_option(item, "가온 한빛 A2")
    assert named_heading(q.replace("3세대", "4세대"), both) is None
    assert named_heading(q.replace("GPU", "CPU"), both) is None
    assert named_heading(q.replace("GPU", "GPU의 제조사"), both) is None
    assert named_heading(q.replace("이름", "이전 이름"), both) is None
    model = AsyncMock()
    row = await read(model, q, [both])
    model.generate_text.assert_not_awaited()
    assert row["answer"] == "가온 한빛 A2" and row["start"] == 0


def rival_dates():
    first = sample(
        "봄빛 협약은 1983년 3월 1일 체결되었다.", "1983년 3월 1일", "봄빛 협약", support=6
    )
    first = append_option(first, "3월 1일")
    second = sample("1983년에는 양국이 봄빛 협약을 체결했다.", "1983년", "봄빛 협약", "b")
    tail = [sample("주변 지역의 축제다.", "축제", "축전", key, support=-7) for key in "cde"]
    return [first, second, *tail]


@pytest.mark.parametrize(
    "second,expected", [("1983년 3월 1일", "a"), ("NONE", "b"), ("3월 1일", "b")]
)
@pytest.mark.asyncio
async def test_a_second_pass_must_confirm_the_entire_more_precise_candidate(second, expected):
    model = AsyncMock()
    model.generate_text.side_effect = ["1983년", second]
    row = await read(model, "봄빛 협약은 언제 체결됐나요?", rival_dates())
    assert row["source_id"] == expected
    assert model.generate_text.await_count == 2
    verify = model.generate_text.await_args.kwargs
    assert verify["require_complete"]
    assert "양국" not in verify["prompt"]
    assert "1983년 3월 1일" in verify["prompt"]


@pytest.mark.asyncio
async def test_second_pass_keeps_a_missing_literal_as_a_validation_error():
    model = AsyncMock()
    model.generate_text.side_effect = ["1983년", "1984년 6월 1일"]
    with pytest.raises(ValueError, match="absent"):
        await read(model, "봄빛 협약은 언제 체결됐나요?", rival_dates())


@pytest.mark.asyncio
async def test_a_refusal_or_an_already_confirmed_answer_cannot_trigger_a_second_request():
    for raw in ("NONE", "1983년 3월 1일"):
        model = AsyncMock()
        model.generate_text.return_value = raw
        await read(model, "봄빛 협약은 언제 체결됐나요?", rival_dates())
        model.generate_text.assert_awaited_once()


@pytest.mark.asyncio
async def test_a_place_name_does_not_override_a_refusal_to_give_coordinates():
    row = sample("섬은 동쪽 바다에 위치한다.", "동쪽 바다", "섬")
    model = AsyncMock()
    model.generate_text.return_value = "NONE"
    assert await read(model, "섬의 좌표는 무엇인가요?", [row]) is None


@pytest.mark.asyncio
async def test_identifying_the_category_requires_a_separate_literal_confirmation():
    q = "발효하지 않고 바로 마시는 음료는 무엇인가요?"
    text = "발효하지 않고 바로 마시는 음료이다. 냉차 자체에는 당이 없다."
    definition = sample(text, "냉차", score=6)
    model = AsyncMock()
    model.generate_text.side_effect = ["음료", "냉차"]
    result = await read(model, q, [definition])
    assert result["answer"] == "냉차" and result["quote"] == text
    assert model.generate_text.await_count == 2


@pytest.mark.parametrize(
    ("q", "wanted"),
    [
        ("달빛섬의 서식 조사에서 확인한 생물은 무엇인가?", "여우와 토끼"),
        ("바람섬과 달빛섬의 서식 조사에서 확인한 생물은 무엇인가?", "조류"),
    ],
)
@pytest.mark.asyncio
async def test_only_a_location_already_named_in_the_question_can_be_omitted(q, wanted):
    model = AsyncMock()
    model.generate_text.side_effect = ["조류", "달빛섬에 있는 여우와 토끼"]
    a = sample(
        "달빛섬의 서식 조사에서 달빛섬에 있는 여우와 토끼를 확인했다.", "여우와 토끼", "조사 결과"
    )
    b = sample("서식 조사에서 조류를 확인했다.", "조류", "다른 섬", "b", score=5, support=1.5)
    rest = [
        sample("지역 소식이다.", "소식", "주변 지역", key, score=1, support=-7) for key in "cde"
    ]
    row = await read(model, q, [a, b, *rest])
    assert row["answer"] == wanted
