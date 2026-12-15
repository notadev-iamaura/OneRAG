from dataclasses import replace
from unittest.mock import AsyncMock, Mock

import pytest

from app.modules.core.agent import extractive_reader as agent
from app.modules.core.generation.korean_joint_reader import Reading, prompt, read, rerank
from app.modules.core.generation.korean_literal_choice import confident, locate
from app.modules.core.generation.korean_span_reader import _cited_span


def reading(text, answer, *, key="S1", support=5, score=12):
    start = text.index(answer)
    span = _cited_span(text, 0, key, start, start + len(answer), score)
    return Reading({"content": text, "title": "박람회", "id": key}, span, support)


@pytest.mark.asyncio
async def test_distinct_high_confidence_answer_can_skip_generation():
    first = reading("박람회 장소는 제주다. 행사는 인천에서 출발한다.", "제주")
    second = reading(first.document["content"], "인천", score=6)
    q = "박람회는 어디에서 개최되나요?"
    candidate = replace(first, alternatives=(second.span,))
    model = AsyncMock()
    result = await read(model, q, [candidate])
    model.generate_text.assert_not_awaited()
    assert result["answer"] == "제주"
    assert result["quote"] == first.span.quote
    assert not confident("박람회는 언제 열렸는가?", candidate)
    assert not confident("처음 열린 박람회는 어디인가?", candidate)
    assert not confident("제주에서 열린 박람회는?", candidate)
    assert not confident(q, replace(candidate, support=-3))


@pytest.mark.asyncio
async def test_near_tie_consults_model_and_assigns_original_location_on_server():
    first = reading("박람회 설명회는 인천에서 열린다. 실제 개최 장소는 제주다.", "인천")
    second = reading(first.document["content"], "제주", score=11)
    q = "박람회의 개최 장소는?"
    candidate = replace(first, alternatives=(second.span,))
    model = AsyncMock()
    model.generate_text.return_value = "정답: 제주"
    result = await read(model, q, [candidate])
    model.generate_text.assert_awaited_once()
    assert result["answer"] == "제주"
    assert result["start"] == second.span.start
    assert result["quote"] == "실제 개최 장소는 제주다."
    assert "[1]" not in model.generate_text.await_args.kwargs["prompt"]
    assert model.generate_text.await_args.kwargs["require_complete"] is True


@pytest.mark.parametrize(
    "response", ["부산", "[1] 대전", "대전\n서울", "서울 또는 대전", "", "NONE."]
)
@pytest.mark.asyncio
async def test_unverified_text_cannot_fall_back_to_refusal_or_unrelated_prediction(response):
    model = AsyncMock()
    model.generate_text.return_value = response
    item = reading("박람회는 대전에서 열린다.", "대전")
    with pytest.raises(ValueError):
        await read(model, "박람회 장소는?", [item])


def test_bad_alternative_cannot_distort_margin():
    item = reading("도시 세 곳에 분소가 있다.", "세 곳")
    for bad in [
        replace(item.span, score=float("nan")),
        replace(item.span, answer="네 곳"),
        replace(item.span, source_id="other"),
    ]:
        with pytest.raises(ValueError):
            replace(item, alternatives=(bad,))


def test_distinguish_same_literal_across_two_passages():
    question = "결승전 개최지는 어디인가?"
    a = reading("예선 장소는 제주다.", "제주", support=1, score=-1)
    b = reading("결승전 개최지는 제주다.", "제주", key="S2")
    refs = prompt(question, [a, b])[1]
    assert locate(question, refs, "제주") == "[2] 제주"
    assert locate(question, refs, "“제주”") == "[2] 제주"
    assert locate(question, refs, "NONE") == "NONE"


def test_fourth_article_can_displace_lexical_noise():
    entries = [
        reading("지역 행사 안내.", "지역", key=f"S{i}", support=-4, score=-9) for i in range(3)
    ]
    correct = reading("올해 행사는 수원에서 열린다.", "수원", key="S4")
    assert rerank("행사는 어디에서 열리는가?", entries + [correct]) == [correct]


def test_late_candidate_rechecked_without_moving_offsets(monkeypatch):
    item = reading("이전 안내문. " * 90 + "행사 개최지는 제천이다.", "제천")
    qa, verifier = Mock(), Mock()
    qa.propose.return_value = [[item.span]]
    verifier.scores.side_effect = [[-2], [4]]
    monkeypatch.setattr(agent, "_load_reader", lambda *_: qa)
    monkeypatch.setattr(agent, "_load_sufficiency", lambda *_: verifier)
    profile = agent.ExtractiveReaderConfig(
        implementation="generative",
        evidence_policy="joint_korean_span",
        boundary_model_dir="/reader",
        sufficiency_model_dir="/verifier",
        top_k=4,
    )
    (row,) = agent._joint_readings(profile, "행사 개최지는?", [item.document])
    assert row.span == item.span
    assert row.support == 3
    fragment = verifier.scores.call_args.args[1][0]["content"]
    assert "제천" in fragment and len(fragment) < len(item.document["content"])


