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
REPLAY_RANKINGS = panels.LOCK.with_name("rag-chat-replay-rankings.json")
UNUSED_RANKINGS = panels.LOCK.with_name("rag-chat-unused-rankings.json")


# Historical ordered retrieval receipts, independent of the decoder and its scores.
_PRIOR_DIGESTS = {
    "round-1": "f683d045fc3f0a378ea473a9f1707b4a2ea851ab954dfd81b7932971641ee910",
    "round-2": "dc129b2f66fbd928e090fa85f94c39b124a390df1a0e9cce7743d9dfe8de738f",
    "round-3": "e347753ac0a26a927eba2506af4f77a6be60ae54509f14e52c357cfb6f58b118",
    "round-4": "27189793a517523c29efb1817e2a6dda2249edbb81d65ec683069cf1bc8d3989",
}


def _check_prior_rankings(audit: Row, rankings: Row, sources: dict[str, str]) -> set[str]:
    """Use the historical ordered hits, never model accuracy or the new answers."""
    unused: set[str] = set()
    names = ["round-1", "round-2", "round-3"]
    if "round-4" in audit:
        names.append("round-4")
    for name in names:
        previous = reservation()["klue"] if name == "round-4" else panels._round_spec(name, "klue")
        expected = _PRIOR_DIGESTS[name]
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


def _check_replay(key: str, data: Row, record: Row, ranks: list[list[str]], history: Row) -> None:
    """Check the original observed depth before excluding the entire replayed top eight."""
    if td.sha(td.encode(data)) != record["fingerprint"]:
        raise ValueError("Historical inputs differ from the replay")
    if key == "trial":
        for part in ("questions", "corpus"):
            path = f"rag-passage-trial/klue/final/{part}.json"
            if td.sha(td.encode(data[part])) != history[path]:
                raise ValueError("Changed trial inputs")
        observed = [hit[:3] for hit in ranks]
    elif key == "prior-chat":
        registered = json.loads(panels.LOCK.read_bytes())["panels"]["klue"]
        if record["fingerprint"] != registered["fingerprint"]:
            raise ValueError("Changed chat inputs")
        published = json.loads(panels.LOCK.with_name("rag-chat-results.json").read_bytes())
        if record["historical_rank_sha256"] != published["held_out"]["klue"]["ranking_sha256"]:
            raise ValueError("Changed historical chat ranking")
        observed = [[] if i in record["no_search"] else hit for i, hit in enumerate(ranks)]
    else:
        raise ValueError("Unknown replay source")
    if td.sha(td.encode(observed)) != record["historical_rank_sha256"]:
        raise ValueError("Retrieval replay differs from the original observations")


def _check_unused(key: str, data: Row, record: Row, history: Row) -> None:
    """Rebuild each unexecuted holdout, including the original no-answer questions."""
    meta = record["original"]
    if key not in {"final", "replication"} or meta["split"] != "holdout":
        raise ValueError("Expected a held-out archive")
    cases = [
        {
            **q,
            "answerable": label["answerable"],
            "answers": label["answers"],
            "source_ids": [label["source_id"]] if label["answerable"] else [],
        }
        for q, label in zip(data["questions"], data["labels"], strict=True)
    ]
    # The original receipt hashes ordered JSON, with spaces and a final newline.
    reconstructed = {
        "schema_version": meta["schema_version"],
        "trials": meta["trials"],
        "index": meta["index"],
        "model": meta["model"],
        "model_sha256": meta["model_sha256"],
        "cases": cases,
        "documents": data["corpus"],
        "corpus_sha256": meta["corpus_sha256"],
        "dataset": meta["dataset"],
        "split": meta["split"],
    }
    raw = (json.dumps(reconstructed, ensure_ascii=False) + "\n").encode()
    if (
        td.sha(raw) != history[f"rag-growth-01/panels/{key}.json"]
        or td.sha(td.encode(data)) != record["fingerprint"]
        or len(cases) != 36
    ):
        raise ValueError("Unused holdout differs from its original registration")


