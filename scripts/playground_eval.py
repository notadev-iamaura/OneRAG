"""Run the same input-only Playground engine without keys, a database or a web server."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from app.modules.core.evaluation.playground import Experiment, compare

SAMPLE = Path(__file__).resolve().parents[1] / "frontend/src/playground/sample.json"


def bundled_corpus() -> dict[str, Any]:
    """Replay the public sample dialogue. Only previous user questions cross turns."""
    root = Path(__file__).resolve().parents[1] / "data"
    labels = json.loads((root / "sample_corpus_golden_ko.json").read_text(encoding="utf-8"))
    documents = [
        {"name": name, "text": (root / "sample_corpus" / name).read_text(encoding="utf-8")}
        for name in ("product_spec.md", "quarterly_report.txt")
    ]
    previous: dict[str, str] = {}
    cases = []
    for label in labels["cases"]:
        group = label["session_group"]
        sources = label.get("grading", {}).get("required_sources", [])
        case = {
            "question": label["question"],
            "expected": label["expected_answer"],
            "source": label["document_filename"],
        }
        if len(sources) == 2:
            case["second_source"] = sources[1]["filename"]
        if group in previous:
            case["previous_question"] = previous[group]
        previous[group] = case["question"]
        cases.append(case)
    return {
        "documents": documents,
        "cases": cases,
        "pipelines": [{"search": "korean", "rerank": True}],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--dataset", type=Path, default=SAMPLE)
    source.add_argument(
        "--sample-corpus",
        action="store_true",
        help="Replay the four bundled questions against the original documents",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--baseline", type=Path, help="Reject newly failing cases on identical data"
    )
    parser.add_argument("--min-pass", type=float, default=0.0)
    args = parser.parse_args()
    if not 0 <= args.min_pass <= 1:
        parser.error("--min-pass must be between zero and one")
    data = (
        bundled_corpus()
        if args.sample_corpus
        else json.loads(args.dataset.read_text(encoding="utf-8"))
    )
    data.setdefault("pipelines", [{"search": "keyword"}, {"search": "korean", "rerank": True}])
    data.setdefault("fixed_context", False)
    experiment = Experiment.model_validate(data)
    if any(p.model != "extract" for p in experiment.pipelines):
        parser.error("Use the authenticated API for live model comparisons")
    if any(not c.expected and not c.abstain for c in experiment.cases):
        parser.error("Each evaluation case needs an expected answer or abstain=true")
    result = asyncio.run(compare(experiment))
    prior = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else None
    if prior is not None and (
        result["dataset"] != prior["dataset"] or len(prior["results"]) != len(result["results"])
    ):
        parser.error("Baseline requires the same documents, questions and pipeline count")
    failed = False
    for i, group in enumerate(result["results"]):
        stats = group["summary"]
        passed = stats["correct"] + stats["abstained"]
        print(f"{chr(65 + i)} {passed}/{len(experiment.cases)}  {stats}")
        for number, row in enumerate(group["rows"], 1):
            if row["passed"] is False:
                print(f"  #{number} {row['reason']}")
        failed |= bool(stats["errors"]) or passed / len(experiment.cases) < args.min_pass
        if prior is not None:
            pairs = zip(prior["results"][i]["rows"], group["rows"], strict=True)
            regressions = [
                j for j, (old, new) in enumerate(pairs, 1) if old["passed"] and not new["passed"]
            ]
            print("Regressions", regressions)
            failed |= bool(regressions)
    if args.output:
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
