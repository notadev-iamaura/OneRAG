"""Check what the quoted mention can support, with synthetic passages only."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.modules.core.agent import extractive_reader as agent
from app.modules.core.generation.korean_joint_reader import Reading, prompt, read, rerank, resolve
from app.modules.core.generation.korean_source_focus import statement_scope
from app.modules.core.generation.korean_span_reader import _cited_span


def passage(body, answer, option=None, key="a", *, score=18):
    def span(name, value):
        i = body.index(name)
        return _cited_span(body, 0, key, i, i + len(name), value)

    return Reading(
        {"title": "햇결", "content": body, "id": key},
        span(answer, score),
        5,
        (span(option, score - 1),) if option else (),
    )


def selected(question, item, answer):
    return resolve(question, [item], prompt(question, [item])[1], "[1] " + answer)


@pytest.mark.asyncio
async def test_narrative_precedes_tags_and_tags_alone_require_a_classification_question():
    q = "햇결은 언제 설립했나요?"
    tags = passage("분류:1999년 설립\n\n[[Category:Arts]]", "1999년", score=24)
    prose = passage("햇결은 1999년에 설립했다.", "1999년", key="b")
    assert rerank(q, [tags, prose]) == [prose]
    assert rerank(q, [tags]) == []
    assert rerank("햇결의 분류는?", [tags]) == [tags]
    model = AsyncMock()
    assert await read(model, q, [tags]) is None
    model.generate_text.assert_not_called()
    mixed = passage("분류:1999년 설립\n\n경기에 참가했다.", "1999년")
    assert selected(q, mixed, "1999년") is None


def test_article_cascade_can_search_beyond_only_labels(monkeypatch):
    tags = [passage("분류:공공 시설", "공공 시설", key=k) for k in "abcd"]
    grant = passage("햇결은 창작 보조금을 지급한다.", "창작 보조금", key="e")
    q = "햇결은 무엇을 지원하나?"
    items = tags + [grant]
    monkeypatch.setattr(
        agent, "_joint_readings", lambda p, q, docs, **kw: [x for x in items if x.document in docs]
    )
    assert agent._article_readings(None, q, [x.document for x in items]) == [grant]
    items[-1] = passage("분류:창작 단체", "창작 단체", key="e")
    assert rerank(q, agent._article_readings(None, q, [x.document for x in items])) == []


@pytest.mark.parametrize(
    ("q", "body", "name"),
    [
        ("햇결의 학명은?", "‘산들’이라는 속명은 서식지에서 유래했다.", "산들"),
        ("작가의 본명은?", "이 작가의 필명은 바람빛이며 본명은 김서현이다.", "바람빛"),
        ("회사의 법인명은?", "‘새솔’이라는 브랜드명을 알렸다.", "새솔"),
    ],
)
def test_explicit_other_name_does_not_prove_an_identity(q, body, name):
    assert selected(q, passage(body, name), name) is None


@pytest.mark.parametrize(
    ("q", "body", "name"),
    [
        ("이 식물의 학명은?", "학명은 Luma clara이고 별명은 샛별이다.", "Luma clara"),
        ("햇결속의 학명은?", "‘산들’이라는 속명은 서식지에서 유래했다.", "산들"),
        ("작가의 본명은?", "이 작가의 필명은 바람빛이며 본명은 김서현이다.", "김서현"),
        ("회사의 브랜드명은?", "‘새솔’이라는 브랜드명을 알렸다.", "새솔"),
    ],
)
def test_explicit_name_is_scoped_to_the_selected_mention(q, body, name):
    assert selected(q, passage(body, name), name)["answer"] == name


def test_intake_and_announcement_years_are_distinct():
    item = passage("햇결대는 12기 입학생을 모집하는 2024학년도 입시 방안을 공개했다.", "12기")
    assert (
        selected("2024년도 햇결대 입시 합격자는 몇 기 입학생인가?", item, "12기")["answer"]
        == "12기"
    )
    for q in (
        "2023년도 입시 합격자는 몇 기 입학생인가?",
        "2024년 발표한 입시 합격자는 몇 기인가?",
        "2024년도 입시의 전년도 입학생은 몇 기인가?",
    ):
        assert selected(q, item, "12기") is None
    for line in (
        "2023학년도 및 2024학년도 입시에서 12기 신입생을 모집했다.",
        "2023년 9월에 2024학년도 입시에서 12기 신입생을 모집한다고 밝혔다.",
    ):
        assert (
            selected("2024년도 입시에서 몇 기를 모집했나?", passage(line, "12기"), "12기") is None
        )


def test_city_requires_a_regional_series_and_an_independent_boundary():
    q = "햇결이 처음 개소한 도시는?"
    sentence = "지역별 거점은 전주센터 개소를 시작으로 영주센터까지 확대됐다."
    item = passage(sentence, "전주", "전주센터")
    row = selected(q, item, "전주센터")
    assert row["answer"] == sentence[row["start"] : row["end"]] == "전주"
    for line, option in (
        ("지역별 대표로 전주센터가 뽑혔다.", "전주센터"),
        ("지역별 활동은 전주센터가 맡고 전주센터가 비용도 댔다.", "전주센터"),
        (sentence, None),
        ("전주센터를 개소하고 영주센터를 열었다.", "전주센터"),
    ):
        entry = passage(line, "전주", option)
        full = vars(passage(line, "전주센터").span)
        assert statement_scope(q, entry, full) == full
    assert selected("처음 개소한 센터는?", item, "전주센터")["answer"] == "전주센터"


def test_yearly_amount_preserves_scale_currency_and_modality():
    q = "올해 한 해의 발행액은 얼마인가?"
    line = "발행액은 연간 75억 달러로 전망된다."
    item = passage(line, "75억 달러", "연간 75억 달러")
    row = selected(q, item, "연간 75억 달러")
    assert row["answer"] == line[row["start"] : row["end"]] == "75억 달러"
    assert row["quote"] == line
    original = vars(item.alternatives[0])
    for other in (
        "발행액은 얼마인가?",
        "올해와 내년의 발행액은 얼마인가?",
        "올해 반기 발행액은 얼마인가?",
    ):
        assert statement_scope(other, item, original) == original
    estimate = passage("발행액은 연간 약 75억 달러다.", "75억 달러", "연간 약 75억 달러")
    modal = vars(estimate.alternatives[0])
    assert statement_scope(q, estimate, modal) == modal


def test_business_location_needs_one_confirmed_road_address_in_the_same_quote():
    q = "햇결의 본사는 어디에 있나요?"
    short = "푸른시 다솔구"
    full = short + " 가온길 12-3"
    line = f"본사는 {full} (햇결빌딩)에 있다."
    item = passage(line, short, full)
    row = selected(q, item, short)
    assert row["answer"] == line[row["start"] : row["end"]] == full
    for other in (
        "햇결의 본사는 어느 도시에 있나요?",
        "이전할 본사는 어디인가요?",
        "대표의 자택은 어디인가요?",
    ):
        assert selected(other, item, short)["answer"] == short
    for entry in (
        replace(item, alternatives=()),
        replace(item, support=0),
        passage(f"대표의 집은 {full}에 있다.", short, full),
        passage(f"본사는 {full}이 아니라 다른 곳이다.", short, full),
        passage(f"본사는 {full}에 입주할 예정이다.", short, full),
        passage(f"본사는 {full}9에 있다.", short, full),
    ):
        assert statement_scope(q, entry, vars(entry.span))["answer"] == short
