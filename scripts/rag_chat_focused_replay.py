"""Run an uncached, sequential local /chat evaluation with private per-request receipts."""

from __future__ import annotations

import argparse
import asyncio
import gc
import json
import os
from pathlib import Path
from typing import Any

from scripts.rag_chat_benchmark import model_files, predict
from scripts.rag_chat_model_comparison import code_hash, profiles
from scripts.rag_evidence_product_smoke import generation
from scripts.rag_growth_ko_eval import grade, write_new
from scripts.rag_growth_local import Corpus, file_sha256, local_http_client, verify_server
from scripts.rag_growth_profile import PublicArticleRetriever
from scripts.rag_growth_tydi_ko import encode, sha

Row = dict[str, Any]
TRANSFER_SHA = "a7ec77c9c1ed0e351ff5574e05e50c1c7969b3d4408bcf5252c52dae2d64e14d"
PREVIOUS = Path(__file__).resolve().parents[1] / "docs/release-readiness/rag-chat-p1-comparison.json"


def load_panel(args: argparse.Namespace, ds: str) -> Row:
    if ds == "korquad":
        panel: Row = json.loads(args.transfer.read_bytes())
        expected = TRANSFER_SHA
    else:
        panel = {
            k: json.loads((args.panels / f"{ds}.{k}.json").read_bytes())
            for k in ("corpus", "questions", "labels")
        }
        expected = json.loads(PREVIOUS.read_bytes())["panel_sha256"][ds]
    if sha(encode(panel)) != expected:
        raise ValueError("Changed input contents or order")
    return panel


async def replay(args: argparse.Namespace) -> Row:
    import mlx.core as mx
    import torch

    from app.modules.core.agent import extractive_reader as agent
    from app.modules.core.retrieval.retrievers.korean_hybrid_passage import (
        KoreanHybridPassageRetriever,
    )

    mx.set_cache_limit(192 * 1024 * 1024)
    revision = code_hash()
    script = file_sha256(Path(__file__))
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    summary: Row = {
        "code_sha256": revision, "runner_sha256": script, "model_sha256": args.gguf_sha256,
        "reader": model_files(args.reader_dir), "verifier": model_files(args.verifier_dir),
        "release_eligible": False, "scope": "transfer" if args.transfer else "regression",
    }
    async with generation(args) as model:
        generate = model.generate_text
        calls = 0

        async def count(**kwargs: Any) -> str:
            nonlocal calls
            calls += 1
            result: str = await generate(**kwargs)
            return result

        model.generate_text = count
        for ds in (("korquad",) if args.transfer else ("tydi", "klue")):
            panel = load_panel(args, ds)
            cfg = profiles(
                "tydi" if ds == "tydi" else "klue", args.reader_dir, args.verifier_dir,
                "mps", expand_articles=True, mps_half=True,
            )[1]
            cfg.update(mlx_encoder=True, focused_prompt=True)
            docs = panel["corpus"]
            by_id = {doc["id"]: doc for doc in docs}
            retriever: Any
            if ds == "tydi":
                summary["embedding"] = model_files(args.embedding_dir)
                retriever = KoreanHybridPassageRetriever(
                    docs, args.embedding_dir, device="mps", prefer_dense=True, balanced_depth=8,
                    include_title_lead=True,
                )
            else:
                retriever = PublicArticleRetriever(
                    Corpus(docs), {doc["id"]: doc["content"] for doc in docs}
                )
                retriever.corpus.index.prefer_exact_mentions = True
            torch.mps.synchronize()
            torch.mps.empty_cache()
            config = agent.ExtractiveReaderConfig(**cfg)
            agent._load_sufficiency(config.sufficiency_model_dir, "mlx", True)
            agent._load_reader(config)
            question = panel["questions"][0]["question"]
            first = [by_id[x.id] for x in await retriever.search(question, top_k=config.top_k)]
            if first:
                collect = agent._article_readings if config.expand_articles else agent._joint_readings
                collect(config, question, first)
            torch.mps.synchronize()
            print(ds, "warm", flush=True)
            rows = []
            calls = 0
            with (args.output / f"{ds}.jsonl").open("x") as stream:
                for i, item in enumerate(panel["questions"]):
                    before = calls
                    torch.mps.synchronize()
                    row, = await predict(cfg, retriever, [item], model=model)
                    torch.mps.synchronize()
                    if row["id"] != item["id"]:
                        raise ValueError("Question changed")
                    rows.append(row)
                    print(json.dumps([i, row, calls - before]), file=stream, flush=True)
                    print(ds, i + 1, row["status"], row["latency_ms"], calls - before, flush=True)
            write_new(args.output / f"{ds}.json", rows)
            scores = grade(rows, panel["labels"], docs)["summary"]
            summary[ds] = {
                "panel_sha256": sha(encode(panel)), "generation_calls": calls,
                "grounded": scores["answerable"]["correct"], "abstained": scores["unanswerable"]["correct"],
                "statuses": scores["statuses"], "questions": len(rows),
            }
            print(ds, summary[ds], flush=True)
            del retriever
            agent._load_reader.cache_clear()
            agent._load_sufficiency.cache_clear()
            gc.collect()
            mx.clear_cache()
            torch.mps.empty_cache()
    async with local_http_client(f"http://127.0.0.1:{args.port}") as client:
        await verify_server(client, args.model_alias, args.model_file, args.gguf_sha256)
    if revision != code_hash() or script != file_sha256(Path(__file__)):
        raise ValueError("Implementation changed during replay")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--transfer", type=Path)
    source.add_argument("--panels", type=Path)
    for flag in ("reader-dir", "verifier-dir", "model-file", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--embedding-dir", type=Path)
    parser.add_argument("--model-alias", default="onerag-gem")
    parser.add_argument("--port", type=int, default=18779)
    parser.set_defaults(backend="gguf")
    args = parser.parse_args()
    if args.panels and not args.embedding_dir:
        parser.error("Provide the pinned E5 directory")
    if not 0 < args.port < 65536 or not args.model_file.is_absolute():
        parser.error("Use a valid loopback port and an absolute model path")
    args.gguf_sha256 = json.loads(PREVIOUS.read_bytes())["model_sha256"]
    os.environ.update(ENVIRONMENT="test", LANGFUSE_ENABLED="false", PYTHON_DOTENV_DISABLED="1",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    write_new(args.output / "summary.json", asyncio.run(replay(args)))


if __name__ == "__main__":
    main()
