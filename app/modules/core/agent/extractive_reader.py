"""Configured single-passage fact answering for the document agent."""

import asyncio
import re
from dataclasses import dataclass, replace
from functools import lru_cache
from math import isfinite
from pathlib import Path
from threading import Lock
from typing import Any

from ..generation.grounded_span import read_grounded_span
from ..generation.korean_joint_reader import Reading


@dataclass(frozen=True)
class ExtractiveReaderConfig:
    implementation: str
    model_dir: str = ""
    device: str = "cpu"
    threshold: float | None = None
    top_k: int = 3
    sufficiency_model_dir: str = ""
    sufficiency_threshold: float = 0.0
    second_model_dir: str = ""
    english_mode: str = "deberta"
    boundary_model_dir: str = ""
    rescue_refusals: bool = False
    rescue_span_threshold: float = 4.0
    evidence_policy: str = "original"
    expand_articles: bool = False
    mps_half: bool = False
    mlx_encoder: bool = False
    focused_prompt: bool = False

    def __post_init__(self) -> None:
        if self.implementation not in {"generative", "en_generative", "ko_encoder", "ko_multi_passage", "en_encoder", "en_multi_passage"}:
            raise ValueError("Unknown extractive reader implementation")
        max_docs = {"en_multi_passage": 6, "ko_multi_passage": 8}.get(self.implementation, 3)
        if self.evidence_policy == "joint_korean_span":
            max_docs = 8
        if type(self.mps_half) is not bool or (self.mps_half and (
                self.device != "mps" or self.evidence_policy != "joint_korean_span")):
            raise ValueError("Half precision is only available for joint Korean evidence on MPS")
        if self.device == "mlx" or type(self.mlx_encoder) is not bool or (self.mlx_encoder and not self.mps_half):
            raise ValueError("MLX requires joint Korean FP16 inference on MPS")
        if type(self.focused_prompt) is not bool or (
            self.focused_prompt and self.evidence_policy != "joint_korean_span"
        ):
            raise ValueError("Focused evidence requires the joint Korean reader")
        if type(self.expand_articles) is not bool or (self.expand_articles and (
                self.evidence_policy != "joint_korean_span" or self.top_k != 8)):
            raise ValueError("Article expansion requires joint Korean evidence and top_k=8")
        if not 1 <= self.top_k <= max_docs:
            raise ValueError(f"Extractive reader requires 1 to {max_docs} retrieved chunks")
        if self.implementation in {"generative", "en_generative"}:
            if self.model_dir or self.threshold is not None:
                raise ValueError("The generative reader uses the agent's configured model")
        elif not self.model_dir or not Path(self.model_dir).is_absolute():
            raise ValueError("An encoder requires an absolute local checkpoint directory")
        if self.implementation == "ko_multi_passage" and (
            self.top_k != 8 or self.threshold is None or not self.sufficiency_model_dir
            or self.sufficiency_threshold != 0.0
        ):
            raise ValueError("Korean multi-passage QA requires top_k=8, a calibrated threshold and a local zero-margin verifier")
        if self.implementation == "en_multi_passage":
            if self.english_mode not in {"consensus", "deberta", "roberta"} or self.sufficiency_model_dir:
                raise ValueError("Invalid English multi-passage policy")
            if self.english_mode == "consensus" and not Path(self.second_model_dir).is_absolute():
                raise ValueError("Consensus requires a second local checkpoint directory")
        elif self.second_model_dir or self.english_mode != "deberta":
            raise ValueError("A second reader requires the English multi-passage policy")
        if self.boundary_model_dir and (self.implementation != "generative"
                                        or not Path(self.boundary_model_dir).is_absolute()):
            raise ValueError("Boundary refinement requires a generative policy and a local checkpoint")
        if self.threshold is not None and not isfinite(self.threshold):
            raise ValueError("Reader threshold must be finite")
        if self.sufficiency_model_dir:
            if not Path(self.sufficiency_model_dir).is_absolute() or not isfinite(self.sufficiency_threshold):
                raise ValueError("Passage sufficiency requires a local directory and a finite threshold")
            if self.threshold is not None and self.implementation != "ko_multi_passage":
                raise ValueError("Use sufficiency_threshold when a passage verifier selects the article")
        if self.rescue_refusals and (not self.sufficiency_model_dir or not self.boundary_model_dir
                                     or self.top_k != 1 or not isfinite(self.rescue_span_threshold)):
            raise ValueError("Refusal review needs one article and both local evidence readers")
        if self.evidence_policy == "verified_korean_spans":
            if (self.implementation != "generative" or not self.rescue_refusals
                    or self.sufficiency_threshold != 0. or self.rescue_span_threshold != 4.):
                raise ValueError("Verified Korean evidence requires one article and the calibrated rescue profile")
        elif self.evidence_policy == "joint_korean_span":
            if (self.implementation != "generative" or not self.boundary_model_dir
                    or not self.sufficiency_model_dir or self.rescue_refusals
                    or self.sufficiency_threshold != 0.0 or self.rescue_span_threshold != 4.0):
                raise ValueError("Joint Korean evidence requires a local reader and verifier with fixed margins")
        elif self.evidence_policy == "checked_korean_span":
            if (self.implementation != "ko_encoder" or not self.sufficiency_model_dir
                    or not isfinite(self.rescue_span_threshold) or self.rescue_span_threshold <= 0):
                raise ValueError("Checked Korean spans require a local verifier and a positive rescue margin")
        elif self.evidence_policy != "original":
            raise ValueError("Unknown evidence selection policy")


