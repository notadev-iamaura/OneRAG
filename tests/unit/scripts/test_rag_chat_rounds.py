"""Verify the frozen replay protocol separately from experimental model implementations."""

import json
from copy import deepcopy

import pytest

from scripts import rag_chat_benchmark as bench
from scripts import rag_chat_panels as panels
from scripts import rag_growth_tydi_ko as td
from scripts.rag_chat_benchmark import passes
from scripts.rag_growth_tydi_ko_transfer_panels import qid


def test_no_rounding_or_trade_offs():
    summary = {
        "statuses": {"error": 1},
        "answerable": {"correct": 16, "n": 20},
        "unanswerable": {"correct": 32, "n": 40},
    }
    report = {"baseline": summary, "candidate": deepcopy(summary)}
    assert passes(report)
    report["candidate"]["statuses"]["error"] = 2
    assert not passes(report)
    report["candidate"]["statuses"]["error"] = 0
    report["candidate"]["unanswerable"].update(correct=31, n=39)
    assert not passes(report)
    for s in report.values():
        s["unanswerable"].update(correct=7999, n=10000)
    assert not passes(report)
    report["baseline"]["unanswerable"]["correct"] = 9000
    report["candidate"]["unanswerable"]["correct"] = 8500
    assert not passes(report)


def test_official_single_annotation_cannot_enter_consensus_validation():
    body = "초대장\n개최지는 순천이다."
    start = len("초대장\n개최지는 ".encode())
    row = {
        "document_plaintext": body,
        "document_title": "초대장",
        "question_text": "개최 장소는?",
        "passage_answer_candidates": {
            "plaintext_start_byte": [0],
            "plaintext_end_byte": [len(body.encode())],
        },
        "annotations": {
            "passage_answer_candidate_index": [0],
            "minimal_answers_start_byte": [start],
            "minimal_answers_end_byte": [start + len("순천".encode())],
            "yes_no_answer": ["NONE"],
        },
    }
    spec = {"questions": [qid(row)], "documents": [td.fingerprint(body)]}
    with pytest.raises(ValueError, match="Disputed"):
        panels._tydi([row], spec)
    panel = panels._tydi([row], spec, single_annotation=True)
    assert panel["labels"][0]["answers"] == ["순천"]
    assert panel["labels"][0]["spans"][0]["start"] == body.index("순천")
    row["annotations"] = {k: v * 3 for k, v in row["annotations"].items()}
    assert panels._tydi([row], spec) == panel
    with pytest.raises(ValueError, match="Disputed"):
        panels._tydi([row], spec, single_annotation=True)


def test_manifest_must_match_before_loading_data(monkeypatch, tmp_path):
    assert td.sha(panels.MODEL_LOCK.read_bytes()) == panels.MODEL_LOCK_SHA
    monkeypatch.setattr(panels, "MODEL_LOCK_SHA", "f" * 64)
    with pytest.raises(ValueError, match="reservation"):
        panels.rebuild_round("round-1", "klue", tmp_path / "never-read")


@pytest.mark.parametrize("changed", ["corpus", "questions", "labels"])
def test_prepared_inputs_require_the_entire_reserved_panel(monkeypatch, tmp_path, changed):
    panel = {key: [{"id": "first"}, {"id": "second"}] for key in ("corpus", "questions", "labels")}
    spec = {"fingerprint": td.sha(td.encode(panel))}
    lock = tmp_path / "lock.json"
    lock.write_bytes(td.encode({"panels": {"round-1": {"klue": spec}}}))
    monkeypatch.setattr(panels, "MODEL_LOCK", lock)
    monkeypatch.setattr(panels, "MODEL_LOCK_SHA", td.sha(lock.read_bytes()))
    for key, value in panel.items():
        (tmp_path / f"klue.{key}.json").write_bytes(td.encode(value))
    assert panels.rebuild_round("round-1", "klue", None, prepared_dir=tmp_path) == panel
    with pytest.raises(ValueError, match="exactly one"):
        panels.rebuild_round("round-1", "klue", tmp_path / "file", prepared_dir=tmp_path)
    (tmp_path / f"klue.{changed}.json").write_bytes(td.encode(panel[changed][::-1]))
    with pytest.raises(ValueError, match="panel has changed"):
        panels.rebuild_round("round-1", "klue", None, prepared_dir=tmp_path)


def test_later_reservation_is_disjoint_and_cannot_supply_klue():
    assert panels.reservation_sha("round-3") == panels.MODEL_LOCK_SHA
    assert td.sha(panels.TYDI_RESERVE.read_bytes()) == panels.reservation_sha("round-4")
    extension = panels._round_spec("round-4", "tydi")
    assert len(set(extension["questions"])) == 40
    assert len(set(extension["documents"])) == 80
    assert extension["documents_count"] == 2885
    assert extension["shard"] == 5
    for previous in json.loads(panels.MODEL_LOCK.read_bytes())["panels"].values():
        for key in ("questions", "documents"):
            assert set(extension[key]).isdisjoint(previous["tydi"][key])
    with pytest.raises(ValueError, match="No independent panel"):
        panels._round_spec("round-4", "klue")


def test_reservation_extension_verifies_parent_and_artifact(monkeypatch, tmp_path):
    file = tmp_path / "reserve.json"
    file.write_bytes(td.encode({"parent_lock": "0" * 64, "panels": {}}))
    monkeypatch.setattr(panels, "TYDI_RESERVE", file)
    with pytest.raises(ValueError, match="reservation"):
        panels._round_spec("round-4", "tydi")
    monkeypatch.setattr(panels, "TYDI_RESERVE_SHA", td.sha(file.read_bytes()))
    with pytest.raises(ValueError, match="reservation"):
        panels._round_spec("round-4", "tydi")


def test_original_panel_routes_to_validation_only(monkeypatch, tmp_path):
    expected = {"input": "validation"}
    monkeypatch.setattr(bench, "rebuild", lambda dataset, source: expected)
    assert bench.benchmark_panel("klue", tmp_path) == (expected, td.sha(bench.LOCK.read_bytes()))
    with pytest.raises(ValueError, match="background"):
        bench.benchmark_panel("klue", tmp_path, wiki_source=tmp_path)


@pytest.mark.parametrize("name", ["round-4", *panels.INDEXED_ROUNDS])
def test_mixed_replays_require_the_pinned_background(name, tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="requires"):
        bench.benchmark_panel("klue", tmp_path, round_name=name)
    with pytest.raises(ValueError, match="background"):
        bench.benchmark_panel("tydi", tmp_path, round_name=name, wiki_source=tmp_path)
    monkeypatch.setattr(
        bench, "mixed_panel", lambda source, background, round_name: {"id": round_name}
    )
    panel, digest = bench.benchmark_panel("klue", tmp_path, round_name=name, wiki_source=tmp_path)
    assert panel["id"] == ("mixed-4" if name == "round-4" else name)
    assert digest == (bench.MIXED_SHA if name == "round-4" else panels.reservation_sha(name))


def test_latency_includes_errors_and_uses_the_nearest_rank():
    rows = [
        {"latency_ms": i, "status": "error" if i == 19 else "answered"} for i in range(20, 0, -1)
    ]
    assert bench.latency(rows) == {"median_ms": 10.5, "p95_ms": 19}
