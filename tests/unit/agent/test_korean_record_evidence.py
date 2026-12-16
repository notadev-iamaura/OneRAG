"""Validate Korean role, event and schedule choices against full source offsets."""

from dataclasses import replace

import pytest

from app.modules.core.generation.korean_joint_reader import Reading, prompt, resolve
from app.modules.core.generation.korean_record_evidence import term_origin
from app.modules.core.generation.korean_source_focus import agreed_source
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
