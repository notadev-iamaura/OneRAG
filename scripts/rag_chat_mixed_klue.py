"""Reproduce the KLUE-MRC questions with additional, unlabelled Korean article distractors."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from scripts import rag_chat_panels as panels
from scripts import rag_growth_tydi_ko as td
from scripts.rag_growth_prepare import digest, parquet_rows

Row = dict[str, Any]
MIXED_LOCK = panels.LOCK.with_name("rag-chat-model-klue-mixed.json")
MIXED_SHA = "74367563b843e3798821dd01ee5c6b466c2235528edfa98a6e395a42e6c3b630"


def reservation() -> Row:
    raw = MIXED_LOCK.read_bytes()
    if td.sha(raw) != MIXED_SHA:
        raise ValueError("Changed mixed evaluation reservation")
    # Check both links back to the first three rounds before opening any tables.
    panels._round_spec("round-4", "tydi")
    spec: Row = json.loads(raw)
    if spec["tydi_reservation_sha256"] != panels.TYDI_RESERVE_SHA:
        raise ValueError("Unrelated mixed evaluation reservation")
    return spec


def _add_background(panel: Row, spec: Row, articles: list[Row]) -> Row:
    """Add only documents. Every question, label, offset and answer source stays in KLUE."""
    if td.sha(td.encode(panel)) != spec["klue"]["fingerprint"]:
        raise ValueError("Changed KLUE input")
    questions = {q["id"] for q in panel["questions"]}
    original = {d["id"] for d in panel["corpus"]}
    assignments = Counter(row["query_id"] for row in spec["wiki"]["documents"])
    if (
        len(questions) != 80
        or set(assignments) != questions
        or max(assignments.values()) > 2
        or len(original) != 405
        or len(articles) != 107
        or len(panel["labels"]) != len(questions)
        or sum(y["answerable"] for y in panel["labels"]) != 40
        or any(y["source_id"] not in original for y in panel["labels"])
    ):
        raise ValueError("Invalid mixed evaluation counts or sources")
    articles_by_id = {str(row["id"]): row for row in articles}
    combined = list(panel["corpus"])
    for row in spec["wiki"]["documents"]:
        record = articles_by_id.get(row["wikipedia_id"])
        if not record or digest(record["text"])[:20] != row["id"] or row["overlap"] < 1:
            raise ValueError("Changed background article")
        combined.append({"id": row["id"], "title": record["title"], "content": record["text"]})
    if (
        len({doc["id"] for doc in combined}) != 512
        or len({td.fingerprint(doc["title"]) for doc in combined}) != 512
        or len({td.fingerprint(doc["content"]) for doc in combined}) != 512
    ):
        raise ValueError("Duplicate or missing mixed articles")
    result = {**panel, "corpus": sorted(combined, key=lambda x: x["id"])}
    if td.sha(td.encode(result)) != spec["fingerprint"]:
        raise ValueError("Changed mixed evaluation panel")
    return result


def mixed_panel(source: Path, background: Path) -> Row:
    spec = reservation()
    if td.digest(background) != spec["wiki"]["sha256"]:
        raise ValueError("Background checksum differs")
    rows = parquet_rows(source, td.TRAIN_SHA256)
    panel = panels._klue(rows, spec["klue"])
    from pyarrow import parquet

    # Avoid retaining the whole Wikipedia table in memory.
    wanted = {x["wikipedia_id"] for x in spec["wiki"]["documents"]}
    matched: list[Row] = []
    for batch in parquet.ParquetFile(background).iter_batches(
        batch_size=1024, columns=["id", "title", "text"], use_threads=False
    ):
        matched.extend(row for row in batch.to_pylist() if str(row["id"]) in wanted)
    return _add_background(panel, spec, matched)
