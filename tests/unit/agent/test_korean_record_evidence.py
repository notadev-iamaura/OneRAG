"""Validate Korean role, event and schedule choices against full source offsets."""

from dataclasses import replace

import pytest

from app.modules.core.generation.korean_calendar_evidence import dated_usage
from app.modules.core.generation.korean_joint_reader import Reading, prompt, resolve
from app.modules.core.generation.korean_record_evidence import (
    linked_count,
    record_evidence,
    term_origin,
)
from app.modules.core.generation.korean_source_focus import agreed_source, named_death_record
from app.modules.core.generation.korean_span_reader import _cited_span


def passage(text, candidate, *others, title="가람일보", key="p"):
    def span(value):
        start = text.index(value)
        return _cited_span(text, 0, key, start, start + len(value), 15)

    return Reading(
        {"id": key, "content": text, "title": title}, span(candidate), 5, tuple(map(span, others))
    )


def ask(item, q, answer):
    refs = prompt(q, [item])[1]
    key = next(i for i, r in refs.items() if answer in r.text)
    result = resolve(q, [item], refs, "[" + key + "] " + answer)
    if result:
        body = item.document["content"]
        assert result["answer"] == body[result["start"] : result["end"]]
        assert result["quote"] == body[result["quote_start"] : result["quote_end"]]
        assert result["quote_start"] <= result["start"] < result["end"] <= result["quote_end"]
    return result


def test_executive_is_linked_to_a_single_matching_company():
    q = "ABC 제품을 만든 회사의 대표 이름은?"
    text = "ABC 연구소는 지사를 열었다. 리 민(Lee Min) ABC CEO는 회견을 열었다."
    item = passage(text, "ABC 연구소", title="ABC 연구소의 새 지사")
    assert ask(item, q, "ABC 연구소")["answer"] == "리 민"
    for other in (
        text.replace("ABC CEO", "DEF CEO"),
        text + " 김 가람(Kim Garam) ABC CEO는 간담회를 열었다.",
        text.replace("회견", "퇴임 회견"),
    ):
        result = ask(passage(other, "ABC 연구소", title="ABC 연구소의 새 지사"), q, "ABC 연구소")
        assert not result or result["answer"] != "리 민"


def test_full_speaker_keeps_the_later_attributed_statement():
    text = "새봄 하늘 연구원은 회견을 열었다. 새봄 연구원은 “기회가 늘었다”고 설명했다."
    item = passage(text, "새봄 연구원", "새봄 하늘")
    q = "기회가 늘었다고 말한 사람의 이름은?"
    full = ask(item, q, "새봄 연구원")
    assert full["answer"] == "새봄 하늘" and full["quote"] == text
    assert ask(replace(item, alternatives=()), q, "새봄 연구원")["answer"] != "새봄 하늘"


def test_schedule_requires_one_consistent_ordinal_and_activity():
    text = "하늘, 나무 참가. ▲21일 나무 특강 ▲22일 하늘 특강 ▲23일 시상식"
    q = "둘째 날 특강을 맡은 단체는?"
    item = passage(text, "하늘")
    row = ask(item, q, "하늘")
    assert row["quote"] == "▲22일 하늘 특강"
    for bad in (text.replace("22일", "24일"), text + " ▲21일 시상식 ▲22일 하늘 특강"):
        assert ask(passage(bad, "하늘"), q, "하늘")["start"] == 0


@pytest.mark.parametrize(
    "q,body,answer",
    [
        ("다온 강에는 몇 개의 다리가 있는가?", "가람 강이 흐르며 다리 3개가 있다.", "3개"),
        ("온누리의 운영 체제 계열은?", "한글 계열은 비슷한 구조를 말한다.", "한글 계열"),
        ("하늘은 언제 건국했는가?", "1970년 입헌군주제 전환", "1970년"),
        ("하늘회사가 이름을 바꾼 해는?", "2002년 온누리로 이름을 바꾸었다.", "2002년"),
        ("출발지와 가람역까지의 거리는?", "차량으로 8분 거리이다.", "차량으로 8분 거리"),
        ("소설의 제목은?", "인기작이라는 별명을 얻었다.", "인기작"),
    ],
)
def test_subject_or_requested_measure_is_not_supported(q, body, answer):
    assert ask(passage(body, answer, title=answer), q, answer) is None


