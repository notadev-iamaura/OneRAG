"""Tests use synthetic text only. The public panel checksum is checked at the CLI boundary."""

from copy import deepcopy

import pytest

from scripts import rag_korquad_benchmark as bench
from scripts import rag_korquad_panel as panel


def record(uid, title, body, text):
    prefix = "<p>가상 박물관의 <b>관람 안내를</b> 확인하고 방문해 주시기 바랍니다. </p>"
    context = prefix + "<p>" + body + " 이 기록은 시설 보수에 대한 공식 공고문에 있습니다. 다음 문단을 보세요.</p>"
    return {
        "id": str(uid), "question": f"가상 시설 {uid}의 공사는 언제인가?", "title": title,
        "context": context, "answer": {"answer_start": context.index(text), "text": text},
    }


def examples():
    return [
        record(1, "물개관", "🎈 <b>물개관</b>의 첫 보수는 작년 봄이었다.", "작년 봄"),
        record(2, "물개관", "<b>물개관</b>의 두 번째 공사는 올가을이었다.", "올가을"),
        record(3, "해달관", "해달관의 공사는 내년 겨울 예정이다.", "내년 겨울"),
    ]


def test_paired_questions_keep_full_paragraph_offsets_and_hold_out_other_answer():
    source = examples()
    data = panel.build(source, set(), 1)
    assert data == panel.build(reversed(source), set(), 1)
    docs = {d["id"]: d["content"] for d in data["corpus"]}
    assert len(docs) == 2
    good, missing = sorted(data["labels"], key=lambda x: not x["answerable"])
    assert good["source_id"] == missing["source_id"]
    assert not missing["answers"] and not missing["spans"]
    span, = good["spans"]
    text = docs[good["source_id"]]
    assert text[span["start"]:span["end"]] == span["text"] and "<b>" not in text
    hidden = next(x["answer"]["text"] for x in source if panel.order(x["id"]) == missing["id"])
    assert all(panel.key(hidden) not in panel.key(x) for x in docs.values())


def test_duplicate_source_or_contaminated_background_cannot_complete_panel():
    rows = examples()
    for banned in ("물개관", rows[0]["question"].replace(" ", "_")):
        with pytest.raises(ValueError, match="Insufficient"):
            panel.build(rows, {panel.key(banned)}, 1)
    rows[-1] = record(3, "다른 관", "내년 겨울, 작년 봄과 올 가을을 비교한다.", "내년 겨울")
    with pytest.raises(ValueError, match="Insufficient"):
        panel.build(rows, set(), 1)
    rows[0]["answer"]["answer_start"] += 1
    with pytest.raises(ValueError, match="offsets"):
        panel.paragraph(rows[0])


def fixture():
    data = panel.build(examples(), set(), 1)
    uid = data["labels"][0]["source_id"]
    ranks = {name: [[uid], [uid]] for name in bench.ENGINES}
    receipt = {
        "panel_sha256": bench.PANEL_SHA256, "code_sha256": bench.ranking_code(),
        "rankings_sha256": bench.json_sha256(ranks), "versions": {}, "rankings": ranks,
        "question_ids": [q["id"] for q in data["questions"]],
    }
    return data, receipt


def test_shared_reader_never_sees_labels_and_empty_retrieval_is_not_credit():
    data, log = fixture()
    calls = []
    negative = next(i for i, y in enumerate(data["labels"]) if not y["answerable"])
    log["rankings"]["onerag"][negative] = []
    log["rankings_sha256"] = bench.json_sha256(log["rankings"])

    def read(question, docs):
        assert isinstance(question, str) and set(docs[0]) == {"title", "content", "id"}
        calls.append(question)

    result = bench.evaluate(data, log, read)
    assert len(calls) == 5
    stats = result["totals"]
    assert stats["onerag"]["abstained"] == 0 and stats["onerag"]["missing_negative"] == 1
    assert stats["langchain_bm25"]["abstained"] == 1
    assert stats["llamaindex_bm25"]["top3"] == 1
    assert result["answerable"] == result["unanswerable"] == 1
    assert "가상" not in str(result)


def test_reject_changed_rankings_inputs_and_quotes(tmp_path):
    data, log = fixture()
    path = tmp_path / "forged"
    path.write_bytes(panel.encode(data))
    with pytest.raises(ValueError, match="panel"):
        bench.load_panel(path)
    for key in ("rankings_sha256", "question_ids", "panel_sha256", "code_sha256"):
        with pytest.raises(ValueError, match="Changed"):
            bench.evaluate(data, {**log, key: ""}, lambda *_: None)
    duplicate = deepcopy(log)
    duplicate["rankings"]["onerag"][0] *= 2
    duplicate["rankings_sha256"] = bench.json_sha256(duplicate["rankings"])
    with pytest.raises(ValueError, match="duplicate"):
        bench.evaluate(data, duplicate, lambda *_: None)
    with pytest.raises(ValueError, match="citation"):
        bench.evaluate(data, log, lambda q, docs: {"source_id": docs[0]["id"], "answer": "가짜"})


def test_document_search_companion_is_blind_and_keeps_original_rankings(monkeypatch):
    data, receipt = fixture()
    original = deepcopy(receipt)

    def other(docs, questions):
        assert all(set(q) == {"question", "id"} for q in questions)
        assert all(set(d) == {"id", "content", "title"} for d in docs)
        return [[docs[0]["id"]] for _ in questions]

    monkeypatch.setattr(bench, "document_search", other)
    result = bench.evaluate(data, receipt, lambda *_: None, include_document=True)
    assert result["totals"]["onerag_document"]["abstained"] == 1
    assert result["shared_terms_rankings_sha256"] == original["rankings_sha256"]
    assert result["rankings_sha256"] != original["rankings_sha256"] and receipt == original