@lru_cache(maxsize=2)
def _load_reader(profile: ExtractiveReaderConfig) -> Any:
    if profile.evidence_policy == "joint_korean_span":
        from ..generation.tydi_evidence_spans import KoreanEvidenceProposer
        proposer = KoreanEvidenceProposer(profile.boundary_model_dir, "mlx" if profile.mlx_encoder else profile.device)
        if profile.mps_half and not profile.mlx_encoder:
            proposer.model.half()
        return proposer
    if profile.implementation == "ko_multi_passage":
        from ..generation.korean_reranked_passage_reader import KoreanRerankedPassageReader
        assert profile.threshold is not None
        return KoreanRerankedPassageReader.from_local(
            profile.model_dir, profile.sufficiency_model_dir, profile.device, profile.threshold,
        )
    if profile.implementation == "en_multi_passage":
        from ..generation.english_consensus_reader import EnglishConsensusReader
        return EnglishConsensusReader(profile.model_dir, profile.second_model_dir or profile.model_dir,
                                      device=profile.device, threshold=profile.threshold or 0.0,
                                      mode=profile.english_mode)
    if profile.implementation == "en_encoder":
        from ..generation.english_span_reader import EnglishSpanReader
        return EnglishSpanReader(profile.model_dir, device=profile.device, threshold=profile.threshold)
    from ..generation.korean_span_reader import KoreanSpanReader
    return KoreanSpanReader(profile.model_dir, device=profile.device, threshold=profile.threshold)


_inference_lock = Lock()


@lru_cache(maxsize=1)
def _load_sufficiency(path: str, device: str, mps_half: bool = False) -> Any:
    from ..generation.passage_sufficiency import PassageSufficiency
    verifier = PassageSufficiency(Path(path), device)
    if mps_half and device != "mlx":
        verifier.model.half()
    return verifier


