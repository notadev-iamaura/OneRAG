"""Bounded, run-local passage retrieval. No answer labels enter this module."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .playground import Document, Pipeline

Row = dict[str, Any]

# Small bilingual glossary for measurable cross-language retrieval on product documents.
_TERMS = {
    "적재": "payload",
    "중량": "weight",
    "무게": "weight",
    "탑재": "payload",
    "속도": "speed",
    "최고": "maximum",
    "배터리": "battery",
    "사용시간": "life",
    "충전": "charging",
    "시간": "time",
    "보증": "warranty",
    "기간": "period",
    "매출": "revenue",
    "순이익률": "net profit margin",
    "출하": "shipped",
    "단가": "price",
    "카메라": "cameras",
    "펌웨어": "firmware",
    "버전": "version",
    "출시": "launch",
    "온도": "temperature",
    "지역": "regional",
    "용량": "capacity",
    "하중": "payload",
    "충전기": "charger",
    "가격": "price",
    "수명": "life",
    "근무": "work",
    "순이익": "profit",
    "배당금": "dividend",
    "직원": "employees",
    "직원수": "headcount",
    "영업비용": "operating costs",
    "점검": "inspection",
    "주기": "interval",
    "검사": "inspection",
    "간격": "interval",
    "일수": "days",
    "영업": "business",
    "수량": "units",
    "제품": "product",
}
_IGNORE = {
    "the",
    "a",
    "of",
    "what",
    "is",
    "for",
    "how",
    "many",
    "in",
    "does",
    "are",
    "어떻게",
    "어떤",
    "알려",
    "주세요",
    "얼마",
    "얼마인가요",
    "몇",
    "수",
    "몇인가요",
    "언제인가요",
    "언제",
    "몇인가",
    "몇일",
    "무엇인가요",
    "무엇입니까",
    "몇입니까",
    "알려주세요",
    "어디인가요",
    "답해",
    "단위",
    "please",
    "tell",
    "me",
    "whats",
    "인가요",
    "입니까",
    "얼마입니까",
    "얼마인지",
    "표시해",
    "표시하고",
    "적어",
}
_WORD = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*|[가-힣]+|[^\W\d_]+", re.UNICODE)


# Only split at a field delimiter. Preserve times, URL schemes and source offsets.
_FIELD = re.compile(
    r"^(?P<label>[^:：\n]{1,200}?)(?:(?<!\d)[:：]|[:：](?!\d))(?!//)\s*(?P<value>\S.*)$"
)
_YEAR = re.compile(r"(?:19|20)\d{2}")
_QUARTER = re.compile(r"q[1-4]")
_SUBFIELD = re.compile(r"[;；|]\s*(?=[^:：;；|\r\n]{1,100}[:：](?!//)\s*\S)")
_NUMBER = r"(?<![\d.,])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_PARTICLE = re.compile(
    r"(인가요|입니까|입니다|인가|이란|에서|으로|까지|았나요|나요|[을를의은는이가와과에로])$"
)
_PARTICLES = {"은", "는", "이", "가", "을", "를", "의", "에", "와", "과", "으로", "로"}
_QUESTION_WORD = re.compile(
    r"(?:누가|어느|뭘까(?:요)?|(?:무엇|뭐|누구|언제|어디)(?:야|일까(?:요)?|인가요?|인지|예요|죠|지)?)"
)
_EXTREME = {"최고": "maximum", "최대": "maximum", "최소": "minimum", "최저": "minimum"}
_KEY_VARIANTS = {"판매액": "매출", "매출액": "매출", "실험실": "실험"}
_COMPOUNDS = re.compile(
    r"(보증|충전|사용|배송|환불|반품|운영|영업|근무|점검|검사|결제|적재|출하)"
    r"(시간|기간|기한|일수|시각|주기|간격|중량|단가|수량)"
)
# A partial match can silently change which price, weight or financial metric is asked for.
_SCOPED_METRICS = {
    "price",
    "costs",
    "margin",
    "weight",
    "가격",
    "단가",
    "요금",
    "중량",
    "무게",
    "영업비용",
    "순이익률",
}
_UNIT_TERMS = {"kg", "usd", "cm", "mm", "km", "gb", "mb", "원", "명", "개월"}


def _terms(text: str, korean: bool) -> set[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"천\s*단위\s*구분\s*(?:기호|자)\s*없이", "", normalized)
    normalized = re.sub(r"(?:숫자|수치)(?:만|로)\s*(?:적어|표시해|답해)", "", normalized)
    normalized = re.sub(r"(\d{4})년", r"\1 ", normalized)
    normalized = re.sub(r"([1-4])분기", r"q\1 ", normalized)
    normalized = re.sub(r"\bhow\s+long\b", "", normalized)
    if korean:
        normalized = _COMPOUNDS.sub(r"\1 \2", normalized)
        normalized = re.sub(r"정기\s*(?=검사|점검)", "", normalized)
        normalized = re.sub(r"무상\s*수리\s*(?:기한|기간)", "무상 보증 기간", normalized)
        normalized = re.sub(r"한\s*(?:대가|번에)", "", normalized)
        normalized = re.sub(r"(?:들|실을|탑재할)\s*수\s*있는", "적재", normalized)
        normalized = re.sub(r"(?<=\s)발표한\s+", "", normalized)
        normalized = re.sub(r"\b몇\s*대(?:를|가)?\s*", "수량 ", normalized)
        normalized = re.sub(r"출하(?:됐|되었)(?:나요|습니까)", "출하", normalized)
    terms: set[str] = set()
    for word in _WORD.findall(normalized):
        if word in _IGNORE or word in _PARTICLES:
            continue
        if re.match("[가-힣]", word) and word not in _TERMS and len(word) > 2:
            word = _PARTICLE.sub("", word)
        if not word or word in _IGNORE or word in _PARTICLES:
            continue
        word = _KEY_VARIANTS.get(word, word)
        if korean and word in _TERMS:
            terms.update(_TERMS[word].split())
        else:
            terms.add(_EXTREME.get(word, word))
    if korean and "payload" in terms:
        if terms.intersection({"weight", "한도"}):
            terms.difference_update({"weight", "한도"})
            terms.add("capacity")
        if "capacity" in terms:
            terms.add("maximum")
    return terms


_REF_PRODUCT = re.compile(r"(?<![가-힣])(?:그|해당|위)\s*(?:모델|제품)")
_REF_QUARTER = re.compile(r"(?<![가-힣])(?:그|해당|위)\s*분기")


def resolve_references(question: str, previous: str | None) -> str | None:
    """Use only an explicit previous question, never the answer or a sibling case."""
    if not (_REF_PRODUCT.search(question) or _REF_QUARTER.search(question)):
        return question
    terms = _terms(previous or "", False)
    if _REF_PRODUCT.search(question):
        skus = {t for t in terms if _is_id(t) and not _QUARTER.fullmatch(t)}
        if len(skus) != 1:
            return None
        question = _REF_PRODUCT.sub(next(iter(skus)), question)
    if _REF_QUARTER.search(question):
        quarters = {t for t in terms if _QUARTER.fullmatch(t)}
        years = {t for t in terms if _YEAR.fullmatch(t)}
        if len(quarters) != 1 or len(years) > 1:
            return None
        period = " ".join(sorted(years) + list(quarters))
        question = _REF_QUARTER.sub(period, question)
    return question


def _pair_labels(text: str) -> tuple[str, str] | None:
    joins = []
    for match in re.finditer(r"(?<=\S)[과와]\s+|\s+및\s+", text):
        prev = text[match.start() - 1]
        particle = match[0][0]
        if particle in "과와" and "가" <= prev <= "힣":
            # 과 follows a syllable with a final consonant, 와 an open syllable.
            # A noun ending in 과 (e.g. 사과) can otherwise create a spurious split.
            has_final = (ord(prev) - ord("가")) % 28 != 0
            if has_final != (particle == "과"):
                continue
        joins.append(match)
    if len(joins) != 1:
        return None
    join = joins[0]
    left, right = text[: join.start()].strip(), text[join.end() :].strip()
    return (left, right) if left and right else None


def split_question(question: str) -> tuple[str, ...]:
    """Split a pair only on explicit distributive wording. Never consult reference answers."""
    parts = re.split(r"\s+각각(?:\s+|$)", question.strip(), maxsplit=1)
    if len(parts) != 2 or not (labels := _pair_labels(parts[0])):
        return (question,)
    left, right = labels

    # Share unambiguous qualifiers, preserving explicit overrides in the second field.
    first, second = _terms(left, False), _terms(right, False)
    shared = []
    for matches in (
        lambda t: _is_id(t) and not _QUARTER.fullmatch(t),
        _YEAR.fullmatch,
        _QUARTER.fullmatch,
    ):
        choices = [t for t in first if matches(t)]
        if len(choices) == 1 and not any(matches(t) for t in second):
            shared.append(choices[0])
    right = " ".join([*shared, right])
    units = re.findall(r"(?<![a-z])(?:kg|usd|cm|mm|km|gb|mb)(?![a-z])|%", parts[1].lower())
    if len(units) == 2:
        left += " " + units[0]
        right += " " + units[1]
    return (left, right)


# Only infer an answer type that is explicitly named in the question. Keep the
# complete passage when more than one value could answer it.
_PROSE_VALUES = (
    ("margin", _NUMBER + r"\s*%"),
    ("headcount", _NUMBER + r"(?=\s+employees\b)"),
    ("version", r"(?<![\w.])\d+\.\d+(?:\.\d+)+(?![\w-]|\.\d)"),
    ("warranty", _NUMBER + r"\s+(?:days?|months?|years?)\b"),
)


def numeric_span(question: str, text: str) -> tuple[int, int] | None:
    """Select a unique quantity by requested unit or named metric from prose."""
    normalized = question.casefold()
    requested = _terms(normalized, False) & _UNIT_TERMS
    if "%" in question:
        requested.add("%")
    if re.search(r"몇\s*대|how many units", normalized) and not requested:
        counts = list(re.finditer(_NUMBER + r"(?=\s*(?:units?\b|대))", text, re.I))
        if len(counts) == 1:
            return counts[0].span()
    if not requested:
        terms = _terms(question, True)
        types = [(name, pattern) for name, pattern in _PROSE_VALUES if name in terms]
        if len(types) == 1:
            metric, pattern = types[0]
            matches = list(re.finditer(pattern, text, re.IGNORECASE))
            # Avoid borrowing a quantity from another clause or stripping "up to".
            prefix = (
                rf"\b{metric}(?:\s+period)?(?:\s+at launch)?\s+"
                r"(?:(?:is|was|reached|grew to|rose to|fell to)\s+)?$"
            )
            if len(matches) == 1 and re.search(prefix, text[: matches[0].start()], re.I):
                return matches[0].span()
    if len(requested) != 1:
        return None
    unit = next(iter(requested))
    matches = list(
        re.finditer(_NUMBER + r"\s*" + re.escape(unit) + r"(?![a-z])", text, re.IGNORECASE)
    )
    return matches[0].span() if len(matches) == 1 else None


@dataclass(frozen=True)
class Passage:
    source: str
    start: int
    text: str
    terms: set[str]
    value_start: int | None
    truncated: bool
    context: set[str]


@dataclass(frozen=True)
class Index:
    corpus: list[Passage]
    counts: Counter[str]


def _document_scope(text: str, korean: bool) -> set[str]:
    # Allow a unique title or reporting period to qualify rows across this file.
    # Mixed identifiers never supply an implicit product or quarter.
    first = next((v.strip() for v in text.splitlines() if v.strip()), "")
    scope: set[str] = set()
    if len(first) <= 120 and not _FIELD.match(first) and not first.endswith((".", "?", "!")):
        scope = _terms(first, korean)
    vocabulary = _terms(text, korean)
    skus = {t for t in vocabulary if _is_id(t) and not _QUARTER.fullmatch(t)}
    if len(skus) > 1:
        scope -= skus
    years = {w for w in vocabulary if _YEAR.fullmatch(w)}
    quarters = {w for w in vocabulary if _QUARTER.fullmatch(w)}
    scope -= years | quarters
    if korean and len(years) == len(quarters) == 1:
        scope.update(years | quarters)
    return scope


def _parts(text: str, size: int) -> Iterator[tuple[int, str, bool]]:
    for match in re.finditer(r"[^\r\n]+", text):
        starts = [match.start()]
        if _FIELD.match(match.group()):
            starts.extend(m.end() for m in _SUBFIELD.finditer(text, match.start(), match.end()))
        for start, end in zip(starts, [*starts[1:], match.end()], strict=True):
            if end != match.end():
                end = start + len(text[start:end].rstrip()) - 1
            for pos in range(start, end, size):
                raw = text[pos : min(pos + size, end)]
                if raw.strip():
                    yield pos + len(raw) - len(raw.lstrip()), raw.strip(), pos + size < end


def build_index(documents: list[Document], spec: Pipeline) -> Index:
    corpus: list[Passage] = []
    counts: Counter[str] = Counter()
    size = spec.chunk_size
    for doc in documents:
        heading = _document_scope(doc.text, spec.search == "korean")
        for begin, text, truncated in _parts(doc.text, size):
            if len(corpus) >= 1500:
                raise ValueError("Too many passages")
            field = _FIELD.match(text)
            # A value containing another field's name must not match that field.
            label = field["label"] if field else text
            terms = _terms(label, spec.search == "korean")
            context = heading - terms
            if any(_is_id(t) and not _QUARTER.fullmatch(t) for t in terms):
                context = {t for t in context if not _is_id(t) or _QUARTER.fullmatch(t)}
            if any(_YEAR.fullmatch(t) for t in terms):
                context = {t for t in context if not _YEAR.fullmatch(t)}
            if field:
                terms |= _terms(field["value"], False) & _UNIT_TERMS
            counts.update(terms | context)
            corpus.append(
                Passage(
                    doc.name,
                    begin,
                    text,
                    terms,
                    field.start("value") if field else None,
                    truncated,
                    context,
                )
            )
    return Index(corpus, counts)


def _check_conflicts(rows: list[Row]) -> None:
    """Check all equally specific candidates before top-K truncation, even for K=1."""
    eligible = [row for row in rows if not row["filter_reason"]]
    if not eligible or eligible[0]["value_start"] is None:
        return
    first = eligible[0]
    rivals = [
        row
        for row in eligible
        if row["value_start"] is not None
        and row["score"] == first["score"]
        and row["specificity"] == first["specificity"]
    ]
    if len({row["text"][row["value_start"] :] for row in rivals}) > 1:
        sources = list(dict.fromkeys(row["source"] for row in rivals))
        for row in eligible:
            row["filter_reason"] = "conflicting_evidence"
        first["conflict_sources"] = sources


def _is_id(term: str) -> bool:
    return bool(re.search("[a-z]", term) and re.search("[0-9]", term))


def retrieve(question: str, index: Index, spec: Pipeline) -> list[Row]:
    query = _terms(question, spec.search == "korean")
    ids = {t for t in query if _is_id(t)}
    content = query - ids
    words = {t for t in content if _QUESTION_WORD.fullmatch(t)} if spec.search == "korean" else set()
    subject = content - words
    if not subject:
        return []
    scoped_metric = bool(query & _SCOPED_METRICS)
    weights = {t: math.log((len(index.corpus) + 1) / (index.counts[t] + 1)) + 1 for t in query}
    rows: list[Row] = []
    for p in index.corpus:
        if not ids.issubset(p.terms | p.context) or not any(
            word not in _UNIT_TERMS and not _YEAR.fullmatch(word) for word in subject & p.terms
        ):
            continue
        missing = query - p.terms - p.context
        # Ignore interrogatives only for a complete subject or an explicit document scope.
        # Otherwise a single common word could turn an unrelated passage into an answer.
        ignore_words = bool(words and (missing <= words or subject & p.context))
        matched = query - missing
        if ignore_words:
            missing -= words
            matched -= words
        coverage = 1 - len(missing) / len(subject if ignore_words else content)
        reason = ""
        if p.truncated and p.value_start is not None:
            reason = "truncated_field"
        elif missing and (
            any(t.isdigit() or t in {"maximum", "minimum"} or t in _UNIT_TERMS for t in missing)
            or ((p.value_start is not None or scoped_metric) and spec.min_coverage >= 0.5)
        ):
            reason = "missing_constraints"
        elif coverage < spec.min_coverage:
            reason = "low_coverage"
        rows.append(
            {
                "source": p.source,
                "start": p.start,
                "text": p.text,
                "value_start": p.value_start,
                "score": round(math.fsum(weights[t] for t in matched), 4),
                "coverage": coverage,
                "missing": sorted(missing),
                "context": sorted(p.context & query),
                "filter_reason": reason,
                "specificity": len(p.terms - query - _UNIT_TERMS),
            }
        )
    rows.sort(key=lambda r: -r["score"])
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
    if spec.rerank:
        rows.sort(key=lambda r: (-r["coverage"], -r["score"], r["specificity"], len(r["text"])))
    _check_conflicts(rows)
    return rows[: spec.top_k]