@pytest.mark.parametrize(
    ("between", "expected"),
    [
        ("", "2018년"),
        ("이듬해에 이전했다. ", None),
        ("2020년 위원회가 열렸다. ", None),
        ("1999년도에 결성되었다. ", None),
    ],
)
@pytest.mark.asyncio
async def test_year_reference_needs_uninterrupted_antecedent(between, expected):
    body = "2018년 1월에 공지를 냈다. " + between + "그해 4월 공원이 문을 열었다."
    item = reading(body, "2018년", support=-1)
    model = AsyncMock()
    model.generate_text.return_value = "그해 4월"
    result = await read(model, "공원이 문을 연 해는?", [item])
    assert (result and result["answer"]) == expected
    if expected:
        assert result["quote"] == body and result["start"] == 0


@pytest.mark.asyncio
async def test_overruling_an_explicit_refusal_requires_local_query_anchors():
    item = reading("동해항의 신규 부두는 서쪽이다.", "서쪽", support=1.7)
    model = AsyncMock()
    model.generate_text.return_value = "NONE"
    assert await read(model, "옛 성곽의 부두는 어디인가?", [item]) is None
    assert (await read(model, "동해항의 신규 부두는 어디인가?", [item]))["answer"] == "서쪽"


def test_unique_korean_spacing_variation_only_returns_the_source():
    item = reading("행사는 서울 숲에서 열린다.", "서울 숲")
    refs = prompt("행사 장소는?", [item])[1]
    assert locate("행사 장소는?", refs, "서울숲") == "[1] 서울 숲"
    repeated = reading("서울 숲에서 출발한다. 서울 숲에 돌아온다.", "서울 숲")
    with pytest.raises(ValueError):
        locate("출발지는?", prompt("출발지는?", [repeated])[1], "서울숲")
    for source, answer in (("12 300원", "12300원"), ("일 이 삼", "일이사"), ("서 울역", "서-울역")):
        data = reading(source, source)
        with pytest.raises(ValueError):
            locate("내용?", prompt("내용?", [data])[1], answer)


@pytest.mark.asyncio
async def test_place_question_distinguishes_event_and_venue():
    item = reading("서해호텔에서 봄맞이 행사를 열었다.", "서해호텔")
    model = AsyncMock()
    model.generate_text.return_value = "봄맞이 행사"
    assert (await read(model, "개최 장소는?", [item]))["answer"] == "서해호텔"
    assert (await read(model, "행사 이름은?", [item]))["answer"] == "봄맞이 행사"


@pytest.mark.asyncio
async def test_nominal_alternative_needs_corroboration_at_the_same_position():
    body = "품질 검사가 주요 업무이다."
    item = reading(body, "검사")
    alt = reading(body, "품질 검사")
    model = AsyncMock()
    model.generate_text.return_value = "품질 검사가 주요 업무"
    q = "대표 업무는?"
    assert (await read(model, q, [item]))["answer"] == "품질 검사가 주요 업무"
    assert (await read(model, q, [replace(item, alternatives=(alt.span,))]))[
        "answer"
    ] == "품질 검사"


@pytest.mark.asyncio
async def test_time_question_retains_the_date_in_the_generated_clause():
    item = reading("도서관은 시청이 본관을 개방한 1998년부터 운영했다.", "시청")
    model = AsyncMock()
    model.generate_text.return_value = "시청이 본관을 개방한 1998년부터"
    result = await read(model, "도서관은 언제부터 운영했나?", [item])
    assert result["answer"] == "시청이 본관을 개방한 1998년부터"


@pytest.mark.asyncio
async def test_literal_organization_includes_evidence_of_the_named_speakers_action():
    text = "문화재단 한지우 대표가 참석했다. 기조연설을 맡은 한지우 대표는 지역사를 소개했다."
    item = reading(text, "한지우")
    model = AsyncMock()
    model.generate_text.return_value = "문화재단"
    result = await read(model, "기조연설을 맡은 사람의 소속 기관은?", [item])
    assert result["answer"] == "문화재단"
    assert result["quote"] == text