def test_policy_aim_includes_the_object_and_action():
    full = "기업들의 투자 확대"
    item = passage("기업들의 투자 확대를 장려하기 위해서다.", "투자", full)
    assert ask(item, "무엇을 촉진하려는 것인가?", "투자")["answer"] == full
    assert (
        ask(replace(item, alternatives=()), "무엇을 촉진하려는 것인가?", "투자")["answer"] == "투자"
    )


def test_abbreviated_method_keeps_the_original_expansion():
    value = "NLP(Natural Language Processing) 기술"
    item = passage(value + "을 활용했다.", value)
    assert (
        ask(item, "사용된 수단은 무엇인가?", value)["answer"] == "NLP(Natural Language Processing)"
    )
    other = value.replace("NLP", "ABC")
    assert (
        ask(passage(other + "을 활용했다.", other), "사용된 수단은 무엇인가?", other)["answer"]
        == other
    )


def test_term_in_office_keeps_the_number_and_unit():
    item = passage("임기는 4년간이다.", "4년", "4년간")
    assert ask(item, "위원 임기는?", "4년간")["answer"] == "4년"


def test_category_line_inside_a_real_passage_does_not_outvote_a_founding_record():
    top = passage("1901년 옛 이름으로 시작해 1931년에 이름을 바꿨다.", "1901년", title="가람연맹")
    label = passage(
        "회원 수는 80명이다.\n분류:1901년 설립", "1901년", title="가람연맹", key="other"
    )
    assert agreed_source("가람연맹 설립 연도는 언제인가?", [top, label]) is None


def test_origin_of_a_term_requires_matching_year_and_strong_named_actor():
    q = "가람데이란 용어를 처음 사용한 기업은 어디인가?"
    first = passage(
        "가람데이라는 용어는 2011년 처음으로 개발자 모임에서 사용했다.",
        "개발자 모임",
        title="가람데이",
    )
    text = "이 용어는 2011년 5월 1일 Example.org 웹사이트가 이 말을 쓰면서 시작되었다."
    second = passage(text, "Example.org", title="가람데이", key="two")
    assert term_origin(q, [first, second]) is second
    assert term_origin(q, [second]) is None
    for wrong in (
        text.replace("2011", "2010"),
        text.replace("시작되었다", "시작되었다는 추정이 있다"),
    ):
        assert (
            term_origin(q, [first, passage(wrong, "Example.org", title="가람데이", key="two")])
            is None
        )


@pytest.mark.parametrize(
    ("q", "text", "answer"),
    [
        ("가람국은 언제 패망했나요?", "서쪽의 이든국을 820년에 멸망시켰다.", "820년"),
        ("회장이 계획을 밝힌 해는?", "강호수 (1998-2002 재임)는 계획을 발표했다.", "1998-2002"),
        ("두 사람 중 먼저 도착한 사람은?", "도착한 사람은 이새벽과 정나루였다.", "이새벽과 정나루"),
        ("홍수 때문에 이주한 도시는?", "공장이 폐업하자 두 사람은 한솔시로 이주했다.", "한솔시"),
        (
            "이든 감독 이후 새 감독은 누구인가?",
            "새 감독 새봄과 시즌을 시작하고 감독을 이든으로 교체했다.",
            "새봄",
        ),
        ("태풍 가람으로 결항된 배는 몇 척인가?", "7척이 결항됐다.", "7척"),
        ("기술 개발을 위해 2년간 쓴 비용은?", "연구기간: 2년 3개월\n연구개발비: 2억 원", "2억 원"),
    ],
)
def test_statement_does_not_support_the_requested_event(q, text, answer):
    assert ask(passage(text, answer, title="태풍 누리"), q, answer) is None


