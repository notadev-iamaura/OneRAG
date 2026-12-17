"""Only expand a weak article shortlist when a later, directly relevant result is reliable."""

from dataclasses import replace
from unittest.mock import Mock

import pytest

from app.modules.core.agent import extractive_reader as agent
from app.modules.core.generation.korean_joint_reader import Reading, prompt, rerank, resolve
from app.modules.core.generation.korean_question_constraints import partial_relief
from app.modules.core.generation.korean_span_reader import _cited_span
from scripts.rag_chat_model_comparison import profiles


def passage(body, answer, key="a", *, title="지역 소식", score=15, support=5):
    doc = {"id": key, "title": title, "content": body}
    a = body.index(answer)
    return Reading(doc, _cited_span(body, 0, key, a, a + len(answer), score), support)


def option(item, text):
    return replace(
        item, alternatives=(passage(item.document["content"], text, item.document["id"]).span,)
    )


def resolve_one(item, question, answer):
    return resolve(question, [item], prompt(question, [item])[1], "[1] " + answer)


@pytest.mark.parametrize("kind", ["klue", "tydi"])
def test_article_expansion_is_opt_in_and_keeps_the_original_control(kind, tmp_path):
    prior, default = profiles(kind, tmp_path, tmp_path, "cpu")
    baseline, extended = profiles(kind, tmp_path, tmp_path, "cpu", expand_articles=True)
    assert prior == baseline
    assert not agent.ExtractiveReaderConfig(**default).expand_articles
    profile = agent.ExtractiveReaderConfig(**extended)
    assert profile.top_k == 8
    assert profile.expand_articles == (kind == "klue")
    with pytest.raises(ValueError, match="Article expansion"):
        replace(profile, top_k=4, expand_articles=True)
    with pytest.raises(ValueError, match="Article expansion"):
        agent.ExtractiveReaderConfig(**baseline, expand_articles=True)


@pytest.mark.parametrize(
    ("first", "candidate", "expected", "calls"),
    [
        ((8, 5), (21, 6), "a", 1),
        ((4, 5), (21, 6), "e", 2),
        ((11, 0), (21, 6), "e", 2),
        ((4, 3), (22, 3), "a", 2),
        ((4, 3), (6, 7), "a", 2),
    ],
)
def test_expansion_keeps_a_strong_first_result_and_checks_both_later_margins(
    first, candidate, expected, calls, monkeypatch, tmp_path
):
    profile = agent.ExtractiveReaderConfig(
        **profiles("klue", tmp_path, tmp_path, "cpu", expand_articles=True)[1]
    )
    items = [
        passage("전시회는 옛터에서 열린다.", "옛터", key, score=-7, support=-5)
        for key in "abcdefgh"
    ]
    items[0] = passage("전시회는 서울에서 열린다.", "서울", "a", score=first[0], support=first[1])
    items[4] = passage(
        "전시회는 광주에서 열린다.", "광주", "e", score=candidate[0], support=candidate[1]
    )

    def batch(_, q, docs, *, challenger=False):
        assert challenger == (docs[0]["id"] == "e")
        return [item for item in items if item.document in docs]

    helper = Mock(side_effect=batch)
    monkeypatch.setattr(agent, "_joint_readings", helper)
    docs = [x.document for x in items]
    selected = agent._article_readings(profile, "전시회 개최지는?", docs)
    assert selected[0].document["id"] == expected
    assert helper.call_count == calls
    assert helper.call_args_list[0].args[2] == docs[:4]
    if calls == 2:
        assert helper.call_args_list[1].args[2] == docs[4:]
    if expected == "e":
        assert len(selected) == 1 and selected[0].span.source_id == "e"


@pytest.mark.parametrize(
    ("question", "literal", "expected"),
    [
        ("접수는 언제 끝나나요?", "6월 18일까지", "6월 18일"),
        ("접수는 언제 시작하나요?", "6월 12일부터", "6월 12일"),
        (
            "접수는 언제 시작해서 언제 끝나나요?",
            "6월 12일부터 6월 18일까지",
            "6월 12일부터 6월 18일까지",
        ),
        ("접수 기간은 언제까지인가요?", "6월 12일부터 6월 18일까지", "6월 12일부터 6월 18일까지"),
    ],
)
def test_date_endpoint_preserves_the_complete_source_interval(question, literal, expected):
    body = "접수를 6월 12일부터 6월 18일까지 진행한다."
    item = option(passage(body, "6월 12일부터 6월 18일까지"), expected)
    row = resolve_one(item, question, literal)
    assert row["answer"] == expected == body[row["start"] : row["end"]]
    assert body == row["quote"]


