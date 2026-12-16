"""Find named roles and dates in a single article, retaining the original source coordinates."""

from __future__ import annotations

import re
from itertools import pairwise
from typing import TYPE_CHECKING

from .korean_evidence_safety import safe_mention
from .korean_span_reader import _cited_span

if TYPE_CHECKING:
    from .korean_joint_reader import Reading, Row


def _executive(question: str, item: Reading, row: Row) -> Row | None:
    """An organization is not the person who represents it."""
    title = item.document["title"]
    company = re.match(r"([A-Z]{2,10})\s", question)
    if (
        not company
        or not title.startswith(company[0])
        or not row["answer"].startswith(company[1])
        or not re.search(
            r"(?:회사의?\s*)?(?:대표|대표이사|CEO)(?:의)?\s*(?:이름|성명|는\s*누구)", question
        )
        or re.search(r"전임|후임|당시|설립자|창업자|각각|역대|공동|\d", question)
        or item.span.score < 4
        or item.support <= 2
    ):
        return None
    body = item.document["content"]
    owner = re.escape(company[1])
    roles = list(
        re.finditer(r"(?<!\w)" + owner + r"\s+(?:대표이사|대표|CEO)(?=[은는이가의\s,.])", body)
    )
    if len(roles) != 1:
        return None
    prefix = body[: roles[0].start()]
    name = re.search(
        r"(?:^|[.!?。]\s+|\n)([가-힣]{1,10}(?: [가-힣]{1,10}){0,2})\([A-Za-z .-]{3,45}\)\s+$",
        prefix,
    )
    if not name or len(name[1]) < 2:
        return None
    cited = _cited_span(
        body,
        item.span.document_index,
        row["source_id"],
        name.start(1),
        name.end(1),
        item.span.score,
    )
    if roles[0].end() > cited.quote_end or re.search(
        r"아닌|아니|사칭|내정|후보|퇴임|전임|정정|부인", cited.quote
    ):
        return None
    return vars(cited)


def _speaker(question: str, item: Reading, row: Row) -> Row | None:
    """Link a later surname and position to a unique earlier full introduction."""
    named = re.fullmatch(
        r"([가-힣]{2,5})\s+(교수|기자|대표|위원|감독|애널리스트|연구원|변호사)", row["answer"]
    )
    if (
        not named
        or not re.search(r"이름|성명|누구", question)
        or not re.search(r"말한|발언|주장|언급|강조|밝힌|설명", question)
        or row["start"] != item.span.start
        or item.span.score < 4
        or item.support < 2
    ):
        return None
    body = item.document["content"]
    if not re.match(r'[은는이가]\s*[“"]', body[row["end"] :]):
        return None
    names = list(
        re.finditer(
            r"(?<!\w)("
            + named[1]
            + r"\s+[가-힣]{2,6})\s+(?:[A-Z]{2,10}\s+)?(?:선임\s+|수석\s+)?"
            + named[2]
            + r"[은는이가]",
            body,
        )
    )
    if len(names) != 1 or names[0].end() > row["start"]:
        return None
    target = names[0]
    a, b = target.span(1)
    if not any(s.start == a and s.end == b and s.score > 0 for s in item.alternatives):
        return None
    left = max(body.rfind(mark, 0, a) for mark in ".!?\n") + 1
    quote = body[left : row["quote_end"]]
    if len(quote) > 620 or re.search(r"동명이인|정정|아니라|오보|허위|반박", quote):
        return None
    return {**row, "start": a, "end": b, "answer": target[1], "quote_start": left, "quote": quote}


_DAYS = {"첫": 1, "첫째": 1, "둘째": 2, "셋째": 3, "넷째": 4, "다섯째": 5, "여섯째": 6, "일곱째": 7}


