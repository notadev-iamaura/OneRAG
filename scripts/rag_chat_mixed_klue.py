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


PRIOR_RANKINGS = panels.LOCK.with_name("rag-chat-prior-rankings.json")
MIXED_RANKING = panels.LOCK.with_name("rag-chat-prior-rankings-4.json")
ARCHIVED_RANKINGS = panels.LOCK.with_name("rag-chat-archived-rankings.json")


def _check_prior_rankings(audit: Row, rankings: Row, sources: dict[str, str]) -> set[str]:
    """Use the historical ordered hits, never model accuracy or the new answers."""
    unused: set[str] = set()
    names = ["round-1", "round-2", "round-3"]
    if "round-4" in audit:
        names.append("round-4")
    for name in names:
        if name == "round-4":
            previous = reservation()["klue"]
            published = json.loads(
                panels.LOCK.with_name("rag-chat-model-round-4-klue.json").read_bytes()
            )
            expected = published["ranking_sha256"]
        else:
            previous = panels._round_spec(name, "klue")
            published = json.loads(
                panels.LOCK.with_name(f"rag-chat-model-{name}.json").read_bytes()
            )
            expected = published["panels"]["klue"]["ranking"]
        observed = rankings[name]
        receipt = audit[name]
        checksum = td.sha(td.encode(observed))
        if (
            checksum != receipt["ranking_sha256"]
            or checksum != expected
            or len(observed) != len(previous["questions"])
        ):
            raise ValueError("Changed historical retrieval rankings")
        asked = {sources[q] for q in previous["questions"]}
        returned = {doc for hits in observed for doc in hits}
        eligible = set(previous["documents"]) - asked - returned
        if (
            len(eligible) != receipt["count"]
            or td.sha(td.encode(sorted(eligible))) != receipt["never_returned_sha256"]
        ):
            raise ValueError("Changed set of previously indexed articles")
        unused.update(eligible)
    return unused


def _archived_sources(rows: list[Row], lock: Row) -> set[str]:
    """Reconstruct the older corpora and remove all labelled and ranked articles."""
    raw = ARCHIVED_RANKINGS.read_bytes()
    if td.sha(raw) != lock["proof_sha256"]:
        raise ValueError("Changed archived retrieval history")
    history = json.loads(panels.MODEL_LOCK.read_bytes())["history"]
    available: set[str] = set()
    for key, source in json.loads(raw).items():
        record = lock["prior_index"][key]
        data = panels._klue(rows, source)
        for part, hash_key in (("corpus", "article_sha256"), ("questions", "question_sha256")):
            pinned = history[record["history"] + "/final." + part + ".json"]
            if record[hash_key] != pinned or td.sha(td.encode(data[part])) != pinned:
                raise ValueError("Historical panel differs from the registered inputs")
        docs = set(source["documents"])
        ranks = source["rankings"]
        if (
            len(docs) != 512
            or len(ranks) != len(data["questions"])
            or td.sha(td.encode(ranks)) != record["ordered_sha256"]
            or any(not 0 < len(hit) == len(set(hit)) <= 8 or not set(hit) <= docs for hit in ranks)
        ):
            raise ValueError("Invalid archived retrieval history")
        unused = docs - {y["source_id"] for y in data["labels"]} - {x for hit in ranks for x in hit}
        if (
            len(unused) != record["count"]
            or td.sha(td.encode(sorted(unused))) != record["unreturned_sha256"]
            or available.intersection(unused)
        ):
            raise ValueError("Changed archived article pool")
        available.update(unused)
    return available


def _indexed_spec(rows: list[Row], earlier: Row, name: str) -> Row:
    first = panels.indexed_reservation()
    if first["parent_mixed_sha256"] != MIXED_SHA:
        raise ValueError("Unrelated KLUE reservation")
    lock = panels.indexed_reservation(name)
    sources = {row["guid"]: digest(row["context"])[:20] for row in rows}
    omit = {v["id"] for v in earlier["wiki"]["documents"]}
    for previous in panels.INDEXED_ROUNDS[: panels.INDEXED_ROUNDS.index(name)]:
        prior = panels.indexed_reservation(previous)["panels"][previous]["klue"]
        omit.update(prior["klue"]["documents"])
        omit.update(v["id"] for v in prior["wiki"]["documents"])
    if name == "round-7":
        omit.update(earlier["klue"]["documents"])
        unused = _archived_sources(rows, lock) - omit
    else:
        rankings = json.loads(PRIOR_RANKINGS.read_bytes())
        if name == "round-6":
            rankings["round-4"] = json.loads(MIXED_RANKING.read_bytes())
        unused = _check_prior_rankings(lock["prior_index"], rankings, sources) - omit
    spec: Row = lock["panels"][name]["klue"]
    chosen = {sources[q] for q in spec["klue"]["questions"]}
    if (
        len(unused) != {"round-5": 436, "round-6": 501, "round-7": 286}[name]
        or len(chosen) != 80
        or not chosen.issubset(unused)
        or chosen != set(spec["klue"]["documents"])
        or not omit.isdisjoint(v["id"] for v in spec["wiki"]["documents"])
    ):
        raise ValueError("Indexed evaluation overlaps previous evidence")
    return spec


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
    indexed = spec.get("corpus_kind") == "indexed-only"
    if (
        len(questions) != 80
        or set(assignments) != questions
        or max(assignments.values()) > (8 if indexed else 2)
        or len(original) != (80 if indexed else 405)
        or len(articles) != 512 - len(original)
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


def mixed_panel(source: Path, background: Path, *, round_name: str = "mixed-4") -> Row:
    earlier = reservation()
    if td.digest(background) != earlier["wiki"]["sha256"]:
        raise ValueError("Background checksum differs")
    rows = parquet_rows(source, td.TRAIN_SHA256)
    spec = earlier if round_name == "mixed-4" else _indexed_spec(rows, earlier, round_name)
    if spec["wiki"]["sha256"] != earlier["wiki"]["sha256"]:
        raise ValueError("Unexpected Wikipedia table")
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
