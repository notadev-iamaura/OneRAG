"""Metric and privacy gates for reusing a previously observed evaluation panel."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from scripts.rag_chat_regression import compare, report

DOCS = [{"id": "private-id", "content": "용량은 30 kg"}]
LABELS = [
    {
        "id": "p", "answerable": True, "answers": ["30 kg"], "source_id": "private-id",
        "spans": [{"start": 4, "end": 9}],
    },
    {"id": "n", "answerable": False, "answers": [], "source_id": None, "spans": []},
]
SEARCH = {"retrieved": ["private-id"], "tool_retrieved": ["private-id"]}
CORRECT = [
    {
        **SEARCH, "id": "p", "status": "answered", "latency_ms": 4000,
        "answer": "30 kg", "quote": "용량은 30 kg", "source_id": "private-id",
        "start": 4, "end": 9, "quote_start": 0, "quote_end": 9,
    },
    {**SEARCH, "id": "n", "status": "abstained", "latency_ms": 6000},
]


def test_no_hidden_regressions_or_rounding_into_target():
    old = deepcopy(CORRECT)
    old[1].update(status="error")
    new = deepcopy(CORRECT)
    new[0].update(status="error", latency_ms=4000.0002)
    result = compare(old, new, LABELS, DOCS)
    assert result["gains"] == result["regressions"] == 1
    assert result["after"]["errors"] == 1 and result["after"]["n"] == 2
    assert result["before"]["median_within_5s"] and not result["after"]["median_within_5s"]
    assert result["after"]["grounded"] == 0 and result["after"]["abstained"] == 1


@pytest.mark.parametrize("invalid", [
    {"start": 1}, {"latency_ms": float("nan")}, {"latency_ms": True},
    {"tool_retrieved": ["private-id", "private-id"]}, {"retrieved": []},
])
def test_reject_bad_receipts(invalid):
    rows = deepcopy(CORRECT)
    rows[0].update(invalid)
    with pytest.raises(ValueError):
        compare(CORRECT, rows, LABELS, DOCS)


def test_same_documents_in_different_order_are_not_comparable():
    extra = {"id": "d2", "content": "추가 문서"}
    left = deepcopy(CORRECT)
    right = deepcopy(CORRECT)
    left[0]["tool_retrieved"] = ["d2", "private-id"]
    right[0]["tool_retrieved"] = ["private-id", "d2"]
    with pytest.raises(ValueError, match="order"):
        compare(left, right, LABELS, [*DOCS, extra])


def test_report_pools_durations_without_publishing_inputs(tmp_path: Path):
    for dataset, rows in [("klue", CORRECT), ("tydi", CORRECT[:1])]:
        for key, value in (("labels.", LABELS[:len(rows)]), ("corpus.", DOCS), ("", rows)):
            (tmp_path / f"{dataset}.{key}json").write_text(json.dumps(value))
    data = report(tmp_path, tmp_path, tmp_path)
    assert data["pooled"]["after"]["median_ms"] == 4000
    assert data["independent"] is data["release_eligible"] is False
    text = json.dumps(data, ensure_ascii=False)
    assert "private-id" not in text and "30 kg" not in text
