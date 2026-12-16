"""Limit Korean evidence to the subject, event and scope of the actual request."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.generation.korean_calendar_evidence import term_start
from app.modules.core.generation.korean_definition_evidence import unit_definition
from app.modules.core.generation.korean_fact_scope import unsupported_scope
from app.modules.core.generation.korean_joint_reader import (
    Reading,
    _ask,
    _comparison_sentence,
    prompt,
    read,
    rerank,
    resolve,
)
from app.modules.core.generation.korean_question_constraints import relation_supported
from app.modules.core.generation.korean_source_focus import (
    agreed_source,
    graduation_record,
    named_birth_record,
    statement_scope,
)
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


@pytest.mark.parametrize(
    ("q", "body", "answer", "insufficient"),
    [
        ("기금을 내겠다고 말한 사람은?", "하늘은 지역 연구원이다.", "하늘", True),
        ("기금을 내겠다고 말한 사람은?", "하늘은 기금을 내겠다고 밝혔다.", "하늘", False),
        ("가람시 시장은 누구인가?", "다온 도지사가 참석했다.", "다온", True),
        ("가람시 시장은 누구인가?", "다온 시장이 참석했다.", "다온", False),
        ("새봄을 상징하는 색은?", "새봄의 로고는 초록색으로 그렸다.", "초록색", True),
        ("새봄의 로고를 상징하는 색은?", "새봄의 로고는 초록색으로 그렸다.", "초록색", False),
        ("직원이 받은 수수료는?", "이체 수수료는 100원이다.", "100원", True),
        ("직원이 받은 수수료는?", "직원에게 수수료 100원을 지급했다.", "100원", False),
        ("초대 정부는 누구인가?", "가람 정부를 수립했다.", "가람 정부", True),
    ],
)
def test_requested_role_and_predicate_must_match(q, body, answer, insufficient):
    assert unsupported_scope(q, answer, body, body.index(answer), "소식") is insufficient


def test_day_of_month_and_weekday_are_not_interchangeable():
    item = sample("신청은 18일(금)까지 받는다.", "18일", "18일(금)")
    assert literal("신청 마감 날은 며칠인가?", item, "18일(금)")["answer"] == "18일"
    assert literal("신청은 며칠 동안 받나?", item, "18일(금)")["answer"] == "18일(금)"
    week = sample("행사는 9월 12일부터 14일까지 열린다.", "9월 12일")
    row = literal("행사가 열리는 날은 며칠부터인가?", week, "9월 12일부터")
    assert row["answer"] == "12일"
    assert row["start"] == week.document["content"].index("12일")
    assert row["quote"] == week.document["content"]
    assert (
        literal("행사가 열리는 날은 몇 월 며칠부터인가?", week, "9월 12일부터")["answer"]
        == "9월 12일부터"
    )


def test_requested_count_and_full_geographic_unit():
    item = sample("올해 대회에는 18개국이 참가했다.", "18개국", "18개")
    assert literal("대회에 참가한 국가 수는?", item, "18개국")["answer"] == "18개"
    assert literal("대회에 참가한 나라는 몇 개국인가?", item, "18개국")["answer"] == "18개국"


def test_joint_subject_outweighs_a_single_actor_with_identical_wording():
    first = "다온은 구름과 협력해 푸른팀의 우승에 기여했다."
    second = "다온은 푸른팀이 우승하도록 도왔다."
    body = first + " " + second
    item = sample(body, "푸른팀")
    a = body.rindex("푸른팀")
    item = replace(item, span=_cited_span(body, 0, "p", a, a + 3, 14))
    q = "다온과 구름은 누가 우승하도록 도왔나?"
    refs = prompt(q, [item])[1]
    row = resolve(q, [item], refs, "[2] 푸른팀")
    assert row["quote"] == first
    assert resolve(q.replace("구름", "하늘"), [item], refs, "[2] 푸른팀")["quote"] == second


def test_round_trip_destination_has_to_be_the_explicit_origin():
    body = "봄역, 가을역에서 각각 출발해 모두 출발지로 돌아오는 노선이다."
    item = sample(body, "가을역")
    row = literal("가을역에서 출발하는 노선의 도착지는 어디인가?", item, "출발지로 돌아오는")
    assert row["answer"] == "가을역" and row["start"] == body.index("가을역")
    assert (
        literal("겨울역에서 출발하는 노선의 도착지는 어디인가?", item, "출발지로 돌아오는")[
            "answer"
        ]
        == "출발지로 돌아오는"
    )


def test_subjects_keep_internal_parentheses_but_drop_a_trailing_translation():
    names = "다온(Daon)과 하늘"
    both = names + "(Haneul)"
    item = sample(both + "이 함께 썼다.", names, both)
    assert literal("책은 누가 썼나?", item, both)["answer"] == names
    assert literal("누가 썼나? 영문 표기 포함", item, both)["answer"] == both


def test_two_attested_headwords_and_a_matching_definition():
    phrase = "인쇄 전에 원고의 오탈자를 찾는 작업"
    pair = "교정(Proofreading) 또는 교열"
    item = sample(pair + "은 " + phrase + "을 뜻한다.", "교정", pair, "교열", title="교정")
    assert literal(phrase + "을 무엇이라고 하나요?", item, "교정")["answer"] == "교열"
    assert literal("어떤 작업을 무엇이라고 하나요?", item, "교정")["answer"] == "교정"


def test_complete_category_requires_a_supported_span_and_a_named_topic():
    base = "방목과 목축"
    whole = base + "을 생활의 기반으로 하는 사회"
    item = sample("방목사회는 " + whole + "이다.", base, whole, title="방목사회")
    assert literal("방목 생활이란?", item, base)["answer"] == whole
    assert literal("정착 생활이란?", item, base)["answer"] == base


def test_defining_passage_is_preferred_only_with_a_second_independent_unit():
    q = "길이의 SI 단위는 무엇인가?"
    a = sample("길이의 SI 단위는 미터이고 기호는 m이다.", "미터", title="길이")
    b = sample(
        "길이의 SI 단위는 미터로 1 미터는 100 센티미터이다.", "미터로", title="길이", key="b"
    )
    item, row = unit_definition(q, [a, b])
    assert item == b and row["answer"] == "미터"
    assert b.document["content"][row["start"] : row["end"]] == row["answer"]
    assert unit_definition(q, [b]) is None
    other = sample("거리의 단위는 미터다.", "미터", title="거리")
    assert unit_definition(q, [other, b]) is None


def test_same_length_at_an_explicit_upper_bound_requires_the_same_unit_and_topic():
    body = "가든역에서 9㎞였다. 가든역에서 4~9㎞ 구간이 허용된다."
    item = sample(body, "9㎞", "4~9㎞")
    q = "가든역에서 허용 거리는 최대 몇 km까지인가?"
    row = literal(q, item, "9㎞")
    assert row["start"] == body.rindex("9㎞")
    assert row["quote"] == body.split(". ")[1]
    assert literal(q.replace("km", "cm"), item, "9㎞") is None
    assert literal(q.replace("최대", "최소"), item, "9㎞") is None


def test_official_position_includes_attested_original_script_only_for_an_office():
    full = "도서관장(圖書館長)"
    item = sample("그의 직책은 " + full + "이었다.", "도서관장", full)
    assert literal("그의 직책은?", item, "도서관장")["answer"] == full
    assert literal("그의 직책을 한글로 적으면?", item, "도서관장")["answer"] == "도서관장"


@pytest.mark.parametrize(
    ("q", "text", "value", "extended", "expected"),
    [
        ("담당 임원의 근무 햇수는?", "그는 3년째 이곳에서 근무한다.", "3년", "3년째", "3년"),
        ("행사는 며칠에 열릴 예정인가?", "행사는 오는 9일 열린다.", "9일", "오는 9일", "9일"),
        (
            "접수 날짜는 며칠까지인가?",
            "접수는 2025년 3월 9일 자정까지 가능하다.",
            "9일",
            "2025년 3월 9일 자정까지",
            "9일",
        ),
        ("축제에 출전한 팀은 몇 팀인가?", "올해 14개팀이 출전했다.", "14개팀", "14개", "14개"),
        (
            "어떤 유형의 지원자인가?",
            "그는 의외로 강한 지원자였다.",
            "강한 지원자",
            "의외로 강한 지원자",
            "강한 지원자",
        ),
    ],
)
def test_requested_extent_keeps_proven_units(q, text, value, extended, expected):
    item = sample(text, value, extended)
    row = literal(q, item, max((value, extended), key=len))
    assert row["answer"] == expected and text[row["start"] : row["end"]] == expected
    assert row["quote"] == text


@pytest.mark.parametrize(
    ("q", "text", "value"),
    [
        ("하늘은 언제 광역시가 되었는가?", "하늘광역시: 일부 제외 (1983년)", "1983년"),
        ("행사 참가자가 하차한 역의 이름은?", "하늘경찰서와 협력했다.", "하늘"),
        ("어느 나라의 대회에서 자기소개를 했나?", "스웨덴의 대회에 참석했다.", "스웨덴"),
    ],
)
def test_the_date_or_place_of_an_unrelated_event_does_not_apply(q, text, value):
    assert literal(q, sample(text, value), value) is None


def test_formation_precedes_later_merger_in_a_named_entry():
    body = "가람연맹은 1910년부터 1930년까지 존재했던 단체다. 이후 1920년 다른 단체로 통합되었다."
    item = sample(body, "1920년", "1910년", title="가람연맹")
    q = "가람연맹의 설립일은 언제인가요?"
    row = literal(q, item, "1920년")
    assert row["answer"] == "1910년" and row["start"] == body.index("1910년")
    assert literal("가람연맹의 통합은 언제인가요?", item, "1920년")["answer"] == "1920년"
    assert literal(q, replace(item, alternatives=()), "1920년")["answer"] == "1920년"


def test_subgroup_percent_cites_the_same_named_result_and_the_entire_population():
    q = "전체 조사에서 30.1%를 차지한 항목은 중소기업 조사에서 몇 퍼센트인가?"
    first = "전체 조사에서 30.1%인 301명이 ‘품질’을 골랐다."
    last = "중소기업 조사에서 24.5%인 49명이 ‘품질’을 골랐다."
    text = first + " " + last
    row = literal(q, sample(text, "24.5%"), "24.5%")
    assert row["quote"] == text and row["start"] == text.index("24.5%")
    item = sample(text, "24.5%")
    q2 = q.replace("항목", "원인")
    assert resolve(q2, [item], prompt(q2, [item])[1], "NONE")["quote"] == text
    for other in (first.replace("품질", "가격"), first.replace("전체", "대기업"), "전년 " + first):
        item = sample(other + " " + last, "24.5%")
        assert literal(q, item, "24.5%")["quote"] == last
        assert resolve(q2, [item], prompt(q2, [item])[1], "NONE") is None


def test_previous_job_needs_a_time_cue_and_the_same_actor():
    q = "한다온의 이전 직업은 무엇인가?"
    current = sample("한다온은 의사다.", "의사", title="한다온")
    old = sample("한씨는 은퇴 전에 강사로 일했다.", "강사", title="한다온의 이야기", key="y")
    assert rerank(q, [current, old]) == [old]
    assert not relation_supported(q.replace("한다온", "송가람"), old.span.quote, "강사")
    assert not relation_supported(q, "한씨는 강사로 일했다.", "강사")
    assert not relation_supported(q, old.span.quote, "강사", title="한겨울의 과거")


def test_event_explanation_preserves_the_attributed_year_and_adjacent_clause():
    first = "두 기관이 갈라진 해는 1990년이다."
    next_line = "하늘재단이 사업철회를 선언하면서부터다."
    text = first + " " + next_line + " 하늘재단의 1990년 매출은 증가했다."
    item = sample(text, "1990년")
    row = literal("하늘재단이 사업철회를 밝힌 해는?", item, "1990년")
    assert row["quote"] == first + " " + next_line
    assert row["start"] == text.index("1990년")


def test_project_assignment_is_stronger_than_a_facility_name():
    text = "가람재단 교육원을 소개한다. 교육원 설립을 위해 가람재단을 수행기관으로 선정했다."
    item = sample(text, "가람재단")
    row = literal("교육원 설립을 실시한 단체는?", item, "가람재단")
    assert row["start"] == text.rindex("가람재단")
    assert row["quote"] == text.split(". ")[1]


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


@pytest.mark.parametrize(
    ("question", "quote", "word", "opposite"),
    [
        (
            "서진의 딸은 누구인가요?",
            "어머니 이지안은 시인이다.",
            "이지안",
            "서진의 어머니는 누구인가요?",
        ),
        (
            "새벽별이 실제로 운행을 시작한 것은 언제인가요?",
            "형식상 설립된 해는 1995년이었다.",
            "1995년",
            "새벽별의 법인 설립은 언제인가요?",
        ),
        (
            "해솔씨의 관향은 어디인가요?",
            "설화에 따르면 이들은 산솔에 정착했다.",
            "산솔",
            "이들은 어디에 정착했나요?",
        ),
        (
            "봄바람의 주된 원인은 무엇인가?",
            "일반적인 원인으로는 기압차가 있다.",
            "기압차",
            "새벽별의 주된 원인은 무엇인가?",
        ),
        (
            "새별은 언제 시장이 되었나?",
            "2003년 그의 후계자인 가온이 당선되었다.",
            "2003년",
            "가온이 시장이 된 때는 언제인가?",
        ),
    ],
)
def test_family_and_event_mismatches_do_not_prove_a_different_relation(
    question, quote, word, opposite
):
    args = word, quote, quote.index(word), "새벽별"
    assert unsupported_scope(question, *args)
    assert not unsupported_scope(opposite, *args)
    assert literal(question, sample(quote, word), word) is None


def test_purpose_phrase_keeps_the_action():
    part = "소음 피해를 줄이고자"
    line = part + " 하였다"
    item = sample(line + ".", line, part)
    assert literal("방음의 목적은?", item, line)["answer"] == part
    assert literal("문장을 인용하라", item, line)["answer"] == line
    assert literal("방음의 목적은?", replace(item, alternatives=()), line)["answer"] == line


def test_winning_team_cannot_be_replaced_by_its_leader():
    q = "대회의 우승팀은?"
    word = "솔빛 주도"
    team = "강물 연합팀"
    whole = word + "의 " + team
    body = whole + "이 우승했다."
    item = sample(body, "솔빛", whole, word)
    row = statement_scope(q, item, vars(item.alternatives[1]))
    assert row["answer"] == body[row["start"] : row["end"]] == team
    assert row["quote"] == body
    for other in ("누가 주도한 우승팀인가?", "우승팀을 이끈 나라는?"):
        assert statement_scope(other, item, vars(item.alternatives[1]))["answer"] == word
    denied = sample(whole + "이 우승했다는 말은 오보다.", word, whole)
    assert statement_scope(q, denied, vars(denied.span))["answer"] == word


def test_degree_names_include_the_school_only_for_reported_graduation():
    q = "해솔이 나온 대학교는 어디인가?"
    name = "은하 대학교"
    school = name + " 예술대학"
    body = f"그는 {school}(College of Arts)을 졸업했다."
    entry = sample(body, name, school)
    row = literal(q, entry, name)
    assert row["answer"] == body[row["start"] : row["end"]] == school
    for line in (f"{school}에 입학했다.", f"{school}을 졸업하지 못했다."):
        assert literal(q, sample(line, name, school), name)["answer"] == name
    assert literal(q, replace(entry, alternatives=()), name)["answer"] == name


def test_endpoint_tie_breaker_requires_two_sources_and_a_confirmed_interval():
    q = "새벽별 축제는 언제 종료되었나요?"
    end = "1975년"
    period = "1960년부터 1975년"
    last = sample("새벽별의 마지막 행사는 1975년 열렸다.", end)
    record = sample("축제는 " + period + "까지 개최되었다.", end, period, key="b", score=10)
    assert agreed_source(q, [last, record]) is record
    assert agreed_source(q, [last, replace(record, alternatives=())]) is None
    assert agreed_source("새벽별 축제는 언제 시작되었나?", [last, record]) is None
    assert agreed_source(q, [last, replace(record, support=0)]) is None


@pytest.mark.asyncio
async def test_remaining_share_needs_a_literal_and_cannot_override_a_refusal():
    q = "선두 거래처를 제외한 나머지 거래처의 비중은 몇 퍼센트인가?"
    body = "선두 거래처의 비중은 51%로 줄었고 기타 매출은 23%에서 31%로 올랐다."
    item = sample(body, "51%", "31%")
    model = AsyncMock()
    model.generate_text.return_value = "NONE"
    assert await read(model, q, [item]) is None
    assert "계산하지" in model.generate_text.call_args.kwargs["system_prompt"]
    model.generate_text.return_value = "49%"
    with pytest.raises(ValueError, match="absent"):
        await read(model, q, [item])
    model.generate_text.return_value = "23%"
    direct = sample("선두 거래처를 제외한 나머지 거래처의 비중은 23%다.", "23%")
    assert (await read(model, q, [direct]))["answer"] == "23%"
    await _ask(model, "대표 매출처 비율은?", [direct])
    assert "계산하지" not in model.generate_text.call_args.kwargs["system_prompt"]


def test_count_changes_groups_only_for_explicit_asymmetry_in_one_quote():
    q = "왼쪽과 오른쪽 중 한쪽만 조명을 켠 사람의 수는?"
    text = "양쪽 조명을 켠 사람은 72명, 한쪽 조명을 켠 사람은 28명이었다."
    item = sample(text, "72명", "28명")
    row = statement_scope(q, item, vars(item.span))
    assert row["answer"] == text[row["start"] : row["end"]] == "28명"
    assert row["quote"] == text
    for other in (
        "양쪽 조명을 켠 사람의 수는?",
        "한쪽만 켠 사람을 제외한 인원은?",
        "조명을 켠 사람의 수는?",
    ):
        assert statement_scope(other, item, vars(item.span))["answer"] == "72명"
    for changed in (
        replace(item, alternatives=()),
        replace(item, support=-1),
        sample(text.replace("한쪽 조명", "한쪽 경광등"), "72명", "28명"),
    ):
        assert statement_scope(q, changed, vars(changed.span))["answer"] == "72명"


def test_repeated_count_noun_retains_the_confirmed_numeral_and_unit_at_the_same_position():
    q = "새로 개설한 강좌는 몇 개인가요?"
    text = "기존 17개 강좌와 신규 9개 강좌가 있다."
    item = sample(text, "17개", "9개", "9개 강좌")
    full = vars(item.alternatives[1])
    row = statement_scope(q, item, full)
    assert row["answer"] == text[row["start"] : row["end"]] == "9개"
    assert statement_scope("새로 개설한 강좌의 이름은?", item, full) == full
    assert statement_scope(q, replace(item, alternatives=()), full) == full


def test_introduction_requires_two_agreeing_mentions_and_keeps_the_quoted_name():
    body = "인근 농장을 돌보는 ‘나루’ 할머니의 이야기다. 나루 할머니는 매일 외출한다."
    q = "인근 농장을 돌보는 사람은?"
    entry = sample(body, "나루", "‘나루’ 할머니", "나루 할머니")
    later = vars(entry.alternatives[-1])
    row = statement_scope(q, entry, later)
    assert row["answer"] == "나루" and row["start"] == body.index("나루")
    assert body[row["quote_start"] : row["quote_end"]] == row["quote"]
    for partial in (
        replace(entry, alternatives=entry.alternatives[1:]),
        replace(entry, alternatives=entry.alternatives[:1]),
        replace(entry, support=-1),
    ):
        assert statement_scope(q, partial, later) == later
    assert statement_scope("나루의 할머니 이름은?", entry, later) == later


def test_predecessor_mentioned_again_after_a_successors_election():
    quote = "2012년 그의 후계자인 가온이 시장으로 선출되었다. 새별은 정계를 떠났다."
    assert unsupported_scope("새별은 언제 시장이 되었는가?", "2012년", quote, 0, "새별")
    quote = "2012년 그의 후계자로 가온이 당선되었다."
    assert not unsupported_scope("가온은 언제 시장이 되었는가?", "2012년", quote, 0, "가온")


@pytest.mark.parametrize(
    ("question", "word", "blocked"),
    [
        ("이 빛의 파장은?", "노란빛보다 파장이 길고 붉은빛보다는 짧다", True),
        ("두 번째 다리의 길이는 얼마인가요?", "첫 다리보다 길다", True),
        ("여름철 수온은 어떤가?", "봄보다 높다", False),
        ("두 다리의 길이를 비교하면?", "첫 다리보다 길다", False),
        ("평균 온도는?", "낮보다 12도 낮다", False),
        ("높이는 몇 미터인가?", "원래보다 두 미터 높다", False),
        ("속력은?", "이전보다 두 배 빠르다", False),
        ("강의 깊이는?", "평균 수심 4m", False),
    ],
)
def test_physical_value_and_comparison_have_different_evidence_requirements(
    question, word, blocked
):
    body = "실측 결과 " + word + "."
    assert unsupported_scope(question, word, body, body.index(word), "측정") is blocked
    if blocked:
        assert literal(question, sample(body, word), word) is None


@pytest.mark.asyncio
async def test_education_prefers_attested_graduation_over_an_occupation():
    q = "안하늘의 학력은?"
    school = "은빛대학교"
    degree = school + "를 졸업"
    text = degree + "하고 기자로 일했다."
    title = "안하늘 (언론인)"
    entry = sample("안하늘은 기자이다.", "기자", title=title)
    study = sample(text, school, degree, title=title, key="study")
    study = replace(study, alternatives=(replace(study.alternatives[0], score=9),))
    assert rerank(q, [entry, study]) == [study]
    result = await read(AsyncMock(), q, [entry, study])
    assert result["source_id"] == "study" and result["quote"] == text
    assert result["answer"] == text[result["start"] : result["end"]] == degree
    assert literal("안하늘이 졸업한 학교명만 알려줘", study, school)["answer"] == school


def test_education_needs_a_matching_owner_completed_study_and_the_exact_phrase():
    q = "안하늘의 학력은?"
    school = "은빛대학교"
    degree = school + "를 졸업"
    text = degree + "했다."
    entry = sample(text, school, degree, title="안하늘")
    assert graduation_record(q, entry)["answer"] == degree
    assert not graduation_record("안하늘의 최종 학위는?", entry)
    assert not graduation_record("안하늘의 학력은?", replace(entry, alternatives=()))
    assert not graduation_record(q, replace(entry, support=0))
    assert not graduation_record(q, sample(text, school, degree, title="한하늘"))
    for context in (
        "문바다는 " + text,
        degree + "하고 싶었다.",
        degree + "했다는 소문은 허위였다.",
    ):
        assert not graduation_record(q, sample(context, school, degree, title="안하늘"))


@pytest.mark.asyncio
async def test_accession_uses_a_supported_term_with_its_named_lead_and_ignores_a_birth_year():
    q = "별하늘은 몇 년도에 시장이 되었는가?"
    title = "별하늘"
    text = "별하늘(1950년 3월 4일 ~ )은 초대 시장이다. 1996년부터 2000년까지 시장직을 맡았다."
    bio = sample(text, "1950년", "1996년", title=title, key="term")
    later = sample("2001년 그의 후임으로 새로운 시장이 당선되었다.", "2001년", title=title)
    assert rerank(q, [later, bio]) == [bio]
    row = await read(AsyncMock(), q, [later, bio])
    assert row["answer"] == text[row["start"] : row["end"]] == "1996년"
    assert row["source_id"] == "term" and row["quote"] == text
    assert literal(q, bio, "1950년") is None
    assert not term_start(q, replace(bio, alternatives=()))
    assert not term_start("별하늘은 언제 시장직을 그만두었는가?", bio)
    assert not term_start("별하늘은 언제 회장이 되었는가?", bio)
    assert not term_start("별하늘은 언제 다시 시장이 되었는가?", bio)
    assert not term_start("다른이는 언제 시장이 되었는가?", bio)


@pytest.mark.asyncio
async def test_term_conflict_even_outside_the_shortlist_abstains():
    q = "윤바다는 언제 감독이 되었나요?"

    def term(year, key):
        body = year + "부터 2016년까지 감독직을 맡았다."
        return sample("윤바다는 " + body, year, title="윤바다", key=key)

    a, b = term("2010년", "a"), term("2012년", "b")
    assert term_start(q, a) and term_start(q, b)
    assert await read(AsyncMock(), q, [a, b]) is None
    for prefix in ("김나무는 ", "윤바다의 후임자는 ", "윤바다는 임시 "):
        text = prefix + "2011년부터 2016년까지 감독직을 맡았다."
        assert not term_start(q, sample(text, "2011년", title="윤바다"))
    assert not term_start(q, term("2017년", "c"))
    assert not term_start(q, replace(a, support=0))


def test_biography_requires_the_same_full_name_and_preserves_real_term_labels():
    q = "미르는 언제 의장이 되었나요?"
    text = "하늘 푸른 미르(1955년 ~ )는 의장이다. 1990년부터 2001년까지 의장직을 맡았다."
    item = sample(text, "1955년", "1990년", title="하늘 미르")
    assert term_start(q, item)["answer"] == "1990년"
    assert not term_start(q, sample(text, "1955년", "1990년", title="별빛 미르"))
    body = "의장 미르(1990년~2001년)"
    assert not unsupported_scope(q, "1990년", body, body.index("1990년"), "미르")
    assert not term_start(
        q,
        sample(
            text.replace("맡았다.", "맡았다는 소문이다."), "1955년", "1990년", title="하늘 미르"
        ),
    )


@pytest.mark.parametrize(
    ("question", "title", "statement", "answer", "reject"),
    [
        (
            "봄 축제는 언제 열리나요?",
            "2020년 봄 축제",
            "축제는 4월 8일에 시작했다.",
            "4월 8일",
            True,
        ),
        (
            "2020년 봄 축제는 언제 열렸나요?",
            "2020년 봄 축제",
            "축제는 4월 8일에 시작했다.",
            "4월 8일",
            False,
        ),
        (
            "우리 리그는 언제 개최되나요?",
            "2024년 우리 리그 시즌",
            "정규 시즌은 5월 3일에 시작되어 8월 1일까지 진행되었다.",
            "5월 3일",
            True,
        ),
        (
            "우리 리그는 언제 시작하나요?",
            "2024년 우리 리그 시즌",
            "매년 5월 3일에 시작했다.",
            "5월 3일",
            False,
        ),
        (
            "첫 축제는 언제 열렸나요?",
            "2020년 봄 축제",
            "축제는 4월 8일에 시작했다.",
            "4월 8일",
            False,
        ),
        (
            "가장 면적이 큰 도시는?",
            "도시",
            "동쪽으로 가온부터 서쪽으로 다온까지 이어진다.",
            "다온",
            True,
        ),
        (
            "동쪽 끝의 도시는?",
            "도시",
            "서쪽으로 가온부터 동쪽으로 다온까지 이어진다.",
            "다온",
            False,
        ),
        (
            "가장 면적이 큰 도시는?",
            "도시",
            "서쪽은 가장 면적이 큰 다온까지 이어진다.",
            "다온",
            False,
        ),
    ],
)
def test_scope_of_one_edition_and_boundary_of_a_region(question, title, statement, answer, reject):
    issue = unsupported_scope(question, answer, statement, statement.index(answer), title)
    assert issue is reject
    if reject:
        assert literal(question, sample(statement, answer, title=title), answer) is None


def test_office_location_needs_an_attested_complete_street_and_the_same_anchor():
    district = "하늘도 은빛시 한솔구"
    address = district + " 산들길 9-3"
    text = "본사는 " + address + " (별빛동)에 위치한다."
    q = "푸른나무의 본사는 어디인가?"
    item = sample(text, district, address)
    selected = literal(q, item, district)
    assert selected["answer"] == address == text[selected["start"] : selected["end"]]
    assert selected["quote"] == text
    for other in (
        "본사는 어느 지역에 위치하나?",
        "본사가 위치한 도시는?",
        "본사는 이전에 어디였나?",
    ):
        assert literal(other, item, district)["answer"] == district
    for partial in (
        replace(item, alternatives=()),
        replace(item, alternatives=(replace(item.alternatives[0], score=1),)),
        sample(text.replace("본사", "자택"), district, address),
        sample(text.replace("위치한다", "이전할 예정이다"), district, address),
        sample(text, district, address[:-2]),
    ):
        assert statement_scope(q, partial, vars(partial.span))["answer"] == district
    other = text + " 본사는 " + address + "에 있다."
    first = sample(other, district, address)
    later = _cited_span(
        other, 0, "p", other.rindex(address), other.rindex(address) + len(address), 15
    )
    assert (
        statement_scope(q, replace(first, alternatives=(later,)), vars(first.span))["answer"]
        == district
    )
