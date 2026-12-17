"""Verify both metric gates, including errors and the boundary between requests 60 and 61."""

import json
from copy import deepcopy

import pytest

from scripts import rag_chat_latency as gate
from scripts.rag_growth_tydi_ko import encode, sha


def sample(n):
    span = {"text": "가", "start": 0, "end": 1}
    docs = [{"id": "a", "content": "가나"}, {"id": "b", "content": "다라"}]
    labels, rows = [], []
    for i in range(n):
        positive = i % 2 == 0
        labels.append({
            "id": str(i), "answerable": positive,
            "answers": ["가"] if positive else [], "spans": [span] if positive else [],
            "source_id": "a" if positive else None,
        })
        row = {
            "id": str(i), "latency_ms": 5000, "status": "abstained",
            "retrieved": ["a", "b"], "tool_retrieved": ["a", "b"],
        }
        if positive:
            row.update(status="answered", source_id="a", start=0, end=1, quote_start=0,
                       quote_end=2, answer="가", quote="가나")
        rows.append(row)
    panel = {"corpus": docs, "questions": [{"id": x["id"]} for x in labels], "labels": labels}
    old = {
        "panel_sha256": sha(encode(panel)), "n": n, "answerable": n // 2,
        "unanswerable": n // 2, "grounded": n // 2, "abstained": n // 2, "errors": 0,
        "ranking_sha256": gate._digest([r["tool_retrieved"] for r in rows]),
        "responses_sha256": gate._digest([{k: v for k, v in r.items() if k != "latency_ms"} for r in rows]),
    }
    return panel, rows, old


def test_gate_compares_unrounded_combined_median_and_keeps_all_errors(monkeypatch, tmp_path):
    baseline = {}
    for ds, size in (("klue", 80), ("tydi", 40)):
        panel, rows, baseline[ds] = sample(size)
        for part, data in panel.items():
            (tmp_path / f"{ds}.{part}.json").write_bytes(encode(data))
        for row in rows:
            row["latency_ms"] = 5000 if ds == "klue" else 6000
        (tmp_path / f"{ds}.json").write_bytes(encode(rows))
    path = tmp_path / "baseline.json"
    path.write_bytes(encode(baseline))
    monkeypatch.setattr(gate, "BASELINE", path)
    first = gate.report(tmp_path, tmp_path)
    assert first["passed"] and first["pooled"]["within_5s"] == 80
    assert first["tydi"]["identical_responses"] and not first["release_eligible"]
    path = tmp_path / "klue.json"
    cases = json.loads(path.read_bytes())
    for row in cases[:20]:
        row["latency_ms"] = 5000.0001
    path.write_bytes(encode(cases))
    second = gate.report(tmp_path, tmp_path)
    assert not second["passed"] and second["pooled"]["median_ms"] == 5000
    assert second["pooled"]["within_5s"] == 60
    cases[1].update(status="error", retrieved=[], latency_ms=20)
    path.write_bytes(encode(cases))
    last = gate.report(tmp_path, tmp_path)
    assert last["pooled"]["median_within_5s"] and not last["passed"]
    assert last["klue"]["abstained"] == 39 and last["klue"]["errors"] == 1
    assert last["klue"]["n"] == 80 and last["pooled"]["n"] == 120


def test_faster_run_cannot_change_questions_evidence_or_retrieval():
    panel, rows, old = sample(2)
    for bad in (rows[:1], rows[::-1]):
        with pytest.raises(ValueError, match="questions"):
            gate.check_panel(panel, bad, old)
    for key in ("retrieved", "tool_retrieved"):
        changed = deepcopy(rows)
        changed[0][key].reverse()
        with pytest.raises(ValueError):
            gate.check_panel(panel, changed, old)
    rows[0]["quote"] = "다라"
    with pytest.raises(ValueError, match="offsets"):
        gate.check_panel(panel, rows, old)
    panel["corpus"][0]["content"] = "다라"
    with pytest.raises(ValueError, match="Panel"):
        gate.check_panel(panel, rows, old)


def test_missing_one_answer_cannot_be_offset_by_many_abstentions():
    panel, rows, old = sample(4)
    rows[0] = {**rows[1], "id": "0", "latency_ms": 10}
    result = gate.check_panel(panel, rows, old)
    assert result["grounded"] == 1 and not result["quality_preserved"]
    assert not result["identical_responses"]
