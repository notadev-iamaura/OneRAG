"""Freeze a separate Korean transfer test from the KorQuAD 2 development split."""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from scripts.rag_chat_mixed_klue import reservation
from scripts.rag_chat_panels import indexed_reservation
from scripts.rag_growth_ko_eval import write_new
from scripts.rag_growth_prepare import TRAIN_SHA256
from scripts.rag_growth_tydi_ko import digest, encode, sha

Row = dict[str, Any]
SEED = "onerag-korquad2-transfer-v2"
PINS = {
    "kor2": "9649925b18ebc83b0ec86f37749afecb6bc25fc3c82cca7ddc699d0d65a54254",
    "kor1train": "520abefa475957e71c926dbcf8237278739c7023a1148a6638b7cb0ccb114064",
    "kor1dev": "4732cad76e6361b829eb0c5f6a7a08455c4cb343a1a1fab040d1c9c033c17811",
    "klueval": "f576c924f471702a6fa3369d314bea2e47545c56736f371a2adb90ed15913738",
    "tydival": "2e9557a6ea4bfd65f381c64b91122c90554e4b00f86e15a8b4f1353be1c81510",
    "kor2part1": "577c965f87b0961b3c18f1674745c09b6ae4a4f719f7e0c7956fbd1e94ca7f16",
    "kor2part2": "53431f7cd5780419421491783f156a283fa2be347fba3ba8efd635047c12a30f",
    "kor2part3": "b4132ddbc297382c17c16570142012e9b0a4343f457dd2ad6ccc210e826ea773",
    "kor2part4": "6c0bb1abad967d86a814e34e441d4e56fe973ae17860de9ae9703d237eda80c0",
}
_PARAGRAPH = re.compile(r"<p>(.*?)</p>", re.S)
_TAG = re.compile(r"<[^>]+>")


def key(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def order(text: str) -> str:
    value: str = sha(f"{SEED}/{text}".encode())
    return value


def files() -> dict[str, str]:
    shards = indexed_reservation("round-16")["panels"]["round-16"]["tydi"]["shards"]
    selected = {f"train-{n:05d}-of-00012": shards[str(n)] for n in range(2, 12)}
    return {**PINS, **selected, "klue": TRAIN_SHA256, "wiki": reservation()["wiki"]["sha256"]}


def rows(path: Path, *columns: str) -> Iterator[Row]:
    from pyarrow import parquet

    batches = parquet.ParquetFile(path).iter_batches(
        batch_size=96, columns=list(columns), use_threads=False
    )
    for batch in batches:
        yield from batch.to_pylist()


def exclusions(paths: dict[str, Path]) -> set[str]:
    seen: set[str] = set()
    for name in ("kor1train", "kor1dev", "klue", "klueval"):
        for r in rows(paths[name], "title", "question"):
            seen.update((key(r["title"]), key(r["question"])))
    for name, path in paths.items():
        if name == "tydival" or name.startswith("train-"):
            for r in rows(path, "language", "document_title", "question_text"):
                if r["language"] == "korean":
                    seen.update((key(r["document_title"]), key(r["question_text"])))
    seen.update(key(r["title"]) for r in rows(paths["wiki"], "title"))
    return seen


def paragraph(row: Row) -> Row | None:
    """Keep an entire paragraph, retaining an exact mapping for its one literal span."""
    html, answer = row["context"], row["answer"]
    start, text = answer["answer_start"], answer["text"]
    if not 2 <= len(key(text)) <= 40 or re.search("[<>\r\n]", text):
        return None
    if start < 0 or not html.startswith(text, start):
        raise ValueError("Source answer offsets changed")
    for match in _PARAGRAPH.finditer(html):
        if not match.start(1) <= start < start + len(text) <= match.end(1):
            continue
        raw = match[1]
        content = _TAG.sub("", raw)
        offset = len(_TAG.sub("", raw[:start - match.start(1)]))
        if not 45 <= len(content) <= 720 or content.count(text) != 1:
            continue
        if not content.startswith(text, offset) or "<" in content or ">" in content:
            continue
        return {
            "question": row["question"], "id": order(str(row["id"])), "title": row["title"],
            "content": content, "span": {"start": offset, "end": offset + len(text), "text": text},
        }
    return None


def build(source: Iterable[Row], excluded: set[str], count: int = 40) -> Row:
    """Match two official questions per title. Withhold the second question's paragraph."""
    grouped: dict[str, list[Row]] = defaultdict(list)
    for row in source:
        title = key(row["title"])
        if not title or title in excluded or key(row["question"]) in excluded:
            continue
        if item := paragraph(row):
            grouped[title].append(item)
    groups = [sorted(grouped[t], key=lambda r: r["id"]) for t in sorted(grouped, key=order)]
    docs: list[Row] = []
    cases: list[tuple[Row, Row]] = []
    used: set[str] = set()
    held: set[str] = set()
    indexed: set[str] = set()

    def index(entry: Row) -> str:
        uid = order(entry["title"] + "\n" + entry["content"])
        docs.append({"id": uid, "title": entry["title"], "content": entry["content"]})
        indexed.update((key(entry["title"]), key(entry["content"])))
        return uid

    for group in groups:
        if len(cases) == 2 * count:
            break
        for a in group:
            if key(a["question"]) in used or key(a["content"]) in indexed:
                continue
            incoming = {key(a["title"]), key(a["content"])}
            if any(x in t for x in held for t in incoming):
                continue
            for b in group:
                miss = key(b["span"]["text"])
                if key(b["question"]) in used | {key(a["question"])} or miss in key(b["question"]):
                    continue
                if any(miss in t for t in indexed | incoming):
                    continue
                uid = index(a)
                held.add(miss)
                for item, positive in ((a, True), (b, False)):
                    used.add(key(item["question"]))
                    cases.append((
                        {"id": item["id"], "question": item["question"]},
                        {"id": item["id"], "source_id": uid, "answerable": positive,
                         "spans": [item["span"]] if positive else [],
                         "answers": [item["span"]["text"]] if positive else []},
                    ))
                break
            else:
                continue
            break
    for group in groups:
        if len(docs) == 2 * count:
            break
        entry = group[0]
        fields = {key(entry["title"]), key(entry["content"])}
        if not fields.intersection(indexed) and not any(x in t for x in held for t in fields):
            index(entry)
    if (count < 1 or len(cases) != 2 * count or len(docs) != 2 * count
            or len({q["id"] for q, _ in cases}) != len(cases)):
        raise ValueError("Insufficient distinct, eligible pairs or background")
    cases.sort(key=lambda pair: pair[0]["id"])
    return {"corpus": sorted(docs, key=lambda x: x["id"]),
            "questions": [q for q, _ in cases], "labels": [y for _, y in cases]}


def prepare(root: Path) -> Row:
    pins = files()
    paths = {name: root / f"{name}.parquet" for name in pins}
    for name, path in paths.items():
        if digest(path) != pins[name]:
            raise ValueError(f"Changed source file {name}")
    blocked = exclusions(paths)
    source = (r for name in sorted(paths) if name.startswith("kor2")
              for r in rows(paths[name], "title", "id", "context", "question", "answer"))
    return build(source, blocked)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", required=True, type=Path)
    parser.add_argument("--private-panel", required=True, type=Path)
    args = parser.parse_args()
    panel = prepare(args.sources)
    write_new(args.private_panel, panel)
    print(json.dumps({"panel_sha256": sha(encode(panel)), "source_set_sha256": sha(encode(files())),
                      "questions": len(panel["questions"]), "documents": len(panel["corpus"])}))


if __name__ == "__main__":
    main()