@pytest.mark.parametrize(
    ("q", "text", "answer"),
    [
        ("가람국은 언제 패망했나요?", "가람국을 820년에 멸망시켰다.", "820년"),
        ("회장의 재임 기간은?", "강호수 (1998-2002 재임)는 계획을 발표했다.", "1998-2002"),
        (
            "두 사람 중 먼저 도착한 사람은?",
            "이새벽과 정나루가 공동으로 먼저 도착했다.",
            "이새벽과 정나루",
        ),
        ("홍수 때문에 이주한 도시는?", "홍수가 발생하자 두 사람은 한솔시로 이주했다.", "한솔시"),
        ("태풍 누리로 결항된 배는 몇 척인가?", "7척이 결항됐다.", "7척"),
        ("기술 개발을 위해 2년간 쓴 비용은?", "연구기간: 2년\n연구개발비: 2억 원", "2억 원"),
    ],
)
def test_event_checks_allow_matching_facts(q, text, answer):
    assert ask(passage(text, answer, title="태풍 누리"), q, answer)["answer"] == answer


def test_name_without_the_title_requires_the_name_at_the_same_location():
    z = passage("수상자인 송가람 기자는 행사에 참석했다.", "송가람", "송가람 기자")
    assert ask(z, "수상자의 이름은?", "송가람 기자")["answer"] == "송가람"
    assert ask(z, "수상자의 이름과 직함은?", "송가람 기자")["answer"] == "송가람 기자"


def test_duration_ends_at_its_unit_only_with_corroboration():
    z = passage("가람은 12개월간 활동했다.", "12개월간", "12개월")
    assert ask(z, "가람은 얼마 동안 활동했나?", "12개월간")["answer"] == "12개월"
    assert (
        ask(replace(z, alternatives=()), "가람은 얼마 동안 활동했나?", "12개월간")["answer"]
        == "12개월간"
    )


def test_use_a_numbered_episode_over_a_list_but_preserve_uncertainty():
    text = "호수, 다솜 등이 출연한다. 다솜은 2회에 출연할 예정이다."

    def check(text, q):
        item = passage(text, "다솜")
        seen = text.rindex("다솜")
        second = _cited_span(text, 0, "p", seen, seen + 2, 14)
        return record_evidence(q, replace(item, span=second), vars(item.span))["start"]

    q = "두 번째 순서로 출연하는 가수는?"
    assert check(text, q) == text.rindex("다솜")
    assert check(text, q.replace("두", "세")) == text.index("다솜")
    assert check(text, q.replace("출연하는", "출연한")) == text.index("다솜")
    assert check(text.replace("예정이다", "예정이 취소됐다"), q) == text.index("다솜")


def test_citation_includes_both_the_authority_and_the_final_decision():
    text = "인사권은 회장에게 있다. 회장은 후보 중 하나를 최종 선임한다."
    second = text.rindex("회장")
    item = passage(text, "회장")
    option = _cited_span(text, 0, "p", second, second + 2, 10)
    q = "선임 결정 권한을 가진 사람은?"
    got = ask(replace(item, alternatives=(option,)), q, "회장")
    assert got["start"] == second and got["quote"] == text
    assert ask(item, q, "회장")["start"] == text.index("회장")


def test_same_day_is_bound_to_the_event_and_not_the_reporting_date():
    text = "시는 지난 12일 협약을 체결했다고 13일 밝혔다. 이날 협약식에는 대표도 참석했다."
    item = passage(text, "12일", "이날")
    q = "대표가 협약식에 온 것은 언제인가?"
    got = ask(item, q, "이날")
    assert got["answer"] == "12일" and got["quote"] == text
    wrong = passage(text.replace("13일 밝혔다", "13일 논의했다"), "12일", "이날")
    assert ask(wrong, q, "이날")["answer"] != "12일"


def test_date_of_effect_is_distinct_from_a_compliance_deadline():
    text = (
        "시는 1년 내 허가를 받도록 하는 개정안을 3일 발표했다. 이 개정안은 내달 7일부터 시행된다."
    )
    item = passage(text, "1년", "내달 7일")
    q = "허가를 신청할 수 있게 되는 때는?"
    got = ask(item, q, "1년 내")
    assert got["answer"] == "내달 7일" and got["quote"] == text
    other = passage(text.replace("이 개정안은", "다른 법률은"), "1년", "내달 7일")
    assert ask(other, q, "1년 내")["answer"] != "내달 7일"