def _schedule(question: str, item: Reading, row: Row) -> Row | None:
    """Prefer the requested day in a consecutive schedule over its introductory list."""
    ordinal = re.search(r"(?<!\w)(" + "|".join(_DAYS) + r")\s*날", question)
    body, answer = item.document["content"], row["answer"]
    if (
        not ordinal
        or item.support < 2
        or not re.fullmatch(r"[가-힣A-Za-z]{2,15}", answer)
        or body.count(answer) < 2
        or re.search(r"부터|각각|전날|다음날|연기|취소", question)
    ):
        return None
    days = list(re.finditer(r"[▲▶▪]\s*(\d{1,2})일\s+", body))
    position = _DAYS[ordinal[1]] - 1
    if len(days) < max(position + 1, 2) or len(days) > 120:
        return None
    starts = (
        [0]
        + [i for i in range(1, len(days)) if int(days[i][1]) <= int(days[i - 1][1])]
        + [len(days)]
    )
    candidates = []
    for left, right in pairwise(starts):
        if right - left < max(position + 1, 2):
            continue
        numbers = [int(m[1]) for m in days[left:right]]
        if not 1 <= numbers[0] <= numbers[-1] <= 31 or numbers != list(
            range(numbers[0], numbers[0] + len(numbers))
        ):
            continue
        index = left + position
        start = days[index].start()
        limit = days[index + 1].start() if index + 1 < len(days) else len(body)
        text = body[start:limit].rstrip()
        if (
            len(text) > 200
            or text.count(answer) != 1
            or re.search(r"취소|변경|연기|미정", text)
            or not any(
                token in text and token in question
                for token in (
                    "쿠폰",
                    "할인",
                    "행사",
                    "공연",
                    "출연",
                    "세션",
                    "발표",
                    "강연",
                    "특강",
                )
            )
        ):
            continue
        candidates.append((start, text))
    if len(candidates) != 1:
        return None
    start, text = candidates[0]
    a = start + text.index(answer)
    return safe_mention(
        item.document,
        row,
        {
            **row,
            "start": a,
            "end": a + len(answer),
            "quote_start": start,
            "quote_end": start + len(text),
            "quote": text,
        },
    )


def term_origin(question: str, readings: list[Reading]) -> Reading | None:
    """Match a named originator to an independent first-use statement in the same article."""
    if len(readings) < 2 or not re.search(r"기업|회사|단체|기관|매체|웹사이트", question):
        return None
    title = readings[0].document["title"]
    if not 2 <= len(title) <= 35 or not re.match(
        re.escape(title)
        + r"(?:이?라는|이?란)?\s+(?:용어|표현|명칭)[을를]\s*(?:처음|최초로)\s*(?:사용|쓴|제시)",
        question,
    ):
        return None
    matches = []
    for x in readings:
        span = x.span
        if (
            x.document["title"] != title
            or x.support < 3
            or span.score < 12
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{1,35}|[가-힣]{2,16}", span.answer)
            or not re.search(r"시작되|유래했|처음\s*사용", span.quote)
            or re.search(r"아니|않|가설|추정|의혹|정정|다른", span.quote)
        ):
            continue
        date = re.search(
            r"이\s*(?:용어|표현|명칭)[은는]\s+(\d{4}년)\s*\d{1,2}월\s*\d{1,2}일\s+"
            + re.escape(span.answer)
            + r"\s+(?:웹사이트|회사|매체|기관|단체)[이가]",
            span.quote,
        )
        if date and any(
            y.document["id"] != x.document["id"]
            and y.document["title"] == title
            and y.support > 2
            and title in y.span.quote
            and date[1] in y.span.quote
            and re.search(r"(?:처음으로|최초로).{1,36}사용", y.span.quote)
            and not re.search(r"다른|아니|않|정정|가설|추정|의혹", y.span.quote)
            for y in readings
        ):
            matches.append(x)
    return matches[0] if len(matches) == 1 else None


def record_evidence(question: str, item: Reading, row: Row) -> Row:
    return (
        _executive(question, item, row)
        or _speaker(question, item, row)
        or _schedule(question, item, row)
        or row
    )
