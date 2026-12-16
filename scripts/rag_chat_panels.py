"""Rebuild the locked Korean /chat evaluation inputs from two pinned public tables."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts import rag_evidence_holdouts as holdouts
from scripts import rag_evidence_holdouts_verify as audit
from scripts import rag_growth_tydi_ko as td
from scripts.rag_growth_prepare import digest, parquet_rows
from scripts.rag_growth_tydi_ko_transfer_panels import qid, single

Row = dict[str, Any]
LOCK = Path(__file__).resolve().parents[1] / "docs/release-readiness/rag-chat-holdout.json"
MODEL_LOCK = LOCK.with_name("rag-chat-model-panels.json")
MODEL_LOCK_SHA = "455c2f0608652b657c81ad15043e8043587b30b44d01d1317da99bdfd26beaee"
TYDI_RESERVE = LOCK.with_name("rag-chat-model-tydi-reserve.json")
TYDI_RESERVE_SHA = "9397f27b2d0a5cbf9e1c30339edef1fadcb854f86003e10877c581f1ec5172d8"
INDEXED_LOCK = LOCK.with_name("rag-chat-indexed-reserve.json")
INDEXED_SHA = "49ff5b96f408a988bf69eb7a1a79739626a28bd0f5c53e2bf3e689073728c1fa"
INDEXED_NEXT = LOCK.with_name("rag-chat-indexed-reserve-6.json")
INDEXED_NEXT_SHA = "5c9c1e38ea880e3e5fd2c7b7bd9bf57981c672a63db817e94558d126c6dce069"
ARCHIVED_LOCK = LOCK.with_name("rag-chat-archived-reserve.json")
ARCHIVED_SHA = "1224ae1d6e25f82a318f111fa2986f908d596fba78445a01ff0fc6b945e45d5c"
REPLAY_LOCK = LOCK.with_name("rag-chat-replay-reserve.json")
REPLAY_SHA = "2802308509d23dac0d73062dcdb6eb1835e6a2d84a4a5b750dc6146b459027ab"
REPLAY_ROUNDS = ("round-8", "round-9")
UNUSED_LOCK = LOCK.with_name("rag-chat-unused-reserve.json")
UNUSED_SHA = "0ad831866758e6ba08530c41ee7b2f2359c23a2efd508ec5d679ee0415c2564f"
UNUSED_ROUNDS = ("round-10", "round-11")
REPLAY_ONLY_LOCK = LOCK.with_name("rag-chat-replay-only-reserve.json")
REPLAY_ONLY_SHA = "8a852fe55bf078f48c83454953798650de3a32f7307086306b9fbb579eca90fd"
REPLAY_ONLY_ROUNDS = ("round-12", "round-13", "round-14", "round-15")
INDEXED_TYDI_ROUND = "round-16"
INDEXED_TYDI_LOCK = LOCK.with_name("rag-chat-indexed-tydi-reserve.json")
INDEXED_TYDI_SHA = "88ca222cc8e5aabee99f4ceec2eee82f41654c5b0d61589373c84bcd9ed5b163"
INDEXED_ROUNDS = (
    "round-5",
    "round-6",
    "round-7",
    *REPLAY_ROUNDS,
    *UNUSED_ROUNDS,
    *REPLAY_ONLY_ROUNDS,
    INDEXED_TYDI_ROUND,
)


def _klue(rows: list[Row], spec: Row) -> Row:
    by_id = {r["guid"]: r for r in rows}
    articles = {digest(r["context"])[:20]: r for r in rows}
    corpus = [
        {"id": key, "title": articles[key]["title"], "content": articles[key]["context"]}
        for key in spec["documents"]
    ]
    questions, labels = [], []
    for key in spec["questions"]:
        row = by_id[key]
        questions.append({"id": key, "question": row["question"]})
        spans = []
        if not row["is_impossible"]:
            answers = row["answers"]
            for start, text in zip(answers["answer_start"], answers["text"], strict=True):
                span = {"start": start, "end": start + len(text), "text": text}
                if (
                    text
                    and start >= 0
                    and row["context"].startswith(text, start)
                    and span not in spans
                ):
                    spans.append(span)
        labels.append(
            {
                "id": key,
                "answerable": not row["is_impossible"],
                "source_id": digest(row["context"])[:20],
                "spans": spans,
                "answers": sorted({s["text"] for s in spans}),
            }
        )
    audit.labels_klue(questions, labels, corpus, rows)
    return {"corpus": corpus, "questions": questions, "labels": labels}


def _tydi(rows: list[Row], spec: Row, *, single_annotation: bool = False) -> Row:
    by_id = {qid(r): r for r in rows}
    articles = {td.fingerprint(r["document_plaintext"]): r for r in rows}
    asked = {td.fingerprint(by_id[k]["document_plaintext"]): k for k in spec["questions"]}
    corpus, questions, labels, members = [], [], [], []
    for key in spec["documents"]:
        docs, _ = td.passages(articles[key], None)
        corpus.extend(docs)
        members.append(
            {
                "role": "question" if key in asked else "background",
                "case_id": asked.get(key),
                "article_hash": key,
            }
        )
    corpus.sort(key=lambda d: d["id"])
    for key in spec["questions"]:
        row = by_id[key]
        agreement = (single if single_annotation else td.consensus)(row["annotations"])
        if agreement is None:
            raise ValueError("Disputed TyDi annotation")
        _, label = td.passages(row, agreement[1])
        questions.append({"id": key, "question": row["question_text"]})
        labels.append({"id": key, **label})
    audit.labels_tydi(
        questions, labels, corpus, {"articles": members}, rows, single_annotation=single_annotation
    )
    return {"corpus": corpus, "questions": questions, "labels": labels}


def rebuild(dataset: str, source: Path) -> Row:
    """Never silently replace examples or change the evaluation denominator."""
    spec = json.loads(LOCK.read_bytes())["panels"][dataset]
    if dataset == "klue":
        panel = _klue(parquet_rows(source, td.TRAIN_SHA256), spec)
    elif dataset == "tydi":
        panel = _tydi(holdouts.rows_ko(source, td.PARQUET_SHA), spec)
    else:
        raise ValueError("Unknown corpus")
    if td.sha(td.encode(panel)) != spec["fingerprint"]:
        raise ValueError("The reconstructed corpus, questions or labels have changed")
    return panel


def reservation_sha(name: str) -> str:
    if name == INDEXED_TYDI_ROUND:
        return INDEXED_TYDI_SHA
    if name in REPLAY_ONLY_ROUNDS:
        return REPLAY_ONLY_SHA
    if name in UNUSED_ROUNDS:
        return UNUSED_SHA
    if name in REPLAY_ROUNDS:
        return REPLAY_SHA
    if name == "round-7":
        return ARCHIVED_SHA
    if name in INDEXED_ROUNDS:
        return INDEXED_SHA if name == "round-5" else INDEXED_NEXT_SHA
    return TYDI_RESERVE_SHA if name == "round-4" else MODEL_LOCK_SHA


def _original_reservation(*, extended: bool) -> Row:
    raw = MODEL_LOCK.read_bytes()
    if td.sha(raw) != MODEL_LOCK_SHA:
        raise ValueError("The model comparison reservation has changed")
    if extended:
        raw = TYDI_RESERVE.read_bytes()
        if td.sha(raw) != TYDI_RESERVE_SHA or json.loads(raw)["parent_lock"] != MODEL_LOCK_SHA:
            raise ValueError("Changed or unrelated TyDi reservation")
    spec: Row = json.loads(raw)
    return spec


def indexed_reservation(name: str = "round-5") -> Row:
    _original_reservation(extended=True)
    raw = INDEXED_LOCK.read_bytes()
    if td.sha(raw) != INDEXED_SHA:
        raise ValueError("Changed indexed evaluation reservation")
    spec: Row = json.loads(raw)
    if spec["parent_tydi_sha256"] != TYDI_RESERVE_SHA:
        raise ValueError("Unrelated indexed evaluation reservation")
    if name == "round-5":
        return spec
    if name not in INDEXED_ROUNDS:
        raise ValueError("Unknown indexed evaluation")
    raw = INDEXED_NEXT.read_bytes()
    if td.sha(raw) != INDEXED_NEXT_SHA:
        raise ValueError("Changed next indexed reservation")
    latest: Row = json.loads(raw)
    if latest["parent_indexed_sha256"] != INDEXED_SHA:
        raise ValueError("Unrelated next indexed reservation")
    if name == "round-6":
        return latest
    raw = ARCHIVED_LOCK.read_bytes()
    if td.sha(raw) != ARCHIVED_SHA:
        raise ValueError("Changed archived reservation")
    archived: Row = json.loads(raw)
    if archived["parent_next_sha256"] != INDEXED_NEXT_SHA:
        raise ValueError("Unrelated archived reservation")
    if name == "round-7":
        return archived
    raw = REPLAY_LOCK.read_bytes()
    if td.sha(raw) != REPLAY_SHA:
        raise ValueError("Changed replay reservation")
    replay: Row = json.loads(raw)
    if replay["parent_archived_sha256"] != ARCHIVED_SHA:
        raise ValueError("Unrelated replay reservation")
    if name in REPLAY_ROUNDS:
        return replay
    raw = UNUSED_LOCK.read_bytes()
    if td.sha(raw) != UNUSED_SHA:
        raise ValueError("Changed unused reservation")
    unused: Row = json.loads(raw)
    if unused["parent_replay_sha256"] != REPLAY_SHA:
        raise ValueError("Unrelated unused reservation")
    if name in UNUSED_ROUNDS:
        return unused
    raw = REPLAY_ONLY_LOCK.read_bytes()
    if td.sha(raw) != REPLAY_ONLY_SHA:
        raise ValueError("Changed replay-only reservation")
    later: Row = json.loads(raw)
    if (
        later["parent_unused_sha256"] != UNUSED_SHA
        or later["proof_sha256"] != archived["proof_sha256"]
    ):
        raise ValueError("Unrelated replay-only reservation")
    if name in REPLAY_ONLY_ROUNDS:
        return later
    raw = INDEXED_TYDI_LOCK.read_bytes()
    if td.sha(raw) != INDEXED_TYDI_SHA:
        raise ValueError("Changed indexed TyDi reservation")
    union: Row = json.loads(raw)
    if union["parent_replay_only_sha256"] != REPLAY_ONLY_SHA:
        raise ValueError("Unrelated indexed TyDi reservation")
    return union


def _round_spec(name: str, dataset: str) -> Row:
    if name in INDEXED_ROUNDS:
        if dataset != "tydi":
            raise ValueError("Use the mixed loader to verify previously indexed KLUE sources")
        later: Row = indexed_reservation(name)["panels"][name][dataset]
        return later
    datasets = _original_reservation(extended=name == "round-4")["panels"].get(name, {})
    if dataset not in datasets:
        raise ValueError("No independent panel reserved for this dataset and round")
    spec: Row = datasets[dataset]
    return spec


def _shard_members(source: Path, spec: Row) -> list[Row]:
    """Verify each full table, keeping only complete, reserved Korean articles in memory."""
    wanted = set(spec["documents"])
    if len(wanted) != 80 or len(set(spec["questions"])) != 40:
        raise ValueError("Invalid TyDi reservation size")
    rows: list[Row] = []
    for key, expected in sorted(spec["shards"].items(), key=lambda item: int(item[0])):
        path = source / f"train-{int(key):05d}-of-00012.parquet"
        for row in holdouts.rows_ko(path, expected):
            if td.fingerprint(row["document_plaintext"]) in wanted:
                rows.append(row)
    return rows


def _verify_indexed_tydi(spec: Row, panel: Row) -> None:
    """Keep only the seven predeclared background articles, with every original passage."""
    owners = {f"round-{i}": _round_spec(f"round-{i}", "tydi") for i in range(1, 16)}
    previous = {doc for entry in owners.values() for doc in entry["documents"]}
    asked = {q for entry in owners.values() for q in entry["questions"]}
    receipts = spec["indexed_questions"]
    if (
        len(receipts) != 7
        or len({x["article"] for x in receipts}) != 7
        or len({x["question"] for x in receipts}) != 7
        or len({x["title_sha256"] for x in receipts}) != 7
        or set(spec["documents"]) & previous != {x["article"] for x in receipts}
        or set(spec["questions"]) & asked
    ):
        raise ValueError("Unexpected indexed TyDi overlap")
    positives = {x["id"]: x["source_id"] for x in panel["labels"] if x["answerable"]}
    if len(positives) != 20 or len(panel["labels"]) != 40 or len(set(spec["documents"])) != 80:
        raise ValueError("Unexpected indexed TyDi denominator")
    for receipt in receipts:
        prior = receipt["source_round"]
        passages = sorted(
            doc["id"]
            for doc in panel["corpus"]
            if td.fingerprint(doc["title"]) == receipt["title_sha256"]
        )
        if (
            prior not in {f"round-{i}" for i in range(1, 13)}
            or receipt["article"] not in owners[prior]["documents"]
            or positives.get(receipt["question"]) not in passages
            or len(passages) != receipt["passages"]
            or td.sha(td.encode(passages)) != receipt["passages_sha256"]
        ):
            raise ValueError("Indexed TyDi article differs from its receipt")


def rebuild_round(
    name: str, dataset: str, source: Path | None, *, prepared_dir: Path | None = None
) -> Row:
    """Require the same locked content whether rebuilt from the table or loaded locally."""
    if source is not None and prepared_dir is not None:
        raise ValueError("Provide exactly one table or prepared directory")
    spec = _round_spec(name, dataset)
    if prepared_dir is not None:
        panel = {
            key: json.loads((prepared_dir / f"{dataset}.{key}.json").read_bytes())
            for key in ("corpus", "questions", "labels")
        }
    elif source is None:
        raise ValueError("Provide exactly one table or prepared directory")
    elif dataset == "klue":
        panel = _klue(parquet_rows(source, td.TRAIN_SHA256), spec)
    else:
        rows = (
            _shard_members(source, spec)
            if name in REPLAY_ONLY_ROUNDS or name == INDEXED_TYDI_ROUND
            else holdouts.rows_ko(source, spec["sha256"])
        )
        panel = _tydi(rows, spec, single_annotation=True)
    if td.sha(td.encode(panel)) != spec["fingerprint"]:
        raise ValueError("The reconstructed model comparison panel has changed")
    if name == INDEXED_TYDI_ROUND:
        _verify_indexed_tydi(spec, panel)
    return panel
