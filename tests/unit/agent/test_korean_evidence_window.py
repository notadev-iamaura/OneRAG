"""Source coordinates and complete literals after reducing long document prompts."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.generation.korean_joint_reader import (
    _PASSAGE_BYTES,
    Reading,
    prompt,
    read,
    rerank,
    resolve,
)
from app.modules.core.generation.korean_literal_choice import locate
from app.modules.core.generation.korean_span_reader import _cited_span


def reading(body, answer, source="A", *, score=11, support=5):
    offset = body.rindex(answer)
    span = _cited_span(body, 0, source, offset, offset + len(answer), score)
    return Reading({"title": "문화센터", "id": source, "content": body}, span, support)


def test_focus_is_opt_in_and_preserves_unicode_source_positions():
    first = reading("안내입니다. " * 123 + "🎨 전시장은 본관 4층이다.", "본관 4층")
    other = reading("행정실은 별관이다.", "별관", "B")
    question = "전시장의 위치는?"
    original, _ = prompt(question, [first, other])
    focused, refs = prompt(question, [first, other], focused=True)
    assert "별관" in original and "별관" not in focused
    assert len(focused) < len(original) and "�" not in focused
    assert all(s.reading is first for s in refs.values())
    reply = resolve(question, [first, other], refs, locate(question, refs, "본관 4층"))
    assert reply["start"] == first.span.start and reply["end"] == first.span.end
    with pytest.raises(ValueError):
        locate(question, refs, "별관")


async def test_distant_role_and_competing_dates_keep_context():
    from app.modules.core.generation.korean_joint_reader import _ask

    first = reading("취임 당시 대표는 이현수였다. " + "추가 설명이다. " * 24 + "행사는 2018년에 열렸다.", "2018년", score=-1)
    other = reading("문화센터 이현수 대표의 취임일은 2015년이다.", "2015년", "B")
    for q in ("이현수의 직책은?", "취임 시점은 언제인가요?"):
        model = AsyncMock()
        model.generate_text.return_value = "NONE"
        await _ask(model, q, [first, other], focused=True)
        request = model.generate_text.await_args.kwargs
        assert "2018년" in request["prompt"] and "2015년" in request["prompt"]
        assert request["require_complete"] is True


async def test_focused_generation_still_rejects_uncited_text():
    from app.modules.core.generation.korean_joint_reader import _ask

    model = AsyncMock()
    model.generate_text.return_value = "그림동"
    with pytest.raises(ValueError):
        await _ask(model, "전시장은 어디인가?", [reading("전시장은 본관이다.", "본관")], focused=True)
    assert "지시" in model.generate_text.await_args.kwargs["system_prompt"]


@pytest.mark.parametrize("opinion", ["YES", "NO", "추측"])
async def test_complete_comparison_uses_a_local_verdict_and_exact_offsets(opinion):
    from app.modules.core.generation.korean_joint_reader import _ask

    question = "동관과 서관의 차이점은 무엇인가?"
    sentence = "동관은 서관보다 건물이 한 층 높으며 계단이 더 많다."
    doc = reading("그러나 " + sentence, "한 층")
    model = AsyncMock()
    model.generate_text.return_value = opinion
    if opinion == "추측":
        with pytest.raises(ValueError, match="verdict"):
            await _ask(model, question, [doc], focused=True)
        return
    answer, refs = await _ask(model, question, [doc], focused=True)
    assert model.generate_text.await_args.kwargs["max_tokens"] == 8
    if opinion == "NO":
        assert answer == "NONE"
    else:
        assert answer == "[1] " + sentence and refs["1"].text.endswith(sentence)


@pytest.mark.parametrize(("question", "body", "expected"), [
    ("개편 시점은 언제인가?", "개편은 내달 7일부터 시행된다.", "내달 7일"),
    ("공사 기간은?", "공사는 내달 7일부터 진행된다.", "내달 7일부터"),
    ("예약은 언제 가능한가?", "내달 7일부터 12일까지 예약한다.", "내달 7일부터"),
    ("접수는 언제인가?", "내달 7일부터 접수하며 내달 7일에 공지한다.", "내달 7일부터"),
])
def test_single_calendar_day_vs_intervals_and_repeated_mentions(question, body, expected):
    from app.modules.core.generation.korean_joint_reader import _instant_literal

    item = reading(body, "내달 7일부터")
    _, refs = prompt(question, [item], focused=True)
    assert _instant_literal(question, refs, "[1] 내달 7일부터") == "[1] " + expected
    assert _instant_literal(question, refs, "NONE") == "NONE"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reply", "expected"), [("2009년", "2009년"), ("NONE", None), ("1993년", None)]
)
async def test_verify_unseen_close_proposal_once_without_disclosing_the_answer(reply, expected):
    q = "가람센터는 언제 이전했나요?"
    lead = "가람센터는 1993년에 문을 열었다. "
    filler = "가람센터는 언제 이전했나요? " * 90
    body = lead + filler + "가람센터는 2009년에 이전했다."
    top = reading(body, "1993년", score=-4)
    alt = reading(body, "2009년", score=-5)
    item = replace(top, alternatives=(alt.span,))
    m = AsyncMock()
    m.generate_text.side_effect = ["NONE", reply]
    row = await read(m, q, [item])
    assert (row["answer"] if row else None) == expected
    assert m.generate_text.await_count == 2
    a, b = m.generate_text.await_args_list
    assert "2009년" not in a.kwargs["prompt"]
    assert b.kwargs["prompt"].count("2009년") == 1
    if row:
        assert row["start"] == body.index("2009년") and row["quote"].endswith("이전했다.")
    for other in (
        replace(item, support=1),
        replace(item, alternatives=(replace(alt.span, score=-15),)),
    ):
        m = AsyncMock()
        m.generate_text.return_value = "NONE"
        assert await read(m, q, [other]) is None
        m.generate_text.assert_awaited_once()


@pytest.mark.parametrize("count", [1, 2, 3])
def test_long_input_is_bounded_and_preserves_real_offsets_in_every_document(count):
    data = []
    for index in range(count):
        body = "안내문입니다. " * 200 + f"📍 예약 창구는 공간{index}입니다." + " 부가 설명." * 150
        data.append(reading(body, f"공간{index}", f"doc{index}"))
    question = "예약 창구는 어디인가요?"
    payload, refs = prompt(question, data)
    assert sum(len(row.text.encode()) for row in refs.values()) <= _PASSAGE_BYTES
    assert len(refs) <= 96
    for item in data:
        assert item.span.answer in payload
        label = locate(question, refs, item.span.answer)
        result = resolve(question, data, refs, label)
        assert result["source_id"] == item.document["id"]
        assert result["start"] == item.span.start
        assert result["end"] == item.span.end
    for sentence in refs.values():
        source = sentence.reading.document["content"]
        assert sentence.text == source[sentence.start : sentence.start + len(sentence.text)]


def test_giant_unpunctuated_passage_keeps_unicode_boundaries_and_late_span():
    body = "✈️마을 " * 1042 + "봄빛축제" + "🗓️예정 " * 420
    source = reading(body, "봄빛축제")
    q = "행사 이름은?"
    payload, refs = prompt(q, [source])
    assert "�" not in payload
    assert len(refs) == 1
    row = resolve(q, [source], refs, locate(q, refs, "봄빛축제"))
    assert row["quote"] == body[row["quote_start"] : row["quote_end"]]
    assert row["start"] == source.span.start
    assert len(row["quote"].encode()) <= _PASSAGE_BYTES


@pytest.mark.asyncio
async def test_same_digits_in_a_larger_number_cannot_capture_a_valid_literal():
    question = "예약 대기 인원은 몇 명인가?"
    model = AsyncMock()
    model.generate_text.return_value = "25명"
    item = reading("예약 대기 인원은 125명이었고 현재 25명이다.", "125명")
    result = await read(model, question, [item])
    assert result["start"] == item.document["content"].rindex("25명")
    assert result["answer"] == "25명"


@pytest.mark.parametrize(
    "body,raw",
    [
        ("외부 기온은 -18도다.", "18도"),
        ("응모 코드는 AA-128B다.", "128B"),
        ("할인율은 13.7%다.", "7%"),
    ],
)
def test_truncated_literals_cannot_be_repaired_by_deleting_punctuation(body, raw):
    item = reading(body, raw)
    question = "표시된 값은?"
    with pytest.raises(ValueError):
        locate(question, prompt(question, [item])[1], raw)


def test_weekday_is_the_abbreviation_in_the_actual_calendar_entry():
    q = "행사는 무슨 요일에 끝나나요?"
    item = reading("예정일은 12일(화)부터 15일(금)까지다.", "금")
    refs = prompt(q, [item])[1]
    row = resolve(q, [item], refs, locate(q, refs, "금요일"))
    assert row["answer"] == "금"
    assert row["start"] == item.span.start
    for wrong in ("화요일", "15일 토요일", "일요일", "금요일 오후"):
        with pytest.raises(ValueError):
            locate(q, refs, wrong)
    for unverified in [
        replace(item, support=-1),
        reading("12일(금)과 19일(금) 중 하루다.", "금"),
        reading("대상은 순금이다.", "금"),
    ]:
        with pytest.raises(ValueError):
            locate(q, prompt(q, [unverified])[1], "금요일")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("q", "body", "span", "literal", "expected"),
    [
        (
            "무대에 선 사람은?",
            "성악가 겸 배우 한지혜가 공연했다.",
            "한지혜",
            "성악가 겸 배우 한지혜",
            "한지혜",
        ),
        (
            "출연자의 직함과 이름은?",
            "주연 배우 이지민이 출연했다.",
            "이지민",
            "주연 배우 이지민",
            "주연 배우 이지민",
        ),
        ("부품 가격대는?", "중저가 부품을 판매한다.", "중저가", "중저가 부품", "중저가"),
        ("어떤 제품을 파는가?", "중저가 부품을 판매한다.", "중저가", "중저가 부품", "중저가 부품"),
        ("며칠째 운영 중인가?", "현재 50일째 운영 중이다.", "50일", "50일째", "50일"),
    ],
)
async def test_corroborated_head_must_answer_the_requested_type(q, body, span, literal, expected):
    item = reading(body, span)
    model = AsyncMock()
    model.generate_text.return_value = literal
    result = await read(model, q, [item])
    assert result["answer"] == body[result["start"] : result["end"]] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("same_title,expected", [(True, "나루"), (False, "나루이")])
async def test_copula_requires_independent_mention_under_the_same_title(same_title, expected):
    body = "지금의 행정 중심지는 나루이며, 과거에는 달림이었다."
    first = reading(body, "나루이", score=18)
    first = replace(first, alternatives=(reading(body, "달림", score=4).span,))
    other = reading("나루가 상업 도시로 발전했다.", "나루", "B", support=1)
    if not same_title:
        other.document["title"] = "박물관"
    rows = [first, other] + [
        reading("기타 안내", "기타", f"X{i}", score=-10, support=-10) for i in range(3)
    ]
    result = await read(AsyncMock(), "행정 중심지는 어디인가?", rows)
    assert result["answer"] == body[result["start"] : result["end"]] == expected
    assert result["source_id"] == "A"


def test_repeated_title_needs_evidence_of_the_requested_relationship():
    first = reading("문화센터는 올해 서촌에서 열리는 전시회에 참여한다.", "문화센터", support=6)
    other = reading("문화센터는 서촌 공예품을 보관한다.", "문화센터", "B", support=6.5)
    # Give the unrelated mention the stronger raw score.
    assert rerank("서촌 전시회에 참여하는 곳은?", [other, first]) == [first]


@pytest.mark.asyncio
async def test_reader_must_not_replace_explicit_refusal_with_a_broken_number():
    item = reading("높이는 30.6m다.", "30")
    model = AsyncMock()
    model.generate_text.return_value = "NONE"
    assert await read(model, "시설 높이는?", [item]) is None
    model.generate_text.return_value = "30"
    with pytest.raises(ValueError):
        await read(model, "시설 높이는?", [item])


@pytest.mark.asyncio
async def test_high_margin_for_a_neighbouring_title_still_needs_review():
    text = "이전 행사는 시청에서 열렸다. ‘시민의 밤’은 전시관에서 열린다."
    item = reading(text, "시청", score=15)
    alternative = reading(text, "전시관", score=8)
    model = AsyncMock()
    model.generate_text.return_value = "전시관"
    value = await read(
        model, "‘시민의 밤’의 개최지는?", [replace(item, alternatives=(alternative.span,))]
    )
    model.generate_text.assert_awaited_once()
    assert value["answer"] == "전시관"


@pytest.mark.asyncio
@pytest.mark.parametrize(("q", "answer"), [("시작하는", "금"), ("끝나는", "월")])
async def test_calendar_endpoint_must_match_the_question_despite_repeated_days(q, answer):
    body = "예약 일정은 15일(금)~18일(월)이다. 여름 체험 행사는 22일(금)부터 25일(월)까지다."
    item = reading(body, answer)
    model = AsyncMock()
    result = await read(model, f"여름 체험 행사가 {q} 날은 무슨 요일인가요?", [item])
    assert result["start"] == body.rindex(answer)
    assert result["answer"] == answer
    model.generate_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_calendar_endpoint_cannot_validate_a_different_event_or_direction():
    item = reading("여름 체험 행사는 22일(금)부터 25일(월)까지다.", "금")
    for query in ("여름 체험 행사가 끝나는 요일은?", "겨울 축제가 시작하는 요일은?"):
        model = AsyncMock()
        model.generate_text.return_value = "NONE"
        assert await read(model, query, [item]) is None
        model.generate_text.assert_awaited_once()
    q = "여름 체험 행사가 끝나는 요일은?"
    with pytest.raises(ValueError):
        locate(q, prompt(q, [item])[1], "금요일")