def _select_passage(profile: ExtractiveReaderConfig, question: str,
                    documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with _inference_lock:
        scores = _load_sufficiency(profile.sufficiency_model_dir, profile.device).scores(question, documents)
    if len(scores) != len(documents):
        raise ValueError("Missing passage sufficiency scores")
    index = max(range(len(scores)), key=scores.__getitem__)
    return [documents[index]] if scores[index] > profile.sufficiency_threshold else []


def _encode(profile: ExtractiveReaderConfig, question: str, documents: list[dict[str, Any]]) -> Any:
    with _inference_lock:
        reader = _load_reader(profile)
        if profile.sufficiency_model_dir and profile.implementation != "ko_multi_passage":
            span = reader.predict_span(question, documents)
            if span is None:
                raise ValueError("Missing answer span in a selected passage")
            return span
        return reader.read(question, documents)


def refine_boundaries(result: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    """Prefer the encoder's supporting clause for a corroborated literal in the same passage."""
    if (result["source_id"] != proposal["source_id"] or not proposal["answer"]
            or proposal["answer"] not in result["answer"]
            or abs(result["start"] - proposal["start"]) > 300):
        return result
    # Retain the status and retrieval trace of the actual request.
    fields = ("answer", "start", "end", "quote", "quote_start", "quote_end")
    return {**result, **{k: proposal[k] for k in fields}}


def _boundary_proposal(profile: ExtractiveReaderConfig, question: str, doc: dict[str, Any]) -> dict[str, Any]:
    encoder = ExtractiveReaderConfig(implementation="ko_encoder", model_dir=profile.boundary_model_dir,
                                     device=profile.device)
    with _inference_lock:
        span = _load_reader(encoder).predict_span(question, [doc])
    if span is None:
        raise ValueError("No extractive boundary proposal for a retrieved article")
    proposal: dict[str, Any] = vars(span)
    return proposal


_QUANTITY = re.compile(r"(?<![\d.,])(\d[\d,]*(?:\.\d+)?)\s*(퍼센트|%|개월|년|일|명|회|원|개|배)")


def _quantities(text: str) -> set[tuple[str, str]]:
    return {(n.replace(",", ""), "%" if unit == "퍼센트" else unit) for n, unit in _QUANTITY.findall(text)}


def supported_quantities(question: str, quote: str) -> bool:
    return _quantities(question) <= _quantities(quote)


def _quantity_conflict(question: str, quote: str) -> bool:
    stated = _quantities(quote)
    units = {unit for _, unit in stated}
    return any(unit in units and (value, unit) not in stated for value, unit in _quantities(question))


def _checked_korean_span(
    profile: ExtractiveReaderConfig, question: str, documents: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Check both passage and answer support. Never cite a cropped copy."""
    with _inference_lock:
        verifier = _load_sufficiency(profile.sufficiency_model_dir, profile.device)

        def score(items: list[dict[str, Any]]) -> list[float]:
            values: list[float] = verifier.scores(question, items)
            if len(values) != len(items) or not all(isfinite(v) for v in values):
                raise ValueError("Invalid passage support scores")
            return values

        support = score(documents)
        index = max(range(len(documents)), key=support.__getitem__)
        doc = documents[index]
        span = _load_reader(profile).predict_span(question, [doc])
        if span is None or not isfinite(span.score) or span.source_id != doc["id"]:
            raise ValueError("Invalid local span prediction")
        text = doc["content"]
        if not (
            0 <= span.quote_start <= span.start < span.end <= span.quote_end <= len(text)
            and text[span.start:span.end] == span.answer
            and text[span.quote_start:span.quote_end] == span.quote
        ):
            raise ValueError("Invalid local span offsets")

        # Relevance alone cannot overrule an encoder preferring no answer.
        if span.score <= 0 or _quantity_conflict(question, span.quote):
            return None
        if support[index] <= profile.sufficiency_threshold:
            # The verifier sees only its first 512 tokens. A strong proposal can
            # trigger one stricter check around the answer, including late text.
            if span.score <= profile.rescue_span_threshold:
                return None
            window = text[max(0, span.start - 245):span.end + 135]
            if window == text:
                return None
            local, = score([{**doc, "content": window}])
            if local <= profile.sufficiency_threshold + 1.0:
                return None
        return dict(vars(span))


class _CompletedResponse:
    def __init__(self, model: Any):
        self.model = model

    async def generate_text(self, **kwargs: Any) -> str:
        response: str = await self.model.generate_text(**{**kwargs, "require_complete": True})
        return response


def _require_local_client(model: Any) -> None:
    from urllib.parse import urlsplit

    from ....lib.llm_client import OllamaLLMClient

    if not isinstance(model, OllamaLLMClient) or urlsplit(model.base_url).hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("Verified Korean evidence requires the local client that checks completion status")


def _support_scores(verifier: Any, question: str, docs: list[dict[str, Any]]) -> list[float]:
    """The verifier expands each passage into two sequences. Keep batches bounded."""
    scores: list[float] = []
    for start in range(0, len(docs), 3):
        batch = docs[start:start + 3]
        values = verifier.scores(question, batch)
        if len(values) != len(batch) or not all(isfinite(value) for value in values):
            raise ValueError("Invalid passage sufficiency scores")
        scores.extend(values)
    return scores


def _joint_readings(profile: ExtractiveReaderConfig, question: str,
                    documents: list[dict[str, Any]], *, challenger: bool = False) -> list[Reading]:
    with _inference_lock:
        groups = _load_reader(profile).propose(question, documents, limit=8)
        if len(groups) != len(documents) or not all(groups):
            raise ValueError("Missing Korean span proposals")
        if challenger:
            from ..generation.korean_question_constraints import missing_subject

            # The second group can replace the first only under these same
            # necessary conditions. Never score a reduced set of competitors.
            if not any(
                pool[0].score > 8 and not missing_subject(question, doc["title"], doc["content"])
                for doc, pool in zip(documents, groups, strict=True)
            ):
                return []
        device = "mlx" if profile.mlx_encoder else profile.device
        verifier = _load_sufficiency(profile.sufficiency_model_dir, device, profile.mps_half)
        scores = _support_scores(verifier, question, documents)
        readings = []
        late = []
        windows = []
        for doc, pool, score in zip(documents, groups, scores, strict=True):
            span = pool[0]
            readings.append(Reading(doc, span, score, tuple(pool[1:])))
            # Only recheck strong proposals outside the full verifier's prefix.
            if score <= 0 and span.score > 4 and span.start > 245:
                late.append(len(readings) - 1)
                windows.append({**doc, "content": doc["content"][span.start - 245:span.end + 135]})
        # Preserve the original document, offsets and ordering even for sparse matches.
        for i, local in zip(late, _support_scores(verifier, question, windows), strict=True):
            if local > 1:
                readings[i] = replace(readings[i], support=local - 1)
    return readings


def _article_overlap(question: str, documents: list[dict[str, Any]]) -> list[int]:
    from ....lib.evidence_sentences import evidence_terms

    terms = {term for term in evidence_terms(question) if len(term) >= 2}
    if len(terms) < 2:
        return []
    scores = []
    for doc in documents[:8]:
        text = doc["title"] + " " + doc["content"]
        scores.append(sum(len(term) for term in terms if term in text))
    return scores


def _competitive_articles(question: str, documents: list[dict[str, Any]]) -> bool:
    """Keep tied or uncertain matches. Only prune a clearly weaker second group."""
    scores = _article_overlap(question, documents)
    best = max(scores[:4], default=0)
    return best < 4 or 2 * max(scores[4:], default=0) >= best


def _article_prefix(question: str, documents: list[dict[str, Any]]) -> int:
    """Try a unique lexical winner first. Tied titles require a joint reading."""
    scores = _article_overlap(question, documents)
    if len(scores) > 2 and scores[0] >= 6 and scores[0] == max(scores):
        first = documents[0]["title"].strip().casefold()
        if (first and scores[0] > max(scores[1:])
                and all(d["title"].strip().casefold() != first for d in documents[1:])):
            return 1
    return 4


def _article_readings(
    profile: ExtractiveReaderConfig, question: str, documents: list[dict[str, Any]],
) -> list[Reading]:
    """Retain the short article prompt unless a later source has strong joint support."""
    from ..generation.korean_joint_reader import rerank
    from ..generation.korean_question_constraints import missing_subject

    size = _article_prefix(question, documents) if getattr(profile, "focused_prompt", False) else 4
    initial = _joint_readings(profile, question, documents[:size])
    if size < 4:
        leading = rerank(question, initial)
        if leading:
            item = leading[0]
            title, text = item.document["title"], item.document["content"]
            # With a narrow lead require high independent verifier support.
            # A title named in the question must also have a positive span.
            supported = item.support > 4 or (
                item.support > 1 and item.span.score > 0 and len(title) >= 2 and title in question
                and not _competitive_articles(question, documents)
            )
            if supported and not missing_subject(question, title, text):
                return initial
        for i, reading in enumerate(_joint_readings(profile, question, documents[size:4]), size):
            initial.append(replace(
                reading,
                span=replace(reading.span, document_index=i),
                alternatives=tuple(replace(alt, document_index=i) for alt in reading.alternatives),
            ))
    if len(documents) <= 4 or not initial:
        return initial
    shortlist = rerank(question, initial)
    if shortlist and shortlist[0].support > 1 and shortlist[0].span.score > 5:
        return initial
    if not _competitive_articles(question, documents):
        return initial
    later = _joint_readings(profile, question, documents[4:8], challenger=True)
    if not later:
        return initial
    combined = rerank(question, initial + later)
    if not combined:
        return initial
    winner = combined[0]
    if (winner.support > 4 and winner.span.score > 8
            and any(winner is item for item in later)
            and not missing_subject(question, winner.document["title"], winner.document["content"])):
        return [winner]
    return initial


async def _read_verified_evidence(profile: ExtractiveReaderConfig, model: Any, question: str,
                                  document: dict[str, Any]) -> dict[str, Any] | None:
    from ..generation.korean_checked_evidence_reader import read

    _require_local_client(model)

    async def boundary() -> dict[str, Any]:
        return await asyncio.to_thread(_boundary_proposal, profile, question, document)

    async def supported() -> bool:
        return bool(await asyncio.to_thread(_select_passage, profile, question, [document]))

    return await read(_CompletedResponse(model), question, document, boundary, supported)


async def extract_from_sources(profile: ExtractiveReaderConfig, model: Any, question: str,
                               evidence: dict[str, tuple[dict[str, Any], str]]) -> tuple[str, dict[str, Any]] | None:
    documents = [{"id": ref, "title": source["title"], "content": body}
                 for ref, (source, body) in list(evidence.items())[:profile.top_k]]
    if (profile.sufficiency_model_dir and profile.implementation != "ko_multi_passage"
            and not profile.rescue_refusals and profile.evidence_policy == "original" and documents):
        documents = await asyncio.to_thread(_select_passage, profile, question, documents)
    if not documents:
        return None
    if profile.evidence_policy == "joint_korean_span":
        from ..generation.korean_calendar_evidence import remaining_conditions
        from ..generation.korean_joint_reader import read

        _require_local_client(model)
        collect = _article_readings if profile.expand_articles else _joint_readings
        readings = await asyncio.to_thread(collect, profile, question, documents)
        result = await read(model, question, readings, focused=profile.focused_prompt)
        if result is not None and _quantity_conflict(remaining_conditions(question, result), result["quote"]):
            return None
    elif profile.evidence_policy == "checked_korean_span":
        result = await asyncio.to_thread(_checked_korean_span, profile, question, documents)
    elif profile.evidence_policy == "verified_korean_spans":
        result = await _read_verified_evidence(profile, model, question, documents[0])
    elif profile.implementation in {"generative", "en_generative"}:
        if profile.implementation == "en_generative":
            from ..generation.english_grounded_answer import read_english_answer
            result = await read_english_answer(model, question, documents)
        else:
            result = await read_grounded_span(_CompletedResponse(model), question, documents)
        if result is not None and profile.boundary_model_dir:
            selected = next(d for d in documents if d["id"] == result["source_id"])
            proposal = await asyncio.to_thread(_boundary_proposal, profile, question, selected)
            result = refine_boundaries(result, proposal)
        elif result is None and profile.rescue_refusals:
            selected_docs = await asyncio.to_thread(_select_passage, profile, question, documents)
            if selected_docs:
                proposal = await asyncio.to_thread(_boundary_proposal, profile, question, selected_docs[0])
                if proposal["score"] > profile.rescue_span_threshold and supported_quantities(question, proposal["quote"]):
                    result = proposal
    else:
        span = await asyncio.to_thread(_encode, profile, question, documents)
        result = vars(span) if span is not None else None
    if result is None:
        return None
    source, body = evidence[result["source_id"]]
    start, end = result["start"], result["end"]
    left, right = result["quote_start"], result["quote_end"]
    if not (0 <= left <= start < end <= right <= len(body)
            and body[left:right] == result["quote"] and body[start:end] == result["answer"]):
        raise ValueError("Extractive reader returned unverified source offsets")
    return result["answer"], {
        **source, "content_preview": result["quote"][:200], "cited_sentences": [result["quote"]],
        "answer_start": start, "answer_end": end, "quote_start": left, "quote_end": right,
    }
