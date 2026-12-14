import json
from copy import deepcopy

import pytest

from scripts import rag_chat_benchmark as bench
from scripts import rag_chat_panels as panels


def response():
    text = "✨ 정기 점검은 수요일. 대출일은 수요일."
    start = text.rindex("수요일")
    left = text.index("대출")
    detail = {
        "cited_sentences": [text[left:]],
        "quote_start": left,
        "quote_end": len(text),
        "answer_start": start,
        "answer_end": start + 3,
        "offset_basis": "retrieved_chunk",
        "offset_unit": "unicode_codepoint",
    }
    body = {
        "answer": "수요일",
        "sources": [{"document_id": "a", "additional_metadata": detail}],
        "metadata": {
            "mode": "agent",
            "success": True,
            "tools_used": ["search_weaviate"],
            "grounding_status": "verified_quotes",
        },
    }
    hit = {"ids": ["a", "b"], "query": "대출일은?", "content": {"a": text, "b": "다른 글"}}
    return body, hit


def test_answer_requires_exact_occurrence_and_a_retrieved_source():
    body, hit = response()
    row = bench.response_row(body, hit, hit["query"], 1)
    assert row["quote"] == "대출일은 수요일." and row["retrieved"] == ["a"]
    for field, changed in [
        ("quote_start", 0),
        ("quote_end", False),
        ("answer_start", 0),
        ("offset_basis", "full_document"),
        ("offset_unit", "bytes"),
        ("cited_sentences", []),
    ]:
        altered = deepcopy(body)
        altered["sources"][0]["additional_metadata"][field] = changed
        with pytest.raises(ValueError):
            bench.response_row(altered, hit, hit["query"], 1)
    body["sources"][0]["document_id"] = "b"
    with pytest.raises(ValueError):
        bench.response_row(body, hit, hit["query"], 1)


def test_only_a_unique_application_alias_of_this_hit_is_accepted(monkeypatch):
    from app.api.services import source_contract

    body, hit = response()
    body["sources"][0].update(document_id=None, source_id="ref_example")
    monkeypatch.setattr(source_contract, "public_source_identifier", lambda key: "ref_example")
    assert bench.response_row(body, hit, hit["query"], 1)["source_id"] == "a"
    with pytest.raises(ValueError):
        bench.response_row(body, hit, hit["query"], 2)
    body["sources"][0]["source_id"] = "ref_other"
    with pytest.raises(ValueError):
        bench.response_row(body, hit, hit["query"], 1)


def test_refusal_requires_search_success_and_no_citation():
    body, hit = response()
    body["metadata"]["grounding_status"] = "insufficient"
    body.update(answer="근거 부족", sources=[])
    assert bench.response_row(body, hit, hit["query"], 1)["status"] == "abstained"
    for changes in ({"sources": [{}]}, {"answer": "실행 오류"}, {"sources": None}):
        with pytest.raises(ValueError):
            bench.response_row({**body, **changes}, hit, hit["query"], 1)
    with pytest.raises(ValueError):
        bench.response_row(body, {**hit, "ids": []}, hit["query"], 1)
    body["metadata"]["success"] = False
    with pytest.raises(ValueError):
        bench.response_row(body, hit, hit["query"], 1)


def test_no_dropped_errors_or_different_rankings():
    panel = {
        "questions": [{"id": "q"}],
        "labels": [{"id": "q", "answerable": False, "source_id": None, "answers": [], "spans": []}],
        "corpus": [{"id": "a", "content": "안내"}],
    }
    row = {"id": "q", "retrieved": ["a"], "tool_retrieved": ["a"], "status": "abstained"}
    error = {**row, "status": "error"}
    summary = bench.paired_report(panel, [row], [error])
    assert summary["changes"]["unanswerable"] == {"gained": 0, "lost": 1}
    assert summary["candidate"]["unanswerable"]["n"] == 1
    assert summary["candidate"]["statuses"]["error"] == 1
    with pytest.raises(ValueError, match="order"):
        bench.paired_report(panel, [row], [])
    with pytest.raises(ValueError, match="identical"):
        bench.paired_report(panel, [row], [{**row, "tool_retrieved": ["different"]}])


def test_klue_label_is_the_original_occurrence_and_not_in_the_questions():
    row = {
        "guid": "q",
        "title": "안내",
        "context": "여기 서울, 거기도 서울",
        "question": "거기는?",
        "answers": {"answer_start": [11], "text": ["서울"]},
        "is_impossible": False,
    }
    row["answers"]["answer_start"] = [row["context"].rindex("서울")]
    spec = {"questions": ["q"], "documents": [panels.digest(row["context"])[:20]]}
    result = panels._klue([row], spec)
    assert result["questions"] == [{"id": "q", "question": "거기는?"}]
    assert result["labels"][0]["spans"][0]["start"] == row["context"].rindex("서울")
    row["answers"]["answer_start"] = [0]
    with pytest.raises(ValueError):
        panels._klue([row], spec)


def test_frozen_panel_rejects_any_change_to_the_inputs(monkeypatch, tmp_path):
    path = tmp_path / "selection.json"
    path.write_text(json.dumps({"panels": {"klue": {"fingerprint": "wrong"}}}))
    monkeypatch.setattr(panels, "LOCK", path)
    monkeypatch.setattr(panels, "parquet_rows", lambda *_args: [])
    monkeypatch.setattr(panels, "_klue", lambda *_args: {"corpus": []})
    with pytest.raises(ValueError, match="changed"):
        panels.rebuild("klue", tmp_path / "mock.parquet")