def _archived_sources(rows: list[Row], lock: Row, *, replay: bool = False) -> set[str]:
    """Reconstruct the older corpora and remove all labelled and ranked articles."""
    holdout = "parent_replay_sha256" in lock
    path = REPLAY_RANKINGS if replay else ARCHIVED_RANKINGS
    raw = (UNUSED_RANKINGS if holdout else path).read_bytes()
    if td.sha(raw) != lock["proof_sha256"]:
        raise ValueError("Changed archived retrieval history")
    history = json.loads(panels.MODEL_LOCK.read_bytes())["history"]
    available: set[str] = set()
    for key, source in json.loads(raw).items():
        record = lock["prior_index"][key]
        data = panels._klue(rows, source)
        docs = set(source["documents"])
        ranks = source["rankings"]
        if holdout:
            _check_unused(key, data, record, history)
        elif replay:
            _check_replay(key, data, record, ranks, history)
        else:
            for part, hash_key in (("corpus", "article_sha256"), ("questions", "question_sha256")):
                pinned = history[record["history"] + "/final." + part + ".json"]
                if record[hash_key] != pinned or td.sha(td.encode(data[part])) != pinned:
                    raise ValueError("Historical panel differs from the registered inputs")
        if (
            len(docs) != 512
            or len(ranks) != len(data["questions"])
            or td.sha(td.encode(ranks))
            != record["ranking_sha256" if replay or holdout else "ordered_sha256"]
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
    if replay or holdout:
        # The previous training and calibration inventory can only remove sources.
        eligible = set(lock["eligible"])
        total, filtered = (601, 301) if holdout else (517, 407)
        if len(available) != total or len(eligible) != filtered or not eligible <= available:
            raise ValueError("Unexpected source in filtered replay pool")
        return eligible
    return available


def _replay_only_sources(rows: list[Row], lock: Row) -> set[str]:
    """Use ranks 2–8 from the replay only. A first hit in any run always disqualifies a source."""
    archived = panels.indexed_reservation("round-7")
    # Validate the pinned raw table against the older corpus, questions and replay first.
    _archived_sources(rows, archived)
    raw = ARCHIVED_RANKINGS.read_bytes()
    if td.sha(raw) != lock["proof_sha256"]:
        raise ValueError("Changed replay-only evidence")
    sources = {row["guid"]: digest(row["context"])[:20] for row in rows}
    replayed: set[str] = set()
    excluded: set[str] = set()
    for key, source in json.loads(raw).items():
        hits = source["rankings"]
        observed = [ranking[:1] for ranking in hits]
        if td.sha(td.encode(observed)) != lock["observed_top1_sha256"][key]:
            raise ValueError("Replay does not match the observed first hits")
        excluded.update(sources[q] for q in source["questions"])
        excluded.update(hit[0] for hit in observed)
        replayed.update(doc for ranking in hits for doc in ranking[1:])
    eligible = replayed - excluded
    if (
        len(eligible) != lock["source_count"]
        or td.sha(td.encode(sorted(eligible))) != lock["source_pool_sha256"]
    ):
        raise ValueError("Changed replay-only source pool")
    return eligible


def _remaining_sources(rows: list[Row], sources: dict[str, str]) -> set[str]:
    """Reconstruct all five historical pools before excluding the already assigned articles."""
    rankings = json.loads(PRIOR_RANKINGS.read_bytes())
    rankings["round-4"] = json.loads(MIXED_RANKING.read_bytes())
    available = _check_prior_rankings(
        panels.indexed_reservation("round-6")["prior_index"], rankings, sources
    )
    for name in ("round-7", "round-8", "round-10"):
        earlier = panels.indexed_reservation(name)
        available.update(_archived_sources(rows, earlier, replay=name in panels.REPLAY_ROUNDS))
    available.update(_replay_only_sources(rows, panels.indexed_reservation("round-12")))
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
    replay_only = name in panels.REPLAY_ONLY_ROUNDS
    if name == panels.INDEXED_TYDI_ROUND:
        # Some unused questions come from the early indexes. Keep the original
        # exclusion of actual hits and question sources in _check_prior_rankings.
        unused = _remaining_sources(rows, sources) - omit
        if (
            len(unused) != lock["source_count"]
            or td.sha(td.encode(sorted(unused))) != lock["source_pool_sha256"]
            or lock["panels"][name]["klue"]["corpus_kind"] != "indexed-union"
        ):
            raise ValueError("Changed union of unseen KLUE question sources")
    elif (
        name == "round-7"
        or name in panels.REPLAY_ROUNDS
        or name in panels.UNUSED_ROUNDS
        or replay_only
    ):
        omit.update(earlier["klue"]["documents"])
        if name != "round-7":
            for number in (1, 2, 3):
                omit.update(panels._round_spec(f"round-{number}", "klue")["documents"])
        if replay_only:
            unused = _replay_only_sources(rows, lock) - omit
        else:
            unused = _archived_sources(rows, lock, replay=name in panels.REPLAY_ROUNDS) - omit
    else:
        rankings = json.loads(PRIOR_RANKINGS.read_bytes())
        if name == "round-6":
            rankings["round-4"] = json.loads(MIXED_RANKING.read_bytes())
        unused = _check_prior_rankings(lock["prior_index"], rankings, sources) - omit
    spec: Row = lock["panels"][name]["klue"]
    chosen = {sources[q] for q in spec["klue"]["questions"]}
    if (
        len(unused)
        != {
            "round-5": 436,
            "round-6": 501,
            "round-7": 286,
            "round-8": 407,
            "round-9": 327,
            "round-10": 301,
            "round-11": 221,
            **{k: 842 - 80 * i for i, k in enumerate(panels.REPLAY_ONLY_ROUNDS)},
            panels.INDEXED_TYDI_ROUND: 1537,
        }[name]
        or (replay_only and spec.get("corpus_kind") != "replay-only")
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
    indexed = spec.get("corpus_kind") in {"indexed-only", "replay-only", "indexed-union"}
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