def test_endpoint_selection_does_not_guess_an_unconfirmed_or_competing_date():
    q = "접수는 언제 끝났나?"
    literal = "6월 18일까지"
    item = passage("접수는 6월 12일부터 6월 18일까지 진행됐다.", "6월 12일")
    assert resolve_one(item, q, literal)["answer"] == literal
    span = option(
        passage("6월 12일부터 6월 18일까지, 7월 2일부터 7월 4일까지 신청했다.", "6월 12일"),
        "6월 18일",
    )
    assert resolve_one(span, q, literal)["answer"] == literal


def test_date_associated_name_does_not_answer_a_place_question():
    a = passage("이 예술은 한가람 당시부터 전해 왔다.", "한가람")
    b = passage("이 예술은 남부에서 발생했다.", "남부", "b")
    q = "이 예술의 발생지는 어디인가?"
    assert rerank(q, [a, b]) == [b]
    assert resolve_one(a, q, "한가람") is None
    assert resolve_one(a, "이 예술은 누구 때부터 전해졌나?", "한가람")["answer"] == "한가람"


def test_named_profession_requires_the_subject_in_the_title_or_body():
    q = "한유진 변호사가 졸업한 대학이 있는 나라는?"
    top = passage("그 대학은 일본에 있다.", "일본")
    assert resolve_one(top, q, "일본") is None
    named = passage("한유진 변호사가 졸업한 대학은 일본에 있다.", "일본")
    assert resolve_one(named, q, "일본")["answer"] == "일본"


def test_the_other_group_gets_a_full_exemption():
    quote = "북부권은 40%, 북부권 이외 지역은 100% 지원하는 사업이다."
    q = "북부권의 교육비를 전액 지원하는 사업은?"
    assert partial_relief(q, quote)
    assert not partial_relief(q.replace("전액", "일부"), quote)
    assert not partial_relief(q.replace("북부권의", "북부권 이외 지역의"), quote)
    assert not partial_relief(q, quote.replace("40%", "100%"))


def test_frequency_is_preserved_for_a_causal_statement():
    body = "원인은 주로 부품 노후화이다."
    item = option(passage(body, "부품 노후화"), "주로 부품 노후화")
    row = resolve_one(item, "고장이 발생한 이유는?", "부품 노후화")
    assert row["answer"] == "주로 부품 노후화"
    assert row["answer"] == body[row["start"] : row["end"]]
    assert resolve_one(item, "보고서의 항목은?", "부품 노후화")["answer"] == "부품 노후화"


def test_repeated_rate_period_is_removed_only_when_the_request_names_it():
    body = "기본 수수료는 연 0.35%로 정했다."
    item = option(passage(body, "연 0.35%"), "0.35%")
    row = resolve_one(item, "연 수수료 하한선은?", "연 0.35%")
    assert row["answer"] == "0.35%" == body[row["start"] : row["end"]]
    assert row["quote"] == body
    assert resolve_one(item, "수수료 하한선은?", "연 0.35%")["answer"] == "연 0.35%"


@pytest.mark.parametrize(
    "other,accept",
    [
        ("기준율은 6월 말 연 2.5%로 낮아졌다.", True),
        ("기준율은 작년 6월 말 연 2.5%로 낮아졌다.", False),
        ("기준율은 7월 말 연 2.5%로 낮아졌다.", False),
        ("기준율은 6월 초 연 2.5%로 낮아졌다.", False),
        ("기준율은 6월 말 연 2.5%로 전망된다.", False),
        ("기준율은 6월 말 연 12.5%로 낮아졌다.", False),
        ("별도 비율은 6월 말 연 2.5%로 낮아졌다.", False),
        ("기준율은 6월 말 연 2.5%였다. 전년에도 2.5%였다.", False),
        ("기준율은 6월 말 연 2.5%였다. " + "그 사이 내용. " * 80, True),
    ],
)
def test_two_rates_need_a_matching_measure_and_observation_date(other, accept):
    q = "기준율이 연 2.5%일 당시 자립률은 몇 %인가?"
    body = "올 6월 말 기준 자립률은 평균 33.5%였다. " + other
    row = resolve_one(passage(body, "33.5%"), q, "33.5%")
    assert row["quote"] == body[row["quote_start"] : row["quote_end"]]
    assert row["answer"] == body[row["start"] : row["end"]] == "33.5%"
    assert agent._quantity_conflict(q, row["quote"]) is not accept
    if accept:
        assert "기준율" in row["quote"] and "그 사이 내용" not in row["quote"]


def test_two_rates_cannot_be_combined_across_unbounded_or_contradictory_contexts():
    q = "기준율이 연 2.5%일 당시 자립률은 몇 %인가?"
    for bridge in ("다른 내용. " * 96, "해당 관측치는 정정됐다. "):
        body = "올 6월 말 기준 자립률은 평균 33.5%였다. " + bridge + "기준율은 6월 말 연 2.5%였다."
        row = resolve_one(passage(body, "33.5%"), q, "33.5%")
        assert agent._quantity_conflict(q, row["quote"])
