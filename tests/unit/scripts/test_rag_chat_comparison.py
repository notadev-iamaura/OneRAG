from copy import deepcopy

import pytest

from app.modules.core.agent.extractive_reader import ExtractiveReaderConfig
from scripts import rag_chat_panels as panels
from scripts import rag_growth_tydi_ko as td
from scripts.rag_chat_model_comparison import passes, profiles
from scripts.rag_growth_tydi_ko_transfer_panels import qid


@pytest.mark.parametrize(("dataset", "depth"), [("klue", (1, 4)), ("tydi", (3, 8))])
def test_models_use_the_same_checkpoint_and_fixed_limits(dataset, depth, tmp_path):
    old, new = [ExtractiveReaderConfig(**r) for r in profiles(dataset, tmp_path, tmp_path, "cpu")]
    assert old.model_dir == new.boundary_model_dir
    assert old.sufficiency_model_dir == new.sufficiency_model_dir
    assert (old.top_k, new.top_k) == depth
    assert old.evidence_policy == "checked_korean_span"
    assert new.evidence_policy == "joint_korean_span"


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
