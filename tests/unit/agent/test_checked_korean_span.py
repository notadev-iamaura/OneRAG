from unittest.mock import Mock

import pytest

from app.modules.core.agent import extractive_reader as reader
from app.modules.core.generation.korean_span_reader import _cited_span


def profile(**changes):
    values = {
        "implementation": "ko_encoder",
        "model_dir": "/reader",
        "sufficiency_model_dir": "/verifier",
        "evidence_policy": "checked_korean_span",
    }
    return reader.ExtractiveReaderConfig(**{**values, **changes})


@pytest.mark.parametrize(
    "options",
    [
        {"implementation": "en_encoder"},
        {"sufficiency_model_dir": ""},
        {"rescue_span_threshold": float("nan")},
        {"rescue_span_threshold": -1.0},
    ],
)
def test_checked_profile_requires_local_korean_verifier(options):
    with pytest.raises(ValueError):
        profile(**options)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("연회비의 10퍼센트를 넘는 경품을 신고하면?", "50만원"),
        ("연회비의 5%를 넘는 경품을 신고하면?", None),
        ("경품을 신고하면?", "50만원"),
    ],
)
async def test_constraint_must_not_conflict_with_citation(monkeypatch, question, expected):
    text = "연회비의 10%를 넘는 경품을 신고하면 50만원을 준다."
    qa, support = Mock(), Mock()
    start = text.index("50만원")
    qa.predict_span.return_value = _cited_span(text, 0, "S2", start, start + 4, 12)
    support.scores.return_value = [1, 3]
    monkeypatch.setattr(reader, "_load_reader", lambda *args: qa)
    monkeypatch.setattr(reader, "_load_sufficiency", lambda *args: support)
    evidence = {"S1": ({"title": "첫째"}, "보상금 공지"), "S2": ({"title": "둘째"}, text)}
    result = await reader.extract_from_sources(profile(), None, question, evidence)
    assert (result[0] if result else None) == expected
    if result:
        assert result[1]["answer_start"] == start and result[1]["title"] == "둘째"
    assert support.scores.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("margin", "full", "local", "ok"),
    [
        (-5, 4, None, False),
        (0, 1, None, False),
        (6, 4, None, True),
        (4, -1, None, False),
        (6, -1, 0.7, False),
        (12, -1, 2, True),
    ],
)
async def test_weak_span_and_late_evidence(monkeypatch, margin, full, local, ok):
    body = "앞쪽 설명. " * 120 + "행사 장소는 전주다."
    pos = body.index("전주")
    qa, support = Mock(), Mock()
    qa.predict_span.return_value = _cited_span(body, 0, "S1", pos, pos + 2, margin)
    support.scores.side_effect = [[full], [local]]
    monkeypatch.setattr(reader, "_load_reader", lambda *args: qa)
    monkeypatch.setattr(reader, "_load_sufficiency", lambda *args: support)
    evidence = {"S1": ({"title": "공지"}, body)}
    result = await reader.extract_from_sources(profile(), None, "행사 장소는?", evidence)
    assert bool(result) == ok
    assert support.scores.call_count == 1 + (local is not None)
    if local is not None:
        fragment = support.scores.call_args.args[1][0]["content"]
        assert "전주" in fragment and len(fragment) < len(body)
    if ok:
        assert result[0] == "전주"
        assert result[1]["answer_start"] == pos
        assert result[1]["cited_sentences"] == ["행사 장소는 전주다."]


@pytest.mark.asyncio
async def test_invalid_verifier_output_is_an_error_not_a_refusal(monkeypatch):
    support = Mock()
    support.scores.return_value = [float("nan")]
    monkeypatch.setattr(reader, "_load_sufficiency", lambda *args: support)
    with pytest.raises(ValueError, match="score"):
        await reader.extract_from_sources(
            profile(), None, "장소?", {"S1": ({"title": "공지"}, "내용")}
        )