def test_issuing_body_requires_the_action_named_in_the_question():
    text = "도서협회에 따르면 판매가 늘었다. 사업자는 문화원으로부터 인증을 취득했다. 인증이란 이 제품의 생산과 판매가 가능하다는 의미다."
    q = "생산 및 판매 자격을 부여하는 기관은?"
    item = passage(text, "도서협회", "문화원")
    got = ask(item, q, "도서협회")
    assert got["answer"] == "문화원" and "판매가 가능" in got["quote"]
    for bad in (text.replace("인증이란", "계약이란"), text.replace("취득했다", "취득하지 못했다")):
        result = ask(passage(bad, "도서협회", "문화원"), q, "도서협회")
        assert not result or result["answer"] != "문화원"


def test_survey_count_requires_both_the_choice_and_the_stated_reason():
    text = "응답자들은 할인 상품을 추천했다. 가람이 12명의 선택을 받았다. 5% 안팎의 할인을 기대할 수 있다는 이유에서다."
    q = "5% 정도 할인되는 상품을 추천한 사람 수는?"
    z = passage(text, "12명")
    result = resolve(q, [z], prompt(q, [z])[1], "NONE")
    assert result["answer"] == "12명" and result["quote"] == text
    for bad in (
        text.replace("5%", "15%"),
        text.replace("가람이", "다른 7명과 달리 가람이"),
        text.replace("이유에서다", "의견도 있다"),
    ):
        assert linked_count(q, passage(bad, "12명")) is None


def test_named_lifetime_with_unknown_birth_is_a_single_contiguous_record():
    text = "강이든(별명은 단비(甘雨), ? ~ 1890년)은 작가이다. 1870년 고향을 떠났다."
    entry = passage(text, "1870년", title="강이든")
    companion = passage("1890년 사망 소식이 전해졌다.", "1890년", title="강이든", key="b")
    q = "강이든 사망일은 언제인가요?"
    row = vars(companion.span)
    got = named_death_record(q, row, [entry, companion])
    assert got and got[0] == entry and got[1]["quote"] == text.split(". ")[0] + "."
    assert got[1]["answer"] == text[got[1]["start"] : got[1]["end"]] == "1890년"
    for bad in (
        text.replace("강이든", "강단비"),
        text.replace("1890", "1891"),
        text.replace("작가이다", "작가로 추정된다"),
    ):
        wrong = passage(bad, "1870년", title="강이든")
        assert not named_death_record(q, row, [wrong, companion])
    assert not named_death_record(q.replace("사망", "출생"), row, [entry, companion])


def test_start_of_usage_must_be_explicitly_dated_and_unambiguous():
    first = passage("중세 시대에도 논의가 있었다.", "중세 시대", title="가람어")
    text = "가람어가 사용되기 시작한 때는 18세기 초부터이다."
    second = passage(text, "18세기 초", title="가람어", key="second")
    q = "가람어는 언제 시작되었는가?"
    assert dated_usage(q, [first, second]) == second
    other = passage(text.replace("18", "19"), "19세기 초", title="가람어", key="third")
    assert not dated_usage(q, [other, second])
    assert not dated_usage(q.replace("가람어", "누리어"), [second])
    assert not dated_usage(q, [replace(second, support=0)])


def test_short_form_needs_an_explicit_alias_before_extending_a_definition():
    text = "구름장치는 창문을 조절하는 장치를 뜻한다. 구름이라고도 부른다."
    answer = "창문을 조절하는 장치"
    q = "구름이란?"
    z = passage(text, answer, title="구름장치")
    got = ask(z, q, answer)
    assert got["answer"] == answer + "를 뜻한다" and got["quote"] == text
    z = passage(text.replace("구름이라고도", "하늘이라고도"), answer, title="구름장치")
    assert ask(z, q, answer)["answer"] == answer


