"""Select Korean definitions from verified passages without joining different sources."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .korean_source_focus import _NEGATED

if TYPE_CHECKING:
    from .korean_joint_reader import Reading, Row


def _defining_phrase(question: str, item: Reading, row: Row) -> Row | None:
    span = item.span
    name = item.document["title"]
    if (
        item.support > 2
        and span.score > 8
        and span.answer == row["answer"]
        and span.start == row["start"]
        and name
        and row["quote"].lstrip().startswith(name)
        and not _NEGATED.search(row["quote"])
    ):
        # A quoted description can be attached to a second headword.
        # Require both the coordinated phrase and the exact second term.
        description = re.fullmatch(
            r"(.{12,128}?)[을를]\s*무엇이라고\s*(?:하나요|하는가|합니까|하나)[?？]?",
            question.strip(),
        )
        tail = item.document["content"][span.end : row["quote_end"]]
        if description and name == span.answer:
            alias = re.match(
                r"(?:\([^()\n]{1,60}\))?\s+또는\s+([가-힣 ]{2,25}?)(?:</b>)?[은는]\s+"
                + re.escape(description[1])
                + r"(?:\[\d+\])?[을를]\s*(?:뜻|의미|가리)",
                tail,
            )
            if alias:
                a, b = span.end + alias.start(1), span.end + alias.end(1)
                starts = {s.start for s in item.alternatives if s.score > 8 and s.end == b}
                if {span.start, a} <= starts:
                    return {**row, "answer": alias[1], "start": a, "end": b}
        # Complete the defining category, not a bare list of its components.
        concept = re.fullmatch(
            r"([가-힣]{2,12})\s+([가-힣]{2,8}?)(?:이란|란)\s*(?:무엇인가요?)?[?？]?",
            question.strip(),
        )
        if concept and name.startswith(concept[1]) and concept[1] in span.answer:
            category = re.match(
                r"[을를]\s+"
                + re.escape(concept[2])
                + r"[을를의]\s*(?:기반|기초)으로\s*하는\s+([가-힣]{2,10})(?=이다[.。])",
                tail,
            )
            if category and name.endswith(category[1]):
                end = span.end + category.end()
                if any(
                    s.start == span.start and s.end >= end and s.score > 4
                    for s in item.alternatives
                ):
                    return {**row, "answer": span.answer + category[0], "end": end}
    return None


def complete_definition(question: str, item: Reading, row: Row) -> Row | None:
    """Preserve a directly attached defining clause on an independently located term."""
    span = item.span
    name = item.document["title"]
    if defined := _defining_phrase(question, item, row):
        return defined
    # A short form can be introduced after the full definition. Keep the
    # complete predicate only when both names are explicitly linked.
    request = re.fullmatch(
        r"([가-힣]{2,24}?)(?:이란|란)\s*(?:무엇인가요?)?[?？]?", question.strip()
    )
    if request and item.support > 2 and name.startswith(request[1]) and name != request[1]:
        body = item.document["content"]
        prefix = body[row["quote_start"] : row["start"]]
        suffix = body[row["end"] : row["quote_end"]]
        alias = body[row["quote_end"] : row["quote_end"] + 100]
        if (
            re.fullmatch(r"\s*" + re.escape(name) + r"(?:\([^()\n]{0,90}\))?[은는]\s+", prefix)
            and re.fullmatch(r"[을를]\s*(?:말한다|뜻한다|의미한다)[.。]", suffix)
            and (
                also := re.match(
                    r"\s+"
                    + re.escape(request[1])
                    + r"(?:</b>)?(?:이?라고도|이?라) (?:부른다|한다)[.。]",
                    alias,
                )
            )
            and not _NEGATED.search(row["quote"])
            and 8 <= len(row["answer"]) <= 150
        ):
            b = row["quote_end"] - 1
            return {
                **row,
                "end": b,
                "answer": body[row["start"] : b],
                "quote_end": row["quote_end"] + also.end(),
                "quote": row["quote"] + also[0],
            }
    if (
        item.support <= 0
        or span.score <= 4
        or not name
        or len(name) < 2
        or not re.fullmatch(
            re.escape(name) + r"(?:이란|란|이란\s*것은)\s*(?:무엇(?:인가요?|입니까)?)?[?？]?",
            question.strip(),
        )
        or span.start != row["start"]
        or span.end > row["quote_end"]
        or not row["quote"].lstrip().startswith(name)
        or not span.answer.startswith(row["answer"])
        or not re.match(
            r"(?:으)?로서,\s*(?:특히|주로|구체적으로)\s+", span.answer[len(row["answer"]) :]
        )
        or not re.match(r"이다[.。]", item.document["content"][span.end :])
        or _NEGATED.search(span.answer)
        or re.search(r"[.\n!?。]|아니라|그러나|반면|다만", span.answer)
        or not any(
            alt.start == row["start"] and alt.end == row["end"] and alt.score > 3
            for alt in item.alternatives
        )
    ):
        return None
    return {**row, "end": span.end, "answer": span.answer}


def unit_definition(question: str, readings: list[Reading]) -> tuple[Reading, Row] | None:
    """When two passages give the same unit, cite the one that defines its magnitude."""
    owner = re.fullmatch(
        r"([가-힣 ]{2,20}?)의\s+((?:SI\s*|국제\s*)?단위)[는가]\s*(?:무엇(?:인가요?|입니까)?)?[?？]?",
        question.strip(),
    )
    if not owner:
        return None
    matching = []
    for item in readings:
        s = item.span
        if (
            item.document["title"] != owner[1]
            or item.support < 2
            or s.score < 12
            or _NEGATED.search(s.quote)
            or not question.startswith(s.quote[: s.start - s.quote_start].strip())
            or owner[2] not in s.quote[: s.start - s.quote_start]
        ):
            continue
        suffix = s.quote[s.end - s.quote_start :]
        if not re.fullmatch(r"[가-힣]{2,12}로", s.answer) or not re.match(
            r"\s*1\s*" + re.escape(s.answer[:-1]) + r"[은는]\s+\d", suffix
        ):
            continue
        unit = s.answer[:-1]
        if any(
            other.document["title"] == owner[1]
            and other.document["id"] != item.document["id"]
            and other.support >= 2
            and other.span.score >= 12
            and other.span.answer == unit
            and owner[2] in other.span.quote
            and not _NEGATED.search(other.span.quote)
            for other in readings
        ):
            matching.append((item, {**vars(s), "answer": unit, "end": s.end - 1}))
    return matching[0] if len(matching) == 1 else None
