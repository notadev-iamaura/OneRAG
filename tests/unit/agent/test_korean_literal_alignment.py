"""Check that improving literal alignment never substitutes unsupported text."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.generation.korean_calendar_evidence import office_holder
from app.modules.core.generation.korean_joint_reader import Reading, prompt, read, rerank, resolve
from app.modules.core.generation.korean_literal_choice import confident, locate
from app.modules.core.generation.korean_span_reader import _cited_span


def doc(body, answer, *, key="A", title="봄 축제", score=15, support=5):
    a = body.index(answer)
    span = _cited_span(body, 0, key, a, a + len(answer), score)
    return Reading({"id": key, "title": title, "content": body}, span, support)


def recover(item, q, raw):
    refs = prompt(q, [item])[1]
    result = resolve(q, [item], refs, locate(q, refs, raw))
    assert result is not None
    body = item.document["content"]
    assert result["answer"] == body[result["start"] : result["end"]]
    assert result["quote"] == body[result["quote_start"] : result["quote_end"]]
    return result


@pytest.mark.parametrize("space", ["\u00a0", "\u202f", "\u2007"])
def test_nonbreaking_space_preserves_original_codepoints(space):
    q = "조직의 정의는 무엇인가?"
    original = f"같은{space}목적을 공유하는 사람, 또는 단체"
    item = doc(f"조직이란 {original}를 뜻한다.", "단체")
    assert recover(item, q, original.replace(space, " "))["answer"] == original


@pytest.mark.parametrize("raw", ["수량 25개", "수량: 15개", "수량 15개.", "수량\n15개"])
def test_spacing_does_not_repair_a_different_unit_value_or_extra_tokens(raw):
    item = doc("수량\u00a015명", "15명")
    q = "등록 수는?"
    with pytest.raises(ValueError):
        locate(q, prompt(q, [item])[1], raw)


def test_ambiguous_spacing_requires_a_unique_mention():
    item = doc("서울\u00a0센터 A. 서울\u202f센터 A.", "센터")
    q = "행사장 이름은?"
    with pytest.raises(ValueError):
        locate(q, prompt(q, [item])[1], "서울 센터 A")


def test_second_passage_corroboration_needs_distinct_strong_evidence_for_same_subject():
    first = doc("봄 축제의 행사 장소는 새봄공원이다.", "새봄공원")
    first = replace(first, alternatives=(replace(first.span, score=14),))
    second = doc("새봄공원에서 봄 축제를 열었다.", "새봄공원", key="B")
    q = "봄 축제는 어디서 열렸는가?"
    assert confident(q, first, (second,))
    assert not confident(q, first, (first,))
    assert not confident(q, first, (replace(second, support=-1),))
    assert not confident("봄 축제는 언제 열렸는가?", first, (second,))
    assert not confident("가을 축제의 장소는?", first, (second,))


@pytest.mark.asyncio
async def test_unsupported_subtotal_cannot_establish_a_total():
    item = doc("동쪽에 5개, 북쪽에 3개를 놓았다.", "5개", support=-1)
    m = AsyncMock()
    assert await read(m, "상자는 모두 몇 개인가?", [item]) is None
    m.generate_text.assert_not_awaited()


def test_same_numbered_office_requires_place_role_and_unambiguous_term():
    body = "한가람(1925년 ~ 2010년)은 새봄시의 제9대(1982년 ~ 1988년) 시장이다."
    q = "1985년 새봄시 시장은 누구인가?"
    assert office_holder(q, body, "한가람")
    assert not office_holder(q.replace("새봄시", "다른시"), body, "한가람")
    assert not office_holder(q.replace("시장", "국왕"), body, "한가람")
    for year in ("1950", "1982", "1988", "2000"):
        assert not office_holder(q.replace("1985", year), body, "한가람")
    assert not office_holder(q, body.replace("시장이다", "시장이 아니었다"), "한가람")
    holder = doc(body, "한가람", key="B", title="한가람")
    vague = doc("한겨울은 새봄시 시장이었다.", "한겨울")
    assert rerank(q, [vague, holder]) == [holder]
    assert recover(holder, q, "한가람")["answer"] == "한가람"


@pytest.mark.parametrize(
    "q, literal, raw, expected",
    [
        ("신청은 몇 세부터인가?", "70세", "70세 이상 시민 전원", "70세"),
        ("등록 번호는 제 몇 호인가?", "제17호", "등록 번호 제17호", "제17호"),
        ("가장 인원이 늘어난 업종은?", "서비스업", "서비스업(25명)", "서비스업"),
        ("행사 이름은?", "새봄", "새봄(Spring)", "새봄"),
    ],
)
def test_corroborated_minimal_form_in_the_same_quote(q, literal, raw, expected):
    body = "결과는 " + raw + "이다."
    first = doc(body, literal)
    item = replace(first, alternatives=(doc(body, raw, score=7).span,))
    assert recover(item, q, raw)["answer"] == expected


def test_annual_date_and_one_time_events_have_different_scopes():
    item = doc("시민의 날은 매년 6월 3일이다.", "매년 6월 3일")
    assert recover(item, "시민의 날은 언제인가?", "6월 3일")["answer"] == "매년 6월 3일"
    assert recover(item, "올해 시민의 날은 언제인가?", "6월 3일")["answer"] == "6월 3일"


def test_same_literal_can_have_a_distinct_proposed_position():
    body = "서울은 회사의 본사다. 지난달 새 지점은 서울에서 열었다."
    item = doc(body, "서울", score=1)
    a = body.rindex("서울")
    better = _cited_span(body, 0, "A", a, a + 2, 9)
    item = replace(item, span=doc(body, "회사").span, alternatives=(better,))
    result = recover(item, "새 지점을 연 도시는 어디인가?", "서울")
    assert result["start"] == a


@pytest.mark.asyncio
async def test_two_office_holders_for_the_same_term_are_not_decided_by_rank():
    q = "1985년 새봄시 시장은 누구인가?"
    a = doc("한가람은 새봄시의 시장(1982년 ~ 1988년)이었다.", "한가람", title="한가람")
    b = doc("김다온은 새봄시의 시장(1983년 ~ 1987년)이었다.", "김다온", title="김다온", key="B")
    # Two competing readings need separate passages to reach the joint decision.
    others = [doc("주변 도시의 행사다.", "행사", key=x, support=-7) for x in "CDE"]
    m = AsyncMock()
    assert await read(m, q, [a, b, *others]) is None
    m.generate_text.assert_not_awaited()


@pytest.mark.parametrize("factor, expected", [(3, True), (4, False), (13, False)])
def test_a_subtotal_or_an_unrelated_duration_is_not_a_matching_ratio(factor, expected):
    q = f"기존 대기시간의 {factor}분의 1로 줄어든 방식은?"
    d = doc("기본형은 12분이고 빠른형은 4분이다.", "빠른형")
    refs = prompt(q, [d])[1]
    assert (resolve(q, [d], refs, "[1] 빠른형") is not None) == expected


def test_repeated_phrase_cannot_lose_a_different_event_or_its_year():
    body = "신청자는 한별이었다. 2024년 수상자는 한별이었다."
    item = doc(body, "한별")
    q = "2024년 수상자는 누구인가?"
    row = resolve(q, [item], prompt(q, [item])[1], "[2] 한별")
    assert row["start"] == body.rindex("한별")


@pytest.mark.parametrize(
    "question,text,answer",
    [
        ("나래항의 물류센터가 이전한 날은?", "항만청은 5일에 이전했다.", "5일"),
        ("한마을 조합의 심사 절차는 무엇인가?", "직원은 추천제로 뽑는다.", "추천제"),
    ],
)
@pytest.mark.asyncio
async def test_do_not_override_a_refusal_without_the_subject_or_action(question, text, answer):
    item = doc(text, answer)
    model = AsyncMock()
    model.generate_text.return_value = "NONE"
    assert await read(model, question, [item]) is None


@pytest.mark.parametrize(
    "question,text,answer",
    [
        ("2007년 행사의 개최지는?", "2007년 행사는 마감됐다. 올해 행사는 경주에서 열린다.", "경주"),
        ("해안시와 정원시가 협약을 맺은 날은?", "해안시가 남문시와 협약한 날은 12일이다.", "12일"),
    ],
)
@pytest.mark.asyncio
async def test_weak_passage_must_support_every_stated_party_and_year(question, text, answer):
    item = doc(text, answer, support=0.6)
    model = AsyncMock()
    model.generate_text.return_value = answer
    assert await read(model, question, [item]) is None


def test_focused_answer_stays_in_the_origins_of_the_longer_statement():
    text = "컨설팅은 보류되었다. 이 대표는 “신청이 어렵지 않다”며 “반면 컨설팅 도입 후 매출이 증가했다”고 설명했다."
    item = doc(text, "컨설팅")
    row = recover(item, "매출 증가의 계기는 무엇인가?", "컨설팅 도입 후 매출이 증가했다")
    assert row["answer"] == "컨설팅"
    assert row["start"] == text.rindex("컨설팅")
    assert "매출" in row["quote"]


def test_named_zoom_ratio_retains_numeric_unit_and_quote():
    item = doc("두 종류 중 작은 제품은 1.2배 줌, 큰 제품은 2배 줌을 지원한다.", "2배")
    row = recover(item, "작은 제품의 줌 배율은?", "1.2배 줌")
    assert row["answer"] == "1.2배"
    assert row["quote"] == item.document["content"]


@pytest.mark.asyncio
async def test_service_dates_and_office_are_bound_to_the_same_person():
    q = "1838년 가람국 국왕은 누구인가?"
    body = "다온 국왕(1800년 ~ 1870년)은 1830년 5월 1일부터 1850년 12월 2일까지 재위했던 제4대 가람국 국왕이다."
    top = doc(body, "다온 국왕", title="다온 국왕")
    item = replace(top, alternatives=(doc(body, "다온").span,))
    model = AsyncMock()
    row = await read(model, q, [item])
    assert row is not None and row["answer"] == "다온" and row["quote"] == body
    assert body[row["start"] : row["end"]] == row["answer"]
    model.generate_text.assert_not_awaited()
    for year in ("1820", "1830", "1850", "1851"):
        assert not office_holder(q.replace("1838", year), body, "다온")
    for text in ("재위할 예정이었던", "살았던", "재위를 대행했던"):
        assert not office_holder(q, body.replace("재위했던", text), "다온")
    assert not office_holder(q.replace("가람국", "새봄국"), body, "다온")
    assert not office_holder(q.replace("국왕", "총리"), body, "다온")


def test_bound_belongs_to_the_duration_but_not_the_maximum():
    item = doc("지원 기간은 3년 이하로 제한된다.", "3년")
    assert recover(item, "지원 기간은?", "3년")["answer"] == "3년 이하"
    assert recover(item, "최대 지원 기간은?", "3년")["answer"] == "3년"


def test_previous_count_requires_same_comparison_and_matching_proposal():
    body = "이번 행사 참가자는 5만명으로 지난해 5만1300명과 큰 차이가 없었다."
    top = doc(body, "5만명")
    item = replace(top, alternatives=(doc(body, "5만1300명").span,))
    q = "작년 행사 참가자는 몇 명인가?"
    row = recover(item, q, "5만명")
    assert row["answer"] == "5만1300명" and row["quote"] == body
    assert recover(item, q.replace("작년", "이번"), "5만명")["answer"] == "5만명"
    assert resolve(q, [top], prompt(q, [top])[1], "[1] 5만명") is None
    separate = body.replace("지난해", "지난해 다른 행사 참가자")
    other = replace(doc(separate, "5만명"), alternatives=(doc(separate, "5만1300명").span,))
    assert resolve(q, [other], prompt(q, [other])[1], "[1] 5만명") is None


def test_labelled_ratio_keeps_decimals_and_units_at_the_selected_occurrence():
    q = "새봄사의 분할비율은?"
    body = "분할비율은 가람사 0.45, 새봄사 0.55로 정해졌다."
    item = doc(body, "0.55")
    row = recover(item, q, "새봄사 0.55")
    assert row["answer"] == "0.55" and row["quote"] == body
    rate = doc("증가율은 새봄사 -2.34%로 나타났다.", "-2.34%")
    assert recover(rate, "새봄사의 비율은?", "새봄사 -2.34%")["answer"] == "-2.34%"


def test_place_class_is_separable_only_with_support_and_explicit_question():
    text = "산맥은 아시아 대륙을 가로지른다."
    first = doc(text, "아시아 대륙")
    item = replace(first, alternatives=(doc(text, "아시아").span,))
    q = "산맥이 어느 대륙을 가로지르는가?"
    assert recover(item, q, "아시아 대륙")["answer"] == "아시아"
    assert recover(first, q, "아시아 대륙")["answer"] == "아시아 대륙"


def test_event_mention_is_neither_definition_nor_effective_date():
    item = doc("공급에 대한 신규 계약이 체결됐다.", "공급에 대한 신규 계약")
    q = "신규 계약이란 무엇인가?"
    assert resolve(q, [item], prompt(q, [item])[1], "[1] 공급에 대한 신규 계약") is None
    assert recover(item, "어떤 계약이 체결됐나?", "공급에 대한 신규 계약")
    date = doc("5월 3일에 발표된 새 정책이다.", "5월 3일")
    q = "새 정책을 시행하는 날은?"
    assert resolve(q, [date], prompt(q, [date])[1], "[1] 5월 3일") is None
    assert recover(date, "새 정책을 발표한 날은?", "5월 3일")


def test_passive_relation_requires_the_same_agent_and_action():
    q = "푸른재단이 후원한 단체의 이름은?"
    generic = doc("푸른재단은 각 지역 단체에 후원 정보를 제공했다.", "푸른재단", support=4)
    active = doc("새봄은 푸른재단(FB)의 후원을 받았다.", "새봄", key="B", score=4, support=5)
    assert rerank(q, [generic, active]) == [active]
    for line in (
        "새봄은 푸른재단을 후원했다.",
        "새봄은 다른재단의 후원을 받았다.",
        "새봄은 푸른재단의 후원을 받았다는 보도를 정정했다.",
        "새봄은 푸른재단의 추천을 받았다.",
    ):
        alternate = doc(line, "새봄", key="B", score=4, support=5)
        assert rerank(q, [generic, alternate]) == [generic]


def test_following_demonstrative_keeps_its_subject_and_exact_predicate():
    first = "달빛호는 별빛시의 유일한 여객선이다."
    second = "이 여객선은 무료 승선 혜택을 제공한다."
    distractor = "유료 승선권은 달빛호에서 판매한다."
    body = " ".join([first, second, distractor])
    q = "무료 승선 혜택을 제공하는 배는?"
    item = doc(body, "달빛호")
    row = recover(item, q, "달빛호")
    assert row["start"] == 0 and row["quote"] == first + " " + second
    mismatch = doc(body.replace("이 여객선", "이 식당"), "달빛호")
    assert recover(mismatch, q, "달빛호")["quote"] == first


def test_abbreviated_role_cannot_be_answered_from_an_unrelated_headline():
    q = "김사장이 개발한 제품은?"
    other = doc("새봄사, 새 제품 겨울별 개발", "겨울별", title="경제 소식")
    assert resolve(q, [other], prompt(q, [other])[1], "[1] 겨울별") is None
    related = doc("김하늘 사장이 새 제품 겨울별을 개발했다.", "겨울별")
    assert recover(related, q, "겨울별")


def test_direct_cause_must_modify_the_requested_event_and_include_its_actor():
    text = "점검이 지연돼 배송팀이 파업하여 초래한 배송 지연은 이틀간 이어졌다."
    q = "배송 지연이 발생한 원인은?"
    actor = doc(text, "배송팀")
    cause = doc(text, "배송팀이 파업하여").span
    item = replace(actor, alternatives=(cause,))
    assert recover(item, q, "점검이 지연돼")["answer"] == cause.answer
    assert recover(actor, q, "점검이 지연돼")["answer"] == "점검이 지연돼"
    assert recover(item, "점검이 지연된 원인은?", "점검이 지연돼")["answer"] == "점검이 지연돼"
