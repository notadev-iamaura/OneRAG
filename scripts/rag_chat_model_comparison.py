"""Compare a pinned local GGUF and the checked Korean encoder on a locked /chat panel."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from math import ceil
from pathlib import Path
from statistics import median
from typing import Any

from scripts.rag_chat_benchmark import model_files, paired_report, predict
from scripts.rag_chat_mixed_klue import MIXED_SHA, mixed_panel
from scripts.rag_chat_panels import INDEXED_ROUNDS, rebuild_round, reservation_sha
from scripts.rag_evidence_product_smoke import generation
from scripts.rag_growth_ko_eval import grade, write_new
from scripts.rag_growth_local import Corpus, agent_sha256, file_sha256
from scripts.rag_growth_profile import PublicArticleRetriever
from scripts.rag_growth_tydi_ko import encode, sha

Row = dict[str, Any]
BASELINE = "checked_korean_span"
CANDIDATE = "joint_korean_span"


def profiles(
    dataset: str, reader_dir: Path, verifier_dir: Path, device: str, *, expand_articles: bool = False, mps_half: bool = False
) -> tuple[Row, Row]:
    if dataset not in ("klue", "tydi"):
        raise ValueError("Unsupported dataset")
    if mps_half and device != "mps":
        raise ValueError("Half precision requires MPS")
    common = {"device": device, "sufficiency_model_dir": str(verifier_dir.resolve())}
    reader = str(reader_dir.resolve())
    return (
        {
            **common,
            "implementation": "ko_encoder",
            "model_dir": reader,
            "top_k": 1 if dataset == "klue" else 3,
            "evidence_policy": BASELINE,
        },
        {
            **common,
            "implementation": "generative",
            "boundary_model_dir": reader,
            "top_k": 4 if dataset == "klue" and not expand_articles else 8,
            "expand_articles": dataset == "klue" and expand_articles,
            "evidence_policy": CANDIDATE,
            "mps_half": mps_half,
        },
    )


def passes(report: Row) -> bool:
    """Fail on regressions even when a rounded percentage appears high enough."""
    old, new = report["baseline"], report["candidate"]
    for group in ("answerable", "unanswerable"):
        n = old[group]["n"]
        k = new[group]["correct"]
        if n <= 0 or new[group]["n"] != n or 5 * k < 4 * n or k < old[group]["correct"]:
            return False
    return bool(new["statuses"].get("error", 0) <= old["statuses"].get("error", 0))


def code_hash() -> str:
    """Bind receipts to the actual reader, agent, retriever and strict scorer."""
    root = Path(__file__).resolve().parents[1]
    files = [
        "scripts/rag_chat_panels.py",
        "scripts/rag_chat_benchmark.py",
        "scripts/rag_chat_model_comparison.py",
        "scripts/rag_chat_mixed_klue.py",
        "scripts/rag_evidence_product_smoke.py",
        "scripts/rag_growth_gate.py",
        "scripts/rag_growth_ko_eval.py",
        "scripts/rag_growth_ko_panels.py",
        "scripts/rag_growth_prepare.py",
        "scripts/rag_growth_tydi_ko.py",
        "scripts/rag_growth_tydi_ko_transfer_panels.py",
        "scripts/rag_evidence_holdouts.py",
        "scripts/rag_evidence_holdouts_verify.py",
        "scripts/rag_growth_profile.py",
        "scripts/rag_growth_local.py",
        "app/api/services/source_contract.py",
        "app/api/services/pipeline/generation_stage.py",
        "app/modules/core/privacy/masker.py",
        "app/api/services/chat_service.py",
        "app/modules/core/routing/rule_manager.py",
        "app/modules/core/routing/rule_based_router.py",
        "app/config/routing_rules_v2.yaml",
        "app/modules/core/agent/extractive_reader.py",
        "app/modules/core/retrieval/bm25_engine/index.py",
        "app/modules/core/retrieval/bm25_engine/tokenizer.py",
        "app/modules/core/retrieval/bm25_engine/linked_titles.py",
        "app/modules/core/retrieval/retrievers/korean_hybrid_passage.py",
        "app/modules/core/retrieval/retrievers/local_span_retriever.py",
    ]
    for name in (
        "korean_calendar_evidence",
        "korean_definition_evidence",
        "korean_record_evidence",
        "korean_joint_reader",
        "korean_literal_choice",
        "korean_mlx_encoder",
        "tydi_evidence_spans",
        "english_span_proposals",
        "english_span_reader",
        "korean_question_constraints",
        "korean_fact_scope",
        "korean_source_focus",
        "korean_span_reader",
        "korean_corroborated_evidence",
        "korean_evidence_safety",
        "korean_evidence_selection",
        "grounded_span",
        "korean_mention_coverage",
        "korean_adjudication",
        "passage_sufficiency",
    ):
        files.append(f"app/modules/core/generation/{name}.py")
    revision: str = sha(
        encode({"agent": agent_sha256(), "files": {k: file_sha256(root / k) for k in files}})
    )
    return revision


def latency(rows: list[Row]) -> Row:
    times = sorted(row["latency_ms"] for row in rows)
    return {"median_ms": round(median(times), 2), "p95_ms": times[ceil(0.95 * len(times)) - 1]}


async def run(args: argparse.Namespace) -> Row:
    revision = code_hash()
    if args.round == "mixed-4" or (args.round in INDEXED_ROUNDS and args.dataset == "klue"):
        if args.dataset != "klue" or not args.source or not args.wiki_source:
            raise ValueError("Mixed KLUE requires both original tables")
        panel = mixed_panel(args.source, args.wiki_source, round_name=args.round)
    else:
        panel = rebuild_round(args.round, args.dataset, args.source, prepared_dir=args.prepared_dir)
    docs = panel["corpus"]
    base, candidate = profiles(
        args.dataset, args.reader_dir, args.verifier_dir, args.device, expand_articles=True, mps_half=args.mps_half
    )
    if getattr(args, "mlx_encoder", False):
        candidate["mlx_encoder"] = True
    if getattr(args, "focused_prompt", False):
        candidate["focused_prompt"] = True
    models = {"reader": model_files(args.reader_dir), "verifier": model_files(args.verifier_dir)}
    retriever: Any
    if args.dataset == "tydi":
        from app.modules.core.retrieval.retrievers.korean_hybrid_passage import (
            KoreanHybridPassageRetriever,
        )

        models["embedding"] = model_files(args.embedding_dir)
        retriever = KoreanHybridPassageRetriever(
            docs, args.embedding_dir, device=args.device, balanced_depth=candidate["top_k"],
            include_title_lead=True,
        )
    else:
        retriever = PublicArticleRetriever(Corpus(docs), {d["id"]: d["content"] for d in docs})
    if not all("model.safetensors" in files for files in models.values()):
        raise ValueError("Missing local model weights")
    previous = None
    times = {}
    async with generation(args) as model:
        if args.dataset == "tydi" or args.round in INDEXED_ROUNDS[1:]:
            # Keep a separate control before changing search. The paired reader
            # comparison below must still see exactly the same search results.
            original = await predict(base, retriever, panel["questions"])
            times["original_search"] = latency(original)
            if args.details:
                write_new(args.details / "original-search.json", original)
            previous = grade(original, panel["labels"], docs)["summary"]
            if args.dataset == "tydi":
                retriever.prefer_dense = True
            else:
                retriever.corpus.index.prefer_exact_mentions = True
        control = await predict(base, retriever, panel["questions"])
        if args.details:
            write_new(args.details / "baseline.json", control)
        # Avoid retaining a duplicate QA checkpoint across the two profiles.
        from app.modules.core.agent.extractive_reader import _load_reader

        _load_reader.cache_clear()
        rows = await predict(candidate, retriever, panel["questions"], model=model)
        if args.details:
            write_new(args.details / "candidate.json", rows)
    if code_hash() != revision:
        raise ValueError("Benchmark code changed during inference")
    report = paired_report(panel, control, rows)
    original_summary = previous or report["baseline"]
    return {
        "dataset": args.dataset,
        "round": args.round,
        "device": args.device,
        "candidate_encoder_backend": "mlx" if candidate.get("mlx_encoder") else "torch",
        "candidate_encoder_precision": "float16" if candidate["mps_half"] else "float32",
        "annotation": "single" if args.dataset == "tydi" else "official",
        "policies": [BASELINE, CANDIDATE],
        "top_k": [base["top_k"], candidate["top_k"]],
        "weights": models,
        "gguf_sha256": args.gguf_sha256,
        "model_alias": args.model_alias,
        "panel_sha256": sha(encode(panel)),
        "lock_sha256": MIXED_SHA if args.round == "mixed-4" else reservation_sha(args.round),
        "code_sha256": revision,
        "latency": {**times, BASELINE: latency(control), CANDIDATE: latency(rows)},
        "original_search": original_summary,
        "passes": passes(report) and passes({**report, "baseline": original_summary}),
        **report,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=("klue", "tydi"), required=True)
    parser.add_argument(
        "--round",
        choices=("round-1", "round-2", "round-3", "round-4", "mixed-4", *INDEXED_ROUNDS),
        required=True,
    )
    data = parser.add_mutually_exclusive_group(required=True)
    data.add_argument("--source", type=Path, help="Pinned public table or TyDi shard directory for replay-only rounds")
    parser.add_argument("--wiki-source", type=Path, help="Pinned Korean Wikipedia background table")
    data.add_argument("--prepared-dir", type=Path, help="Previously reconstructed panel directory")
    for key in ("reader-dir", "verifier-dir", "model-file", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--embedding-dir", type=Path)
    parser.add_argument("--device", choices=("mps", "cpu", "cuda"), default="cpu")
    parser.add_argument("--mlx-encoder", action="store_true", help="Run both experimental RoBERTa encoders on MLX")
    parser.add_argument("--focused-prompt", action="store_true", help="Use focused local evidence for the joint reader")
    parser.add_argument("--mps-half", action="store_true", help="Use FP16 only for the joint reader's MPS encoders")
    parser.add_argument("--details", type=Path, help="New private directory for per-case receipts")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model-alias", required=True)
    parser.add_argument("--gguf-sha256", required=True)
    parser.set_defaults(backend="gguf")
    args = parser.parse_args()
    if args.mlx_encoder and not args.mps_half:
        parser.error("--mlx-encoder requires --mps-half and --device mps")
    if args.mps_half and args.device != "mps":
        parser.error("--mps-half requires --device mps")
    if args.round == "round-4" and args.dataset != "tydi":
        parser.error("Only TyDi has an unused panel for round-4")
    if args.round == "mixed-4" or (args.round in INDEXED_ROUNDS and args.dataset == "klue"):
        if args.dataset != "klue" or not args.wiki_source or not args.source:
            parser.error("Use --dataset klue, --source and --wiki-source for a mixed corpus")
    elif args.wiki_source:
        parser.error("Only mixed KLUE panels accept --wiki-source")
    if args.dataset == "tydi" and not args.embedding_dir:
        parser.error("Provide a local E5 directory for TyDi")
    if not 0 < args.port < 65536 or not args.model_file.is_absolute():
        parser.error("Expected a local port and absolute GGUF path")
    if args.output.exists() or (args.details and args.details.exists()):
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
    if any(
        report[arm]["statuses"].get("error", 0)
        for arm in ("original_search", "baseline", "candidate")
    ):
        return 2
    return 0 if report["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
