"""Keep the framework benchmark comparable with a blind, shared reader."""

import json

import pytest

from app.modules.core.evaluation.playground import Case, Document
from app.modules.core.evaluation.playground_search import build_index
from scripts import rag_framework_benchmark as bench


def fixture():
    docs = [
        Document(name="a.md", text="사과 가격: 400원"),
        Document(name="b.md", text="사과 가격: 400원"),
    ]
    cases = [
        Case(question="사과 가격은?", expected="400원", source="a.md"),
        Case(question="수량은?", abstain=True),
    ]
    return cases, build_index(docs, bench.SPEC)


async def test_reader_sees_only_the_question_and_ranked_passages():
    cases, index = fixture()
    calls = []

    async def choose(prompt):
        payload = json.loads(prompt.split("\n")[-1])
        assert set(payload) == {"question", "passages"}
        for item in payload["passages"]:
            assert set(item) == {"id", "file", "text"}
        calls.append(payload)
        return "1" if payload["passages"] else "0"

    def first(q):
        return [0] if q == cases[0].question else []

    stats = await bench.evaluate(cases, index, {"first": first, "second": lambda _: [1, 0]}, choose)
    assert len(calls) == 4
    assert stats["first"] == {
        "first_hits": 1, "hits": 1, "empty": 1, "grounded": 1, "abstained": 1, "calls": 2, "errors": 0
    }
    assert stats["second"]["hits"] == 1 and stats["second"]["first_hits"] == 0
    assert stats["second"]["grounded"] == 0 and stats["second"]["abstained"] == 0


@pytest.mark.parametrize("bad", ["-1", "2", "01", "abstain", "", "0 and 1"])
async def test_malformed_or_out_of_range_selections_do_not_count_as_abstentions(bad):
    cases, index = fixture()

    async def choose(text):
        return bad

    stats = (await bench.evaluate(cases, index, {"engine": lambda _: [0]}, choose))["engine"]
    assert stats["errors"] == 2 and stats["grounded"] == stats["abstained"] == 0


@pytest.mark.parametrize("ids", [[-1], [True], [0, 0], [2]])
async def test_reject_malformed_rankings(ids):
    cases, index = fixture()
    with pytest.raises(ValueError, match="retrieval"):
        await bench.evaluate(cases, index, {"invalid": lambda _: ids}, None)


async def test_retrieval_only_does_not_publish_reader_scores_or_inputs(monkeypatch):
    monkeypatch.setattr(bench, "retrievers", lambda index: {"engine": lambda _: []})
    data = await bench.compare(None)
    assert (data["answerable"], data["unanswerable"]) == (35, 21)
    assert not data["independent"]
    assert data["totals"]["engine"] == {"first_hits": 0, "hits": 0, "empty": 56}
    assert "question" not in json.dumps(data)


def test_normalization_keeps_single_letter_and_dash_boundaries():
    assert len(bench._tokens({"가", "나", "AB-2", "AB2"}).split()) == 4
    assert bench._tokens({"a", "b"}) == bench._tokens({"b", "a"})
