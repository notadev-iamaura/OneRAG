"""Score two Korean document QA policies through the non-streaming /chat route."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from math import ceil
from pathlib import Path
from statistics import median
from typing import Any

from scripts.rag_chat_mixed_klue import MIXED_SHA, mixed_panel
from scripts.rag_chat_panels import INDEXED_ROUNDS, LOCK, rebuild, rebuild_round, reservation_sha
from scripts.rag_evidence_product_smoke import chat_client
from scripts.rag_growth_ko_eval import checked_span, grade, write_new
from scripts.rag_growth_local import Corpus, agent_sha256, file_sha256
from scripts.rag_growth_profile import EncoderOnly, PublicArticleRetriever
from scripts.rag_growth_tydi_ko import encode, sha

Row = dict[str, Any]
POLICIES = ("original", "checked_korean_span")


def response_row(body: Row, hit: Row, question: str, top_k: int) -> Row:
    """Score only the answer and citation that made it into the HTTP response."""
    metadata, sources = body["metadata"], body["sources"]
    ids = hit["ids"]
    if (
        metadata["mode"] != "agent"
        or metadata["success"] is not True
        or "search_weaviate" not in metadata["tools_used"]
        or hit["query"] != question
        or not ids
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("The document search did not complete")
    row = {"retrieved": ids[:top_k], "tool_retrieved": ids}
    if (
        metadata["grounding_status"] == "insufficient"
        and sources == []
        and body["answer"] == "근거 부족"
    ):
        return {**row, "status": "abstained"}
    if (
        metadata["grounding_status"] != "verified_quotes"
        or not isinstance(sources, list)
        or len(sources) != 1
    ):
        raise ValueError("Expected one verified source")
    source = sources[0]
    detail = source["additional_metadata"]
    quotes = detail["cited_sentences"]
    if (
        detail["offset_basis"] != "retrieved_chunk"
        or detail["offset_unit"] != "unicode_codepoint"
        or not isinstance(quotes, list)
        or len(quotes) != 1
    ):
        raise ValueError("Missing unambiguous original quote")
    source_id = source["document_id"]
    if source_id is None:
        # A public corpus hash can resemble PII. Require an exact, unique match
        # to the production opaque identifier for a hit in this very request.
        from app.api.services.source_contract import public_source_identifier

        public_id = source.get("source_id")
        if not isinstance(public_id, str) or not public_id.startswith("ref_"):
            raise ValueError("Missing source identifier")
        (source_id,) = (
            key
            for key in ids[:top_k]
            if key != public_id and public_source_identifier(key) == public_id
        )
    answer = {
        **row,
        "status": "answered",
        "source_id": source_id,
        "answer": body["answer"],
        "start": detail["answer_start"],
        "end": detail["answer_end"],
        "quote": quotes[0],
        "quote_start": detail["quote_start"],
        "quote_end": detail["quote_end"],
    }
    if not checked_span(answer, hit["content"]):
        raise ValueError("Answer or citation is not a span of a retrieved chunk")
    return answer


async def predict(reader: Row, retriever: Any, questions: list[Row]) -> list[Row]:
    rows = []
    async with chat_client(reader, EncoderOnly(), retriever) as (client, observed, session):
        for item in questions:
            question = item["question"]
            observed.calls.clear()
            started = time.monotonic()
            try:
                response = await client.post("/chat", json={"message": question, "use_agent": True})
                response.raise_for_status()
                body = response.json()
                if session.messages[body["session_id"]] != [
                    {"user": question, "assistant": body["answer"]}
                ]:
                    raise ValueError("Session and returned answer disagree")
                (hit,) = observed.calls
                row = response_row(body, hit, question, reader["top_k"])
            except Exception as exc:
                # Include errors in the denominator and keep raw questions out of the receipt.
                ids = observed.calls[0]["ids"] if observed.calls else []
                row = {
                    "status": "error",
                    "retrieved": [],
                    "tool_retrieved": ids,
                    "error": type(exc).__name__ if ids else "no_retrieval",
                }
            rows.append(
                {
                    "id": item["id"],
                    **row,
                    "latency_ms": round((time.monotonic() - started) * 1000, 2),
                }
            )
            if len(rows) % 10 == 0:
                print(reader["evidence_policy"], len(rows), "/", len(questions), flush=True)
    return rows


def paired_report(panel: Row, control: list[Row], candidate: list[Row]) -> Row:
    ordered = [item["id"] for item in panel["questions"]]
    if any([r["id"] for r in group] != ordered for group in (control, candidate)):
        raise ValueError("Question order or count differs")
    if any(
        a["tool_retrieved"] != b["tool_retrieved"] for a, b in zip(control, candidate, strict=True)
    ):
        raise ValueError("The two arms did not receive identical retrieval results")
    grades = [grade(rows, panel["labels"], panel["corpus"]) for rows in (control, candidate)]
    old, new = grades
    changes = {}
    for key, positive in (("answerable", True), ("unanswerable", False)):
        pairs = [
            (a["correct"], b["correct"])
            for a, b in zip(old["outcomes"], new["outcomes"], strict=True)
            if a["answerable"] == positive
        ]
        changes[key] = {"gained": pairs.count((False, True)), "lost": pairs.count((True, False))}
    return {
        "counts": {k: len(v) for k, v in panel.items()},
        "ranking_sha256": sha(encode([row["tool_retrieved"] for row in control])),
        "baseline": old["summary"],
        "candidate": new["summary"],
        "changes": changes,
        "no_retrieval": sum(not row["tool_retrieved"] for row in control),
    }


def model_files(directory: Path) -> dict[str, str]:
    return {
        f.name: file_sha256(f)
        for f in sorted(directory.iterdir())
        if f.is_file() and f.suffix in {".safetensors", ".json", ".model", ".txt"}
    }


def benchmark_panel(
    dataset: str, source: Path, *, round_name: str | None = None, wiki_source: Path | None = None
) -> tuple[Row, str]:
    """Require pinned inputs and distinguish the original validation panel from train replays."""
    if round_name is None:
        if wiki_source is not None:
            raise ValueError("Unexpected Wikipedia background for the original benchmark")
        return rebuild(dataset, source), file_sha256(LOCK)
    if dataset == "klue" and round_name in ("round-4", *INDEXED_ROUNDS):
        if wiki_source is None:
            raise ValueError("Mixed KLUE requires a Wikipedia background table")
        name = "mixed-4" if round_name == "round-4" else round_name
        panel = mixed_panel(source, wiki_source, round_name=name)
        return panel, MIXED_SHA if name == "mixed-4" else reservation_sha(name)
    if wiki_source is not None:
        raise ValueError("Wikipedia background is only valid for mixed KLUE")
    return rebuild_round(round_name, dataset, source), reservation_sha(round_name)


def code_hash() -> str:
    """Bind each receipt to the code that loaded, searched, answered and graded the panel."""
    root = Path(__file__).resolve().parents[1]
    files = (
        "scripts/rag_chat_benchmark.py",
        "scripts/rag_chat_panels.py",
        "scripts/rag_chat_mixed_klue.py",
        "scripts/rag_evidence_holdouts.py",
        "scripts/rag_evidence_holdouts_verify.py",
        "scripts/rag_evidence_product_smoke.py",
        "scripts/rag_growth_gate.py",
        "scripts/rag_growth_ko_eval.py",
        "scripts/rag_growth_local.py",
        "scripts/rag_growth_profile.py",
        "scripts/rag_growth_tydi_ko.py",
        "scripts/rag_growth_tydi_ko_transfer_panels.py",
        "app/config/routing_rules_v2.yaml",
        "app/api/services/source_contract.py",
        "app/api/services/pipeline/generation_stage.py",
        "app/api/services/chat_service.py",
        "app/modules/core/agent/extractive_reader.py",
        "app/modules/core/privacy/masker.py",
        "app/modules/core/routing/rule_manager.py",
        "app/modules/core/routing/rule_based_router.py",
        "app/modules/core/retrieval/bm25_engine/index.py",
        "app/modules/core/retrieval/bm25_engine/linked_titles.py",
        "app/modules/core/retrieval/bm25_engine/tokenizer.py",
        "app/modules/core/retrieval/retrievers/korean_hybrid_passage.py",
        "app/modules/core/retrieval/retrievers/local_span_retriever.py",
        "app/modules/core/generation/korean_span_reader.py",
        "app/modules/core/generation/korean_evidence_selection.py",
        "app/modules/core/generation/korean_evidence_safety.py",
        "app/modules/core/generation/korean_corroborated_evidence.py",
        "app/modules/core/generation/korean_mlx_encoder.py",
        "app/modules/core/generation/passage_sufficiency.py",
    )
    digests = {key: file_sha256(root / key) for key in files}
    return str(sha(encode({"agent": agent_sha256(), "files": digests})))


def latency(rows: list[Row]) -> Row:
    times = sorted(row["latency_ms"] for row in rows)
    return {"median_ms": round(median(times), 2), "p95_ms": times[ceil(0.95 * len(times)) - 1]}


def passes(report: Row) -> bool:
    """Never trade one stratum for the other or round a near miss up to 80%."""
    old, new = report["baseline"], report["candidate"]
    for group in ("answerable", "unanswerable"):
        n, correct = old[group]["n"], new[group]["correct"]
        if n <= 0 or new[group]["n"] != n or 5 * correct < 4 * n or correct < old[group]["correct"]:
            return False
    return bool(new["statuses"].get("error", 0) <= old["statuses"].get("error", 0))


def encoder_device(device: str, mlx_encoder: bool) -> str:
    """The retrieval backend stays fixed when comparing reader implementations."""
    if not mlx_encoder:
        return device
    if device != "mps":
        raise ValueError("--mlx-encoder requires --device mps")
    from app.modules.core.generation.korean_mlx_encoder import require_metal

    require_metal()
    return "mlx"


async def run(args: argparse.Namespace) -> Row:
    backend = encoder_device(args.device, args.mlx_encoder)
    revision = code_hash()
    panel, lock_sha = benchmark_panel(
        args.dataset, args.source, round_name=args.round, wiki_source=args.wiki_source
    )
    docs = panel["corpus"]
    models = {"reader": model_files(args.reader_dir), "verifier": model_files(args.verifier_dir)}
    if args.dataset == "tydi":
        from app.modules.core.retrieval.retrievers.korean_hybrid_passage import (
            KoreanHybridPassageRetriever,
        )

        models["embedding"] = model_files(args.embedding_dir)
        retriever = KoreanHybridPassageRetriever(docs, args.embedding_dir, device=args.device)
        top_k = 3
    else:
        retriever = PublicArticleRetriever(Corpus(docs), {d["id"]: d["content"] for d in docs})
        retriever.corpus.index.prefer_exact_mentions = args.prefer_exact_mentions
        top_k = 1
    reader = {
        "implementation": "ko_encoder",
        "device": backend,
        "top_k": top_k,
        "model_dir": str(args.reader_dir.resolve()),
        "sufficiency_model_dir": str(args.verifier_dir.resolve()),
    }
    arms = []
    for policy in POLICIES:
        rows = await predict({**reader, "evidence_policy": policy}, retriever, panel["questions"])
        arms.append(rows)
        if args.details:
            write_new(args.details / f"{args.dataset}.{policy}.json", rows)
    if revision != code_hash():
        raise ValueError("Benchmark code changed during inference")
    report = paired_report(panel, *arms)
    return {
        "dataset": args.dataset,
        "round": args.round,
        "code_sha256": revision,
        "scope": "regression" if args.round else "original",
        "prefer_exact_mentions": args.prefer_exact_mentions,
        "latency": {name: latency(rows) for name, rows in zip(POLICIES, arms, strict=True)},
        "quality_gate": passes(report) and not any(
            report[key]["statuses"].get("error", 0) for key in ("baseline", "candidate")
        ),
        "device": args.device,
        "encoder_backend": backend,
        "top_k": top_k,
        "policies": list(POLICIES),
        "weights": models,
        "panel_sha256": sha(encode(panel)),
        "lock_sha256": lock_sha,
        "benchmark_sha256": file_sha256(Path(__file__)),
        **report,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=("klue", "tydi"), required=True)
    parser.add_argument("--round", choices=[f"round-{i}" for i in range(1, 17)])
    parser.add_argument("--wiki-source", type=Path, help="Pinned background for KLUE rounds 4–16")
    parser.add_argument("--prefer-exact-mentions", action="store_true", help="Both KLUE arms only")
    for key in ("source", "reader-dir", "verifier-dir", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--embedding-dir", type=Path)
    parser.add_argument("--mlx-encoder", action="store_true", help="Experimental Apple GPU FP16 reader and verifier")
    parser.add_argument("--device", default="cpu", choices=("cpu", "mps", "cuda"))
    parser.add_argument(
        "--details", type=Path, help="Optional private directory for answers and excerpts"
    )
    args = parser.parse_args()
    if args.mlx_encoder and args.device != "mps":
        parser.error("--mlx-encoder requires --device mps")
    mixed = args.dataset == "klue" and args.round in ("round-4", *INDEXED_ROUNDS)
    if mixed != (args.wiki_source is not None):
        parser.error("Provide --wiki-source exactly for KLUE rounds 4–16")
    if args.dataset != "klue" and args.prefer_exact_mentions:
        parser.error("--prefer-exact-mentions requires KLUE")
    if args.dataset == "tydi" and not args.embedding_dir:
        parser.error("Provide a local E5 directory for TyDi")
    if args.output.exists() or (
        args.details and any((args.details / f"{args.dataset}.{p}.json").exists() for p in POLICIES)
    ):
        parser.error("Choose new result paths")
    os.environ.update(
        ENVIRONMENT="test",
        LANGFUSE_ENABLED="false",
        PYTHON_DOTENV_DISABLED="1",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
    )
    report = asyncio.run(run(args))
    write_new(args.output, report)
    print(json.dumps(report["candidate"], indent=2))
    if any(report[key]["statuses"].get("error", 0) for key in ("baseline", "candidate")):
        return 2
    passed = report["quality_gate"] if args.round else report["candidate"]["both_at_least_80"]
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
