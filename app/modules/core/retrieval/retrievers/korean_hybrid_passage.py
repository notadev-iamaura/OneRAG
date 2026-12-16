"""Offline Korean passage retrieval with body-only BM25 and a local multilingual E5."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from app.modules.core.retrieval.bm25_engine import BM25Index, KoreanTokenizer

from .local_span_retriever import LocalSpanRetriever


def fuse_rankings(lexical: list[str], dense: list[str], *, prefer_dense: bool) -> dict[str, float]:
    """Give top semantic matches priority over weak hits common to both lists."""
    offset, dense_weight = (5, 2) if prefer_dense else (60, 1)
    scores: dict[str, float] = {}
    for ranking, weight in ((lexical, 1), (dense, dense_weight)):
        for position, key in enumerate(ranking):
            scores[key] = scores.get(key, 0.0) + weight / (offset + position)
    return scores


def reserve_balanced_result(
    scores: dict[str, float], balanced: dict[str, float], depth: int
) -> dict[str, float]:
    """Keep the leading semantic hits and reserve one slot for the balanced ranking."""
    if depth < 2:
        raise ValueError("A balanced slot needs at least two results")
    if scores.keys() != balanced.keys():
        raise ValueError("The two rankings must cover the same passages")
    if len(scores) <= depth:
        return scores
    ordered = sorted(scores, key=lambda key: (-scores[key], key))
    kept = set(ordered[: depth - 1])
    extra = min((key for key in balanced if key not in kept), key=lambda key: (-balanced[key], key))
    boundary = scores[ordered[depth - 1]]
    upper = scores[ordered[depth - 2]]
    # Never move a member of the leading group or change an exact tie.
    promoted = (upper + boundary) / 2
    if extra == ordered[depth - 1] or not boundary < promoted < upper:
        return scores
    return {**scores, extra: promoted}


def _unique_introductions(docs: Mapping[str, dict[str, Any]]) -> dict[str, str]:
    """Recognize a definition from the original heading and literal sentence opening."""
    leads: dict[str, str] = {}
    for key, doc in docs.items():
        title, body = doc["title"], doc["content"]
        name = title.split(" (", 1)[0]
        if len(name) < 2 or len(body) > 1800:
            continue
        if re.match(
            r"^\s*[《〈「『']?" + re.escape(name)
            + r"[》〉」』']?\s*(?:\([^()]{0,150}\)\s*)?(?:</b>)?[은는]\s+", body
        ):
            # Conflicting openings must never depend on dictionary order.
            leads[title] = "" if title in leads else key
    return {title: key for title, key in leads.items() if key}


def _include_introduction(
    scores: dict[str, float], docs: Mapping[str, dict[str, Any]], leads: Mapping[str, str], depth: int,
) -> dict[str, float]:
    """Only replace the last hit if every preceding result belongs to the same article."""
    if depth < 4 or len(scores) < depth or not leads:
        return scores
    top = sorted(scores, key=lambda k: (-scores[k], k))[:depth]
    title = docs[top[0]]["title"]
    lead = leads.get(title)
    if not lead or lead in top or any(docs[k]["title"] != title for k in top[1:-1]):
        return scores
    boundary, upper = scores[top[-1]], scores[top[-2]]
    promoted = (upper + boundary) / 2
    if not boundary < promoted < upper:
        return scores
    return {**scores, lead: promoted}


class KoreanHybridPassageRetriever(LocalSpanRetriever):
    def __init__(
        self,
        docs: Sequence[Mapping[str, Any]],
        embedding_dir: str | Path,
        device: str = "cpu",
        *,
        prefer_dense: bool = False,
        balanced_depth: int | None = None,
        include_title_lead: bool = False,
    ):
        if balanced_depth is not None and balanced_depth < 2:
            raise ValueError("A balanced slot needs at least two results")
        self.prefer_dense = prefer_dense
        self.balanced_depth = balanced_depth
        records = {}
        for d in docs:
            if not all(isinstance(d.get(k), str) for k in ("id", "title", "content")):
                raise ValueError("Passages require string id, title and content")
            if not d["id"].strip() or not d["content"].strip() or d["id"] in records:
                raise ValueError("Passages require unique nonempty IDs and nonempty bodies")
            records[d["id"]] = dict(d)
        self.ids = sorted(records)
        self.docs = {k: records[k] for k in self.ids}
        self._leads = _unique_introductions(self.docs) if include_title_lead else {}
        self.device = device
        if not self.ids:
            return

        import numpy as np
        import torch
        from transformers import AutoModel, AutoTokenizer

        # A title may cover hundreds of passages. Only its body earns lexical credit.
        self.bm25 = BM25Index(KoreanTokenizer())
        self.bm25.build([{"id": k, "content": self.docs[k]["content"]} for k in self.ids])
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(embedding_dir, local_files_only=True)
        self.encoder = AutoModel.from_pretrained(embedding_dir, local_files_only=True, use_safetensors=True).eval()
        if device == "mps":
            self.encoder.half()
        self.encoder.to(device)
        inputs = [
            "passage: " + (d["title"] + ". " if d["title"] else "") + d["content"]
            for d in self.docs.values()
        ]
        self.vectors = np.concatenate([self.encode(inputs[i : i + 12]) for i in range(0, len(inputs), 12)])

    def rank(self, question: str, top_k: int = 8) -> list[str]:
        if top_k < 0:
            raise ValueError("top_k must be nonnegative")
        if not self.ids or top_k == 0 or not question.strip():
            return []
        _, ranked, _ = self.rankings(question, max(40, top_k))
        return ranked[:top_k]

    def rankings(self, question: str, depth: int = 40) -> tuple[list[str], list[str], dict[str, float]]:
        import numpy as np

        if not self.ids or not question.strip() or depth <= 0:
            return [], [], {}
        lexical = [d["id"] for d in self.bm25.search(question, depth)]
        vector = self.encode(["query: " + question])[0]
        dense = [self.ids[i] for i in np.argsort(-(self.vectors @ vector), kind="stable")[:depth]]
        scores = fuse_rankings(lexical, dense, prefer_dense=self.prefer_dense)
        if self.prefer_dense and self.balanced_depth is not None:
            balanced = fuse_rankings(lexical, dense, prefer_dense=False)
            scores = reserve_balanced_result(scores, balanced, self.balanced_depth)
            if self._leads:
                scores = _include_introduction(scores, self.docs, self._leads, self.balanced_depth)
        return lexical, sorted(scores, key=lambda key: (-scores[key], key)), scores
