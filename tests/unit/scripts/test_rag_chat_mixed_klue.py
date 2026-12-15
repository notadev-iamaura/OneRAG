from copy import deepcopy

import pytest

from scripts import rag_chat_mixed_klue as mixed
from scripts import rag_chat_panels as panels
from scripts.rag_growth_prepare import digest
from scripts.rag_growth_tydi_ko import encode, sha


def test_locked_questions_and_distractors_are_separate():
    spec = mixed.reservation()
    klue = spec["klue"]
    extra = spec["wiki"]["documents"]
    assert len(set(klue["questions"])) == 80
    assert len(set(klue["documents"])) == 405
    assert len({r["wikipedia_id"] for r in extra}) == 107
    assert {r["query_id"] for r in extra} == set(klue["questions"])
    assert all(x["overlap"] > 0 for x in extra)
    assert set(klue["documents"]).isdisjoint(d["id"] for d in extra)
    for name in ("round-1", "round-2", "round-3"):
        earlier = panels._round_spec(name, "klue")
        assert set(klue["questions"]).isdisjoint(earlier["questions"])
        assert set(klue["documents"]).isdisjoint(earlier["documents"])


def test_mixed_reservation_and_source_digest_are_mandatory(tmp_path, monkeypatch):
    file = tmp_path / "wrong"
    file.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        mixed.mixed_panel(tmp_path / "never-loaded", file)
    monkeypatch.setattr(mixed, "MIXED_LOCK", file)
    with pytest.raises(ValueError, match="reservation"):
        mixed.reservation()


def test_only_the_background_can_change():
    original = [{"id": str(i), "title": f"기사 {i}", "content": f"원문 {i}"} for i in range(405)]
    qs = [{"id": str(i), "question": f"질문 {i}"} for i in range(80)]
    labels = [{"id": str(i), "source_id": str(i), "answerable": i < 40} for i in range(80)]
    panel = {"corpus": original, "labels": labels, "questions": qs}
    before = deepcopy(panel)
    articles = [{"id": str(i), "title": f"추가 {i}", "text": f"본문 {i}"} for i in range(107)]
    rows = [
        {
            "id": digest(d["text"])[:20],
            "wikipedia_id": d["id"],
            "query_id": str(i % 80),
            "overlap": 2,
        }
        for i, d in enumerate(articles)
    ]
    docs = [
        {"id": r["id"], "title": d["title"], "content": d["text"]}
        for r, d in zip(rows, articles, strict=True)
    ]
    expected = {**panel, "corpus": sorted(original + docs, key=lambda d: d["id"])}
    spec = {
        "klue": {"fingerprint": sha(encode(panel))},
        "wiki": {"documents": rows},
        "fingerprint": sha(encode(expected)),
    }
    assert mixed._add_background(panel, spec, articles[::-1]) == expected
    assert panel == before
    articles[0]["text"] += "!"
    with pytest.raises(ValueError, match="background article"):
        mixed._add_background(panel, spec, articles)
    labels[0]["source_id"] = rows[0]["id"]
    spec["klue"]["fingerprint"] = sha(encode(panel))
    with pytest.raises(ValueError, match="sources"):
        mixed._add_background(panel, spec, articles)
