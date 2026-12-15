"""Verify Korean year references from a single contiguous passage."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .korean_joint_reader import Reading, Row

_YEARS = re.compile(r"(?<!\d)(\d{4})\s*년(?!대)")
_PERIOD = re.compile(r"(?<!\d)(\d{4})년부터\s*([2-9]|10)년\s*(?:동안|간)")
_METRIC = re.compile(r"([가-힣]{1,16}[률율])(?:은|는|이|가|의|\s)")
_RATE = re.compile(
    r"(?<!\d)(\d{4}년)\s*(?:[가-힣 ]{1,35}?[은는이가]\s*)?"
    r"([+-]?\d{1,3}(?:\.\d+)?)\s*%(?!p|포인트|대|\s*(?:이상|이하|미만|초과))"
)
_ELAPSED = re.compile(
    r"(?<!\d)(\d{4})년(?:에|에는)?\s+[^.!?\n]{1,120}[.]\s*그로부터\s*"
    r"([1-9]\d?)년(?:이\s*(?:흐른|지난)|\s*후)\s+"
)


_OFFICE_QUESTION = re.compile(
    r"^\s*(\d{4})년(?:에|의)?\s+([가-힣]{2,12}?)(?:의)?\s+"
    r"(대통령|총리|수상|국왕|여왕|황제|총독|시장|감독|회장)(?:은|는|이|가)?\s*누구"
)
_TENURE = r"\s*\((\d{4})년\s*[~∼–-]\s*(\d{4})년\)"


def office_holder(question: str, quote: str, answer: str) -> bool:
    """Resolve only an interior year of an explicit term of office, never a lifespan."""
    match = _OFFICE_QUESTION.match(question)
    if not match or not re.fullmatch(r"[가-힣]{2,12}(?:\s+[가-힣]{1,10}){0,4}", answer):
        return False
    subject = r"^\s*" + re.escape(answer) + r"(?:\([^()\n]{0,130}\))?[은는이가]\s+"
    office = match[2] + r"(?:의)?\s+(?:제?\s*\d+대\s*)?"
    for clause in (_TENURE + r"\s*" + match[3], match[3] + _TENURE):
        term = re.match(subject + office + clause, quote)
        if term and int(term[1]) < int(match[1]) < int(term[2]):
            return not re.search(r"아니|않|거짓|가상|후보|가정|가설", quote)
    return False


def more_precise_date(question: str, item: Reading, others: list[Reading]) -> bool:
    """Prefer an attested day over a bare year for the same named subject and year."""
    if not re.search(r"언제|일자|날짜", question) or re.search(
        r"몇\s*년|어느\s*해|연도|해는|년도|언제부터|언제까지", question
    ):
        return False
    span = item.span
    date = re.fullmatch(r"(\d{3,4}년)\s*\d{1,2}월\s*\d{1,2}일", span.answer)
    title = item.document["title"]
    if not date or len(title) < 2 or title not in question or title not in span.quote:
        return False
    peers = [
        x for x in others if x.document["title"] == title and x.support > 1 and x.span.score > 8
    ]
    return (
        item.support > 1
        and span.score > 8
        and any(x.span.answer == date[1] for x in peers)
        and not any(
            x.span.answer.startswith(date[1]) and x.span.answer not in (date[1], span.answer)
            for x in peers
        )
    )


def _comparison(question: str, body: str) -> tuple[int, int, int, int] | None:
    """Only compare one named percentage with every requested year and a unique extremum."""
    period = _PERIOD.search(question)
    if not period or not re.search(r"해는|연도는|몇\s*년", question):
        return None
    lower = bool(re.search(r"가장\s*(?:낮|작)|최저", question))
    higher = bool(re.search(r"가장\s*(?:높|크|큰)|최고", question))
    metrics = set(_METRIC.findall(question))
    if lower == higher or len(metrics) != 1:
        return None
    first, count = map(int, period.groups())
    years = set(range(first, first + count))
    rates = [m for m in _RATE.finditer(body) if int(m[1][:-1]) in years]
    if len(rates) != count or {int(m[1][:-1]) for m in rates} != years:
        return None
    # Inline pairs and a compact enumeration must each identify the same measure.
    metric = metrics.pop()
    if len(_YEARS.findall(question)) != 1 or len(_PERIOD.findall(question)) != 1:
        return None
    for m in rates:
        prefix = body[m.end(1) : m.start(2)].strip()
        if prefix and (metric not in prefix or prefix[:-1] not in question):
            return None
        if not prefix:
            suffix = re.split(r"[.!?](?!\d)|\n", body[m.end() : m.end() + 95], maxsplit=1)[0]
            if metric not in suffix or set(_METRIC.findall(suffix)) - {metric}:
                return None
    left = max(body.rfind(mark, 0, rates[0].start()) for mark in ".!?\n") + 1
    stop = re.search(r"[.!?](?!\d)|\n", body[rates[-1].end() :])
    right = rates[-1].end() + stop.end() if stop else len(body)
    if (
        right - left > 600
        or metric not in body[left:right]
        or re.search(r"예상|전망|추정|아니라|정정|부인|목표|잠정", body[left:right])
    ):
        return None
    values = [Decimal(m[2]) for m in rates]
    target = (min if lower else max)(values)
    if values.count(target) != 1:
        return None
    answer = rates[values.index(target)]
    return left, answer.start(1), answer.end(1), right


def calendar_context(question: str, item: Reading, chosen: Row) -> Row:
    """Preserve the premise alongside the selected literal in the public quote."""
    body = item.document["content"]
    if item.support <= 2 or item.span.score <= 4:
        return chosen
    if _PERIOD.search(question) and re.fullmatch(r"\d{4}년", chosen["answer"]):
        match = _comparison(question, body)
        if match:
            left, a, b, right = match
            if left <= chosen["start"] < chosen["end"] <= right and left <= item.span.start < right:
                return {
                    **chosen,
                    "answer": body[a:b],
                    "start": a,
                    "end": b,
                    "quote": body[left:right],
                    "quote_start": left,
                    "quote_end": right,
                }
    years = _YEARS.findall(question)
    if len(years) == 1 and years[0] not in _YEARS.findall(body):
        left = max(0, chosen["start"] - 220)
        part = body[left : chosen["start"]]
        for anchor in _ELAPSED.finditer(part):
            if _elapsed_year(anchor, part) == int(years[0]):
                at = left + anchor.start()
                first = max(body.rfind(mark, 0, at) for mark in ".!?\n") + 1
                if at - first > 60:
                    continue
                return {**chosen, "quote": body[first : chosen["quote_end"]], "quote_start": first}
    return chosen


def _elapsed_year(anchor: re.Match[str], before: str) -> int | None:
    tail = before[anchor.end() :]
    if len(tail) > 65 or re.search(r"[.!?\n]|\d+년|이듬해|다음\s*해|전년도|이후|이전", tail):
        return None
    if len(_YEARS.findall(anchor[0])) != 1 or re.search(
        r"예상|전망|추정|아니라|정정|부인|예정", anchor[0]
    ):
        return None
    return int(anchor[1]) + int(anchor[2])


def remaining_conditions(question: str, row: Row) -> str:
    """Remove only temporal constraints proven by this exact quote before numeric checks."""
    quote = row["quote"]
    a, b = row["start"] - row["quote_start"], row["end"] - row["quote_start"]
    if office_holder(question, quote, row["answer"]):
        return _YEARS.sub("", question, count=1)
    if period := _PERIOD.search(question):
        match = _comparison(question, quote)
        if match and match[1:3] == (a, b):
            return question[: period.start()] + question[period.end() :]
    years = list(_YEARS.finditer(question))
    if len(years) == 1 and (anchor := _ELAPSED.search(quote[:a])):
        if _elapsed_year(anchor, quote[:a]) == int(years[0][1]):
            return _YEARS.sub("", question, count=1)
    return question
