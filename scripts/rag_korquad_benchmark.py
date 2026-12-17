"""Compare public retrievers on exactly the same Korean paragraphs and reader."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from typing import Any

from app.modules.core.evaluation.playground_search import Index, Passage, _terms
from scripts.rag_framework_benchmark import ROOT, SPEC, retrievers
from scripts.rag_growth_ko_eval import checked_span, grade, write_new
from scripts.rag_growth_local import file_sha256, json_sha256
from scripts.rag_growth_tydi_ko import encode, sha

PANEL_SHA256 = "a7ec77c9c1ed0e351ff5574e05e50c1c7969b3d4408bcf5252c52dae2d64e14d"
ENGINES = ("onerag", "langchain_bm25", "llamaindex_bm25")
Row = dict[str, Any]


def load_panel(path: Path) -> Row:
    data: Row = json.loads(path.read_bytes())
    if sha(encode(data)) != PANEL_SHA256:
        raise ValueError("Unexpected KorQuAD panel or changed ordering")
    return data


def ranking_code() -> str:
    value: str = json_sha256({name: file_sha256(ROOT / name) for name in (
        "scripts/rag_korquad_benchmark.py", "scripts/rag_korquad_panel.py",
        "scripts/rag_framework_benchmark.py", "app/modules/core/evaluation/playground_search.py",
        "app/modules/core/evaluation/playground.py",
    )})
    return value


def retrieve_panel(docs: list[Row], questions: list[Row]) -> Row:
    # Whole paragraphs only. Give each engine the same Korean terms and title.
    passages = []
    counts: Counter[str] = Counter()
    for doc in docs:
        terms = _terms(doc["content"], True)
        context = _terms(doc["title"], True) - terms
        counts.update(terms | context)
        passages.append(Passage(doc["id"], 0, doc["content"], terms, None, False, context))
    engines = retrievers(Index(passages, counts))
    results = {
        name: [[docs[i]["id"] for i in engine(q["question"])] for q in questions]
        for name, engine in engines.items()
    }
    pins = (ROOT / "scripts/requirements-rag-frameworks.txt").read_text().splitlines()
    return {"panel_sha256": PANEL_SHA256, "code_sha256": ranking_code(),
            "versions": {s.split("==")[0]: version(s.split("==")[0]) for s in pins if "==" in s},
            "rankings": results, "rankings_sha256": json_sha256(results),
            "question_ids": [q["id"] for q in questions]}


def document_search(docs: list[Row], questions: list[Row]) -> list[list[str]]:
    """Use the native chat index and tokenizer in the local reader environment."""
    from scripts.rag_growth_local import Corpus

    index = Corpus(docs).index
    index.prefer_exact_mentions = True
    return [[hit["id"] for hit in index.search(q["question"], SPEC.top_k)] for q in questions]


def evaluate(
    panel: Row, receipt: Row, reader: Callable[[str, list[Row]], Row | None],
    *, include_document: bool = False,
) -> Row:
    questions = panel["questions"]
    docs = {doc["id"]: doc for doc in panel["corpus"]}
    bodies = {doc["id"]: doc["content"] for doc in panel["corpus"]}
    ranks = receipt["rankings"]
    if (receipt["panel_sha256"] != PANEL_SHA256 or receipt["code_sha256"] != ranking_code()
            or receipt["question_ids"] != [q["id"] for q in questions]
            or receipt["rankings_sha256"] != json_sha256(ranks) or set(ranks) != set(ENGINES)):
        raise ValueError("Changed ranking inputs, question order or retrievers")
    names: tuple[str, ...] = ENGINES
    if include_document:
        names = (*ENGINES, "onerag_document")
        ranks = {**ranks, "onerag_document": document_search(panel["corpus"], questions)}
    for ranked in ranks.values():
        if not isinstance(ranked, list) or len(ranked) != len(questions) or any(
            not isinstance(ids, list) or len(ids) > SPEC.top_k or len(set(ids)) != len(ids)
            or not set(ids) <= docs.keys() for ids in ranked
        ):
            raise ValueError("Missing, duplicate or unknown ranking results")
    rows: dict[str, list[Row]] = {name: [] for name in names}
    for i, q in enumerate(questions):
        pos = i % len(names)
        for name in names[pos:] + names[:pos]:
            ids = ranks[name][i]
            row: Row = {"id": q["id"], "retrieved": ids}
            if ids:
                result = reader(q["question"], [dict(docs[k]) for k in ids])
                if result is None:
                    row["status"] = "abstained"
                else:
                    row = {**result, **row, "status": "answered"}
                    if not checked_span(row, bodies):
                        raise ValueError("Reader returned an invalid citation")
            else:
                # Do not credit missing search results as successful abstentions.
                row.update(status="error", error="no_retrieval")
            rows[name].append(row)
    totals = {}
    labels = panel["labels"]
    for name, predictions in rows.items():
        stats = grade(predictions, labels, panel["corpus"])["summary"]
        totals[name] = {
            "top1": sum(y["answerable"] and y["source_id"] in r["retrieved"][:1]
                        for y, r in zip(labels, predictions, strict=True)),
            "top3": stats["answerable_reference_retrieved"]["correct"],
            "grounded": stats["answerable"]["correct"],
            "abstained": stats["unanswerable"]["correct"],
            "missing_positive": sum(y["answerable"] and not r["retrieved"]
                                    for y, r in zip(labels, predictions, strict=True)),
            "missing_negative": sum(not y["answerable"] and not r["retrieved"]
                                    for y, r in zip(labels, predictions, strict=True)),
            "statuses": stats["statuses"],
        }
    return {"scope": "korquad2_paragraph_transfer", "panel_sha256": PANEL_SHA256,
            "top_k": SPEC.top_k, "answerable": sum(y["answerable"] for y in labels),
            "unanswerable": sum(not y["answerable"] for y in labels),
            "rankings_sha256": json_sha256(ranks), "versions": receipt["versions"],
            "shared_terms_rankings_sha256": receipt["rankings_sha256"],
            "ranking_code_sha256": receipt["code_sha256"], "totals": totals}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-panel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rankings", type=Path, help="Score the separate retrieval run")
    parser.add_argument("--reader-dir", type=Path)
    parser.add_argument("--verifier-dir", type=Path)
    parser.add_argument("--device", choices=("cpu", "mps", "cuda"), default="cpu")
    parser.add_argument("--mlx-encoder", action="store_true")
    parser.add_argument("--document-search", action="store_true", help="Add native OneRAG BM25 at scoring time")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output file")
    os.environ.update(LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false",
                      PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    panel = load_panel(args.private_panel)
    if not args.rankings:
        if args.reader_dir or args.verifier_dir or args.mlx_encoder or args.document_search:
            parser.error("Only pass reader options when scoring --rankings")
        result = retrieve_panel(panel["corpus"], panel["questions"])
    else:
        if not args.reader_dir or not args.verifier_dir:
            parser.error("Provide both local reader and verifier directories")
        from app.modules.core.agent.extractive_reader import (
            ExtractiveReaderConfig,
            _checked_korean_span,
        )
        from scripts.rag_chat_benchmark import code_hash, encoder_device, model_files

        profile = ExtractiveReaderConfig(
            implementation="ko_encoder", evidence_policy="checked_korean_span", top_k=SPEC.top_k,
            model_dir=str(args.reader_dir.resolve()), sufficiency_model_dir=str(args.verifier_dir.resolve()),
            device=encoder_device(args.device, args.mlx_encoder),
        )
        revision = code_hash()
        result = evaluate(panel, json.loads(args.rankings.read_bytes()),
                          lambda q, docs: _checked_korean_span(profile, q, docs),
                          include_document=args.document_search)
        if args.document_search:
            result["versions"]["kiwipiepy"] = version("kiwipiepy")
        result.update(reader="checked_korean_span", device=profile.device, reader_code_sha256=revision,
                      reader_files=model_files(args.reader_dir), verifier_files=model_files(args.verifier_dir))
        if revision != code_hash():
            raise ValueError("Reader changed during evaluation")
    write_new(args.output, result)
    print(json.dumps(result.get("totals", result["rankings_sha256"])))


if __name__ == "__main__":
    main()
