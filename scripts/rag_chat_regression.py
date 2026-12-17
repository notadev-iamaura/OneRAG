"""Pair two /chat runs on the same Korean QA questions. Emit only aggregate metrics."""

import argparse
import json
import math
from pathlib import Path
from statistics import median
from typing import Any

from scripts.rag_growth_ko_eval import checked_span, grade, write_new

Row = dict[str, Any]


def _timing(rows: list[Row]) -> Row:
    values = sorted(row["latency_ms"] for row in rows)
    # Nearest rank. Compare the measured value before rounding for display.
    p95 = values[math.ceil(0.95 * len(values)) - 1]
    return {
        "n": len(values),
        "median_ms": round(median(values), 3),
        "p95_ms": round(p95, 3),
        "median_within_5s": median(values) <= 5000,
        "p95_within_10s": p95 <= 10_000,
        "within_5s": sum(ms <= 5000 for ms in values),
        "within_10s": sum(ms <= 10_000 for ms in values),
    }


def _validate(rows: list[Row], docs: dict[str, str]) -> None:
    for row in rows:
        elapsed = row["latency_ms"]
        if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError("Invalid /chat duration")
        ranking = row["tool_retrieved"]
        if not isinstance(ranking, list) or len(set(ranking)) != len(ranking) or not set(ranking) <= docs.keys():
            raise ValueError("Invalid search ranking")
        if not set(row["retrieved"]) <= set(ranking):
            raise ValueError("Unknown passage supplied to reader")
        if row["status"] == "answered" and not checked_span(row, docs):
            raise ValueError("Unverifiable answer or quote offsets")


def compare(before: list[Row], after: list[Row], labels: list[Row], corpus: list[Row]) -> Row:
    """Keep errors in the denominator and count per-question regressions separately."""
    docs = {item["id"]: item["content"] for item in corpus}
    if len(docs) != len(corpus) or not labels:
        raise ValueError("Empty panel or duplicate documents")
    versions = []
    for rows in (before, after):
        _validate(rows, docs)
        scored = grade(rows, labels, corpus)
        versions.append(scored)
    for left, right in zip(before, after, strict=True):
        if any(left[k] != right[k] for k in ("id", "tool_retrieved", "retrieved")):
            raise ValueError("Mismatched questions or retrieval order")

    def summary(index: int, rows: list[Row]) -> Row:
        result = versions[index]["summary"]
        return {
            **_timing(rows),
            "grounded": result["answerable"]["correct"],
            "answerable": result["answerable"]["n"],
            "abstained": result["unanswerable"]["correct"],
            "unanswerable": result["unanswerable"]["n"],
            "errors": result["statuses"].get("error", 0),
        }

    pairs = list(zip(versions[0]["outcomes"], versions[1]["outcomes"], strict=True))
    return {
        "before": summary(0, before),
        "after": summary(1, after),
        "gains": sum(not a["correct"] and b["correct"] for a, b in pairs),
        "regressions": sum(a["correct"] and not b["correct"] for a, b in pairs),
        "faster": sum(b["latency_ms"] < a["latency_ms"] for a, b in zip(before, after, strict=True)),
    }


def report(panels: Path, before: Path, after: Path) -> Row:
    def rows(root: Path, name: str) -> list[Row]:
        data = json.loads((root / name).read_bytes())
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise ValueError("Expected a JSON list of rows")
        return data

    result: Row = {"independent": False, "release_eligible": False}
    combined: tuple[list[Row], list[Row]] = ([], [])
    for dataset in ("klue", "tydi"):
        labels = rows(panels, f"{dataset}.labels.json")
        corpus = rows(panels, f"{dataset}.corpus.json")
        control = rows(before, f"{dataset}.json")
        candidate = rows(after, f"{dataset}.json")
        result[dataset] = compare(control, candidate, labels, corpus)
        combined[0].extend(control)
        combined[1].extend(candidate)
    # Never average per-panel medians.
    result["pooled"] = {"before": _timing(combined[0]), "after": _timing(combined[1])}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panels", "before", "after", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    write_new(args.output, report(args.panels, args.before, args.after))


if __name__ == "__main__":
    main()
