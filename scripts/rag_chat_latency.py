"""Check fixed-panel quality, pooled median <= 5 s and nearest-rank p95 <= 10 s."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.rag_chat_regression import _timing, _validate
from scripts.rag_growth_ko_eval import grade, write_new
from scripts.rag_growth_tydi_ko import encode, sha

BASELINE = Path(__file__).resolve().parents[1] / "docs/release-readiness/rag-chat-latency-baseline.json"
Row = dict[str, Any]


def _digest(value: Any) -> str:
    """P1 used compact JSON without a trailing newline for responses and rankings."""
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def check_panel(panel: Row, rows: list[Row], previous: Row) -> Row:
    if sha(encode(panel)) != previous["panel_sha256"]:
        raise ValueError("Panel contents differ from round 16")
    if [item["id"] for item in rows] != [item["id"] for item in panel["questions"]]:
        raise ValueError("Incomplete or reordered questions")
    docs = {d["id"]: d["content"] for d in panel["corpus"]}
    _validate(rows, docs)
    if _digest([r["tool_retrieved"] for r in rows]) != previous["ranking_sha256"]:
        raise ValueError("Retrieval order differs from P1")
    if any(r["retrieved"] != r["tool_retrieved"][:8] for r in rows if r["status"] != "error"):
        raise ValueError("Reader did not receive the same passages")
    summary = grade(rows, panel["labels"], panel["corpus"])["summary"]
    digest = _digest([{k: v for k, v in r.items() if k != "latency_ms"} for r in rows])
    current = {
        **_timing(rows),
        "answerable": summary["answerable"]["n"],
        "unanswerable": summary["unanswerable"]["n"],
        "grounded": summary["answerable"]["correct"],
        "abstained": summary["unanswerable"]["correct"],
        "errors": summary["statuses"].get("error", 0),
        "responses_sha256": digest,
        "identical_responses": digest == previous["responses_sha256"],
    }
    current["quality_preserved"] = (
        all(current[key] == previous[key] for key in ("n", "answerable", "unanswerable"))
        and current["grounded"] >= previous["grounded"]
        and current["abstained"] >= previous["abstained"]
        and current["errors"] <= previous["errors"]
    )
    return current


def report(panels: Path, responses: Path) -> Row:
    baseline = json.loads(BASELINE.read_bytes())
    result: Row = {"independent": False, "release_eligible": False}
    pooled = []
    for dataset in ("klue", "tydi"):
        panel = {
            part: json.loads((panels / f"{dataset}.{part}.json").read_bytes())
            for part in ("questions", "corpus", "labels")
        }
        rows = json.loads((responses / f"{dataset}.json").read_bytes())
        result[dataset] = check_panel(panel, rows, baseline[dataset])
        pooled.extend(rows)
    result["pooled"] = _timing(pooled)
    # Expose the sensitivity to fast errors without discarding requests.
    successful = sorted(row["latency_ms"] for row in pooled if row["status"] != "error")
    rank = (95 * len(pooled) + 99) // 100
    result["pooled"]["p95_error_as_infinite_ms"] = (
        successful[rank - 1] if len(successful) >= rank else None
    )
    result["passed"] = (
        len(pooled) == 120
        and result["pooled"]["median_within_5s"]
        and result["pooled"]["p95_within_10s"]
        and all(result[key]["quality_preserved"] for key in ("klue", "tydi"))
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panels", "responses", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    data = report(args.panels, args.responses)
    write_new(args.output, data)
    print(json.dumps(data, indent=2))
    return 0 if data["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