def test_overlapping_spacing_variants_remain_ambiguous():
    item = reading("가 가 가 가", "가")
    with pytest.raises(ValueError):
        locate("이름은?", prompt("이름은?", [item])[1], "가가가")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "body", "candidate", "literal", "answer"),
    [
        (
            "수상자는 누구인가?",
            "수상자는 엘리 J. 스미스다. 다음은 공연이다.",
            "엘리 J. 스미스",
            "엘리 J. 스미스",
            "엘리 J. 스미스",
        ),
        (
            "심사에 참여한 자는?",
            "심사에는 심사위원장 이서준 교수가 참여했다.",
            "이서준 교수",
            "심사위원장 이서준 교수",
            "이서준 교수",
        ),
        (
            "인증한 도구는?",
            "장갑, 가운 등의 보호 장비를 인증했다.",
            "보호 장비",
            "장갑, 가운 등의 보호 장비",
            "보호 장비",
        ),
        ("접수 날짜는?", "접수는 오는 18일이다.", "18일", "오는 18일", "18일"),
        ("현행 기간은 몇 년인가?", "현행 4년이다.", "4년", "현행 4년", "4년"),
        (
            "수수료는 얼마나 더 낮은가?",
            "기존보다 12.5% 이상 낮은 요금이다.",
            "12.5%",
            "12.5% 이상 낮은 요금",
            "12.5% 이상",
        ),
        ("최소 비율은 얼마인가?", "공급 비율은 15% 이상이다.", "15%", "15% 이상", "15% 이상"),
        ("항목은 몇 개인가?", "올해 6대 항목을 정했다.", "올해", "6대 항목", "6"),
        ("구매한 수량이 몇 개인가?", "작년에 6만 개를 구매했다.", "6만", "6만 개", "6만 개"),
        (
            "계획상 맡은 사람은 누구인가?",
            "맡은 사람은 김하나로 홍성우보다 빠르다.",
            "김하나",
            "김하나로 홍성우",
            "김하나",
        ),
        ("박람회의 개최일은 언제인가?", "오는 22일에서 23일로 바뀌었다.", "22일", "23일", "23일"),
        (
            "공원의 이름은 무엇인가?",
            "국립 바다 공원이다.",
            "공원",
            "국립 바다 공원",
            "국립 바다 공원",
        ),
    ],
)
async def test_source_boundaries_are_verified(question, body, candidate, literal, answer):
    item = reading(body, candidate)
    model = AsyncMock()
    model.generate_text.return_value = literal
    result = await read(model, question, [item])
    assert result["answer"] == body[result["start"] : result["end"]] == answer
    assert result["quote"] == body[result["quote_start"] : result["quote_end"]]
    assert result["quote_start"] <= result["start"] < result["end"] <= result["quote_end"]


@pytest.mark.asyncio
async def test_do_not_truncate_a_corroborated_quantity_comparison():
    body = "이 정원에는 4만 종이 넘는 식물이 있다."
    item = reading(body, "4만 종이", score=24)
    extra = reading(body, "4만 종이 넘는", score=16)
    model = AsyncMock()
    result = await read(model, "식물은 몇 종인가?", [replace(item, alternatives=(extra.span,))])
    assert result["answer"] == "4만 종이 넘는"
    assert result["end"] == extra.span.end
    model.generate_text.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("literal", "expected"),
    [("두 시간", True), ("2시간", True), ("12시간", False), ("두 번", False)],
)
async def test_explicit_travel_time_must_be_supported(literal, expected):
    model = AsyncMock()
    model.generate_text.return_value = "동부선"
    train = reading(f"동부선은 {literal} 만에 도착한다.", "동부선")
    result = await read(model, "두 시간 안에 도착하는 노선은?", [train])
    assert bool(result) is expected


@pytest.mark.asyncio
async def test_strong_negative_support_needs_explicit_topic():
    model = AsyncMock()
    model.generate_text.return_value = "동문"
    first = reading("입장은 동문에서 한다.", "동문", support=-5)
    assert not await read(model, "체육 대회의 출입구는?", [first])
    assert (await read(model, "박람회 출입구는?", [first]))["answer"] == "동문"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "body", "direct"),
    [
        ("한빛의 직전 대표는 누구인가?", "신임 대표 한빛은 길동의 뒤를 이어 취임했다.", True),
        ("한빛 이전 대표는 누구인가?", "대표 한빛은 길동의 뒤를 이어 선출되었다.", True),
        ("한빛 이전 대표는 누구인가?", "대표 한빛은 길동의 뒤를 이어 취임하지 않았다.", False),
        ("한빛 이전 대표는 누구인가?", "대표 민철은 길동의 뒤를 이어 선출되었다.", False),
        ("한빛 이전 감독은 누구인가?", "대표 한빛은 길동의 뒤를 이어 취임했다.", False),
        ("한빛의 후임 대표는 누구인가?", "대표 한빛은 길동의 뒤를 이어 선출되었다.", False),
    ],
)
async def test_succession_requires_the_requested_role_and_the_right_direction(
    question, body, direct
):
    item = reading(body, "길동의")
    model = AsyncMock()
    model.generate_text.return_value = "NONE"
    value = await read(model, question, [item])
    if direct:
        model.generate_text.assert_not_awaited()
        assert value["answer"] == "길동"
        assert body[value["start"] : value["end"]] == "길동"
    else:
        model.generate_text.assert_awaited_once()
        assert value is None
