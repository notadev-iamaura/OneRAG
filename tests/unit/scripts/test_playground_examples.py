"""Run every published example against the real extraction and citation contract."""

import json
from pathlib import Path

import pytest

from app.modules.core.evaluation.playground import Experiment, compare


@pytest.mark.asyncio
@pytest.mark.parametrize(("name", "keyword_passes"), [("support", 5), ("specs", 3), ("policy", 6)])
async def test_example_answers_citations_and_abstentions(name: str, keyword_passes: int) -> None:
    example = json.loads(Path(f"frontend/src/playground/{name}.json").read_bytes())
    request = Experiment.model_validate(
        {
            **example,
            "pipelines": [{"search": "keyword"}, {"search": "korean", "rerank": True}],
            "fixed_context": False,
        }
    )
    documents = {d.name: d.text for d in request.documents}
    keyword, korean = (await compare(request))["results"]
    assert len(request.cases) == 6
    assert sum(row["passed"] for row in keyword["rows"]) == keyword_passes
    for group in (keyword, korean):
        stats = group["summary"]
        assert stats["answerable"] == 4 and stats["unanswerable"] == 2
        assert stats["errors"] == 0 and stats["abstained"] == 2
        assert stats["tokens"] == 0 and stats["cost"] == 0
    for q, row in zip(request.cases, korean["rows"], strict=True):
        assert row["passed"] is True
        if q.abstain:
            assert not row["answer"] and not row["evidence"]
            continue
        evidence = row["evidence"]
        assert evidence["source"] == q.source and row["answer"] == q.expected
        source = documents[evidence["source"]]
        assert source[evidence["answer_start"] : evidence["answer_end"]] == q.expected
        assert source[evidence["quote_start"] : evidence["quote_end"]] == evidence["quote"]
    if name == "policy":
        assert korean["rows"][4]["reason"] == "conflicting_evidence"
