import json
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.lib.request_cost import get_current_ledger
from app.modules.core.evaluation.playground import Experiment, compare
from scripts import playground_eval
from scripts.playground_korean import bundle
from scripts.run_eval import load_dataset

DATA = {
    "documents": [{"name": "a.md", "text": "예약 취소 기한: 일주일\n취소: 당일"}],
    "cases": [{"question": "취소", "expected": "당일", "source": "a.md"}],
    "pipelines": [{"model": "openai/a"}, {"model": "ollama/b", "rerank": True, "top_k": 1}],
}


@pytest.mark.asyncio
async def test_shared_context_and_strict_grading() -> None:
    calls: list[str] = []

    async def generate(model: str, prompt: str) -> str:
        calls.append(prompt)
        return json.dumps(
            {"passage": 1, "answer": "당일", "start": 4 if model == "openai/a" else 0}
        )

    run = Experiment.model_validate(DATA)
    report = await compare(run, generate)
    a, b = [group["rows"][0] for group in report["results"]]
    assert len(calls) == 2 and calls[0] == calls[1]
    assert "a.md" not in calls[0] and "expected" not in calls[0]
    assert a["passed"] and a["tokens"] is None and a["cost"] is None
    assert a["trace"] == b["trace"] and report["pipelines"][1]["top_k"] == 5
    assert not b["passed"] and b["status"] == "error" and b["evidence"] is None
    assert report["results"][1]["summary"]["errors"] == 1


@pytest.mark.asyncio
async def test_independent_rerank_and_source_mismatch() -> None:
    run = Experiment.model_validate(
        {**DATA, "fixed_context": False, "pipelines": [{}, {"rerank": True, "top_k": 1}]}
    )
    report = await compare(run)
    a, b = [g["rows"][0] for g in report["results"]]
    assert a["status"] == "matched" and a["reason"] == "wrong_answer"
    assert b["trace"][0]["rank"] == 2 and b["passed"] and len(b["trace"]) == 1
    other = Experiment.model_validate(
        {
            **DATA,
            "documents": [{"name": "other", "text": "취소: 당일"}, *DATA["documents"]],
            "pipelines": [{}],
        }
    )
    wrong = (await compare(other))["results"][0]["rows"][0]
    assert wrong["answer"] == "당일" and not wrong["passed"] and wrong["reason"] == "wrong_source"


@pytest.mark.parametrize(
    "raw",
    [
        "unparseable",
        "null",
        "[]",
        '{"abstain":1}',
        '{"passage":-1,"answer":"당일","start":4}',
        '{"passage":1,"answer":"당일","start":-2}',
        '{"passage":true,"answer":"당일","start":4}',
        '{"passage":1,"answer":"당일","start":4,"abstain":true}',
        '{"passage":1,"answer":"no","start":4}',
    ],
)
@pytest.mark.asyncio
async def test_bad_responses_never_count_as_abstentions(raw: str) -> None:
    async def reader(*_: str) -> str:
        ledger = get_current_ledger()
        assert ledger is not None
        ledger.add(total_tokens=43)
        return raw

    run = Experiment.model_validate({**DATA, "cases": [{"question": "취소", "abstain": True}]})
    group = (await compare(run, reader))["results"][0]
    assert group["summary"]["tokens"] == 43 and group["summary"]["cost"] is None
    assert group["summary"]["errors"] == 1
    assert group["summary"]["abstained"] == 0 and group["summary"]["unanswerable"] == 1
    assert group["rows"][0]["passed"] is False


@pytest.mark.asyncio
async def test_error_isolation_and_missing_evidence() -> None:
    async def reader(model: str, prompt: str) -> str:
        assert "배송" not in prompt
        if model == "openai/a":
            raise TimeoutError("do not disclose this")
        return '{"abstain":true}'

    run = Experiment.model_validate(
        {
            **DATA,
            "cases": [{"question": "취소", "abstain": True}, {"question": "배송", "abstain": True}],
        }
    )
    result = await compare(run, reader)
    a, b = result["results"]
    assert a["summary"]["errors"] == 1 and a["summary"]["abstained"] == 1
    assert b["summary"]["errors"] == 0 and b["summary"]["abstained"] == 2
    assert a["rows"][1]["reason"] == "no_match" and a["rows"][1]["tokens"] == 0
    assert "do not disclose" not in str(result)


@pytest.mark.parametrize(
    "invalid",
    [
        {"pipelines": []},
        {"documents": DATA["documents"] * 2},
        {"pipelines": [{"chunk_size": 0}]},
        {"cases": [{"question": " "}]},
        {"cases": [{"question": "q", "source": "bad", "expected": "x"}]},
        {"cases": [{"question": "q", "expected": "x", "abstain": True}]},
        {"cases": [{"question": "q"}] * 2},
        {"cases": DATA["cases"] * 16},
        {"pipelines": [{"model": "https://bad", "base_url": "foo"}]},
        {"pipelines": [{"rerank": "false"}]},
    ],
)
def test_input_limits(invalid: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Experiment.model_validate({**DATA, **invalid})


@pytest.mark.asyncio
async def test_checked_in_fixtures() -> None:
    assert len(await load_dataset("data/eval_set.json")) >= 2
    fixtures = [bundle(i) for i in range(50)]
    questions = [case.question for item in fixtures for case in item.cases]
    assert len(set(questions)) == 1000
    assert sum(case.abstain for item in fixtures for case in item.cases) == 250
    assert bundle(0) == fixtures[0]
    for item in fixtures:
        for case in item.cases:
            if case.expected:
                assert any(
                    doc.name == case.source and case.expected in doc.text for doc in item.documents
                )


def test_cli_regressions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def run(*args: str) -> int:
        monkeypatch.setattr(sys, "argv", ["playground_eval", *args])
        return playground_eval.main()

    output = tmp_path / "report.json"
    assert run("--min-pass", "1", "--output", str(output)) == 0
    assert run("--baseline", str(output)) == 0
    with pytest.raises(FileExistsError):
        run("--output", str(output))
    dataset = json.loads(playground_eval.SAMPLE.read_text())
    dataset["pipelines"] = [{"min_coverage": 1}, {}]
    dataset["cases"][0]["question"] += " extra"
    modified = tmp_path / "change.json"
    modified.write_text(json.dumps(dataset))
    with pytest.raises(SystemExit):
        run("--dataset", str(modified), "--baseline", str(output))
    assert run("--dataset", str(modified), "--min-pass", "1") == 1
    changed = tmp_path / "before.json"
    dataset["pipelines"][0]["min_coverage"] = 0.2
    modified.write_text(json.dumps(dataset))
    assert run("--dataset", str(modified), "--output", str(changed)) == 0
    dataset["pipelines"][0]["min_coverage"] = 1
    modified.write_text(json.dumps(dataset))
    assert run("--dataset", str(modified), "--baseline", str(changed)) == 1


@pytest.mark.asyncio
async def test_synthetic_regression_floor() -> None:
    """Preserve each previously passing case, even if other questions improve."""
    for number in range(50):
        sample = bundle(number)
        result = await compare(sample)
        for slot, group in enumerate(result["results"]):
            assert group["summary"]["errors"] == 0
            for index, row in enumerate(group["rows"]):
                # Every fourth prompt is a negative. The third is a paraphrase.
                paraphrase = index % 4 == 2
                if paraphrase and number % 6 in {1, 2, 3}:
                    continue
                if paraphrase and number % 6 == 0 and slot == 0:
                    continue
                assert row["passed"], (number, slot, sample.cases[index].question)