def test_acquisition_year_cannot_stand_in_for_founding_year():
    text = (
        "가람인쇄는 동네 회사다. 가람인쇄는 1961년 설립됐다. 2002년 누리산업에 인수된 뒤 성장했다."
    )
    item = passage(text, "2002년", title="가람인쇄의 역사")
    q = "누리산업이 인수한 회사가 설립된 해는?"
    got = ask(item, q, "2002년")
    assert got["answer"] == "1961년"
    assert "가람인쇄는 1961년" in got["quote"] and "누리산업에 인수" in got["quote"]
    assert ask(item, "가람인쇄가 인수된 해는?", "2002년")["answer"] == "2002년"
    for other in (
        text.replace("1961", "2014"),
        text.replace("설립됐다", "출범을 검토했다"),
        text.replace("성장했다", "것이 아니라 독립했다"),
        text.replace("가람인쇄는 동네 회사다.", "다른기업은 1960년 창립했다."),
        text.replace("설립됐다", "설립됐다는 추정이 있다"),
    ):
        assert ask(passage(other, "2002년", title="가람인쇄의 역사"), q, "2002년") is None
    assert ask(replace(item, support=0), q, "2002년") is None


def test_confirm_the_same_winner_in_the_outcome_when_multiple_trophies_are_named():
    title = "가람 대회"
    question = title + " 우승팀은 누구인가?"
    first = "지역 우승팀 새벽과 북부 우승팀 소리가 경기를 치렀고 새벽이 우승을 차지했다."
    last = " 이로써 새벽은 세 번째 우승을 차지했다."
    text = first + last

    def result(article):
        row = passage(article, "새벽", title=title)
        candidate = _cited_span(article, 0, "p", first.rindex("새벽"), first.rindex("새벽") + 2, 13)
        return record_evidence(question, replace(row, span=candidate), vars(candidate))

    got = result(text)
    assert got["answer"] == text[got["start"] : got["end"]] == "새벽"
    assert got["quote"] == text and got["start"] == text.rindex("새벽")
    for end in (
        last.replace("새벽", "소리"),
        last.replace("세 번째", "다른 대회"),
        last.replace("세 번째", "2023년"),
        " 대회가 무효가 됐다." + last,
    ):
        assert result(first + end)["quote"] == first


def test_historical_result_requires_the_current_year_in_the_passage_itself():
    from app.modules.core.agent.extractive_reader import _quantity_conflict

    title = "2022년 가람 대회"
    q = title + " 우승팀은 누구인가?"
    header = title + "는 3월에 열렸다. "
    first = "지역 우승팀 새벽과 북부 우승팀 소리가 경기를 치렀고 새벽이 우승을 차지했다."
    last = " 이로써 새벽은 2010년 이후 첫 우승을 차지했다."
    for prefix in (header, "2020년 가람 대회가 열렸다. ", "", header + "결과는 무효다. "):
        text = prefix + first + last
        row = passage(text, "새벽", title=title)
        i = len(prefix) + first.rindex("새벽")
        span = _cited_span(text, 0, "p", i, i + 2, 13)
        result = record_evidence(q, replace(row, span=span), vars(span))
        assert not _quantity_conflict(q, result["quote"])
        assert result["quote"] == text[result["quote_start"] : result["quote_end"]]
        if prefix == header:
            assert result["quote"] == text and result["start"] == text.rindex("새벽")
        else:
            assert result["quote"] == first and result["start"] == i


def test_survey_count_and_numeric_premise_share_the_same_quote_for_agreement():
    q = "5% 정도 할인되는 상품을 추천한 사람 수는?"
    text = "응답자들은 할인 상품을 추천했다. 누리 상품이 12명(40%)의 선택을 받았다. 5% 안팎의 할인을 기대할 수 있다는 이유에서다."
    item = passage(text, "12명")
    for literal in ("[2] 12명", "NONE"):
        result = resolve(q, [item], prompt(q, [item])[1], literal)
        assert result["answer"] == "12명" and result["quote"] == text
    different = passage(text.replace("5%", "7%"), "12명")
    assert "7%" not in ask(different, q, "12명")["quote"]
