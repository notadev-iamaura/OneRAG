"""Prefer an unambiguous repeated occurrence whose clause covers all competing question terms."""

import re
from collections.abc import Callable, Sequence
from typing import Any

from .korean_adjudication import _sentences

# Generic question scaffolding contributes no entity or factual condition.
_FUNCTION = frozenset("누구 어디 언제 얼마 무엇 어느 무슨 어떤 몇 것 수 하 되 있 이 그 때 것 사람 시기 이름 때문".split())


def select(
    question: str, document: dict[str, Any], span: dict[str, Any], tokenize: Callable[[str], Sequence[str]],
) -> dict[str, Any]:
    body, answer, original = document["content"], span["answer"], span["start"]
    if (span["source_id"] != document["id"] or not answer or body[original:span["end"]] != answer
            or not 0 <= span["quote_start"] <= original < span["end"] <= span["quote_end"] <= len(body)
            or body[span["quote_start"]:span["quote_end"]] != span["quote"]):
        raise ValueError("Unverified initial source span")
    positions = [m.start() for m in re.finditer(re.escape(answer), body[:3600])]
    if len(positions) < 2 or original not in positions:
        return span
    terms = set(tokenize(question)) - set(tokenize(answer)) - _FUNCTION
    candidates: list[tuple[int, int, int, set[str]]] = []
    for left, sentence in _sentences(body[:3600]):
        right = left + len(sentence)
        included = [a for a in positions if left <= a and a + len(answer) <= right]
        if included:
            covered = terms.intersection(tokenize(sentence.replace(answer, " ")))
            candidates.extend((a, left, right, covered) for a in included)
    first = next((c for c in candidates if c[0] == original), None)
    if first is None:
        return span
    # With ties or competing conditions in different sentences, retain the original attribution.
    selected = [c for c in candidates if len(c[3]) >= 2 and all(
        other[0] == c[0] or c[3] > other[3] for other in candidates)]
    if len(selected) != 1 or selected[0][0] == original:
        return span
    a, left, right, _ = selected[0]
    return {**span, "start": a, "end": a + len(answer), "quote_start": left, "quote_end": right, "quote": body[left:right]}


_DAY = re.compile(r"\d{1,2}일")
_PERSON = re.compile(r"(?<![가-힣])([가-힣]{2,4})\s*씨(?:의|가|는|를|에게)(?:\s|$)")
_ROLE = re.compile(r"(?:회장|사장|대표|감독|장관|의원|교수|시장|이사|위원장)")
_DENIAL = re.compile(r"부인했|반박했|아니라고|하지\s*않|오보|정정|사실무근|[\\/\n]")


def adjacent_attribution(
    question: str, document: dict[str, Any], span: dict[str, Any]
) -> dict[str, Any]:
    """Disambiguate repeats only when a unique nearby sentence explicitly links the named person."""
    answer, body = span["answer"], document["content"]
    visitor = _PERSON.search(question) if _DAY.fullmatch(answer) else None
    speaker = re.fullmatch(r"[가-힣]{3,4}", answer) and re.search(
        r"주장|말한|밝힌|설명한|강조한|발언|제안한|전한", question
    )
    if (
        not (visitor or speaker)
        or body.count(answer) < 2
        or span["end"] > 3600
        or len(question) > 512
        or not answer
    ):
        return span
    anchors = set(re.findall(r"[가-힣A-Za-z0-9]{3,}", question))
    anchors = {t[:-1] if len(t) > 3 and t[-1] in "을를이가의에은는" else t for t in anchors}
    sentences = _sentences(body[:3600])
    choices = []
    for i, (left, line) in enumerate(sentences):
        if line.count(answer) != 1:
            continue
        at = left + line.index(answer)
        if visitor:
            if not any(term in line and term != answer for term in anchors) or re.search(
                r"\d{1,2}일", line.replace(answer, "")
            ):
                continue
            link = re.compile(r"(?<![가-힣])" + visitor[1] + r"\s*씨")
        else:
            role = _ROLE.search(line, at - left + len(answer))
            if not role or role.start() - (at - left + len(answer)) > 15:
                continue
            link = re.compile(r"(?<![가-힣])" + answer[0] + r"\s*" + role[0] + r"[은는이가]")
        for right_start, continuation in sentences[i + 1 : i + 5]:
            right = right_start + len(continuation)
            context = body[left:right]
            if (
                len(context) > 480
                or context.count(answer) > 1
                or _DENIAL.search(context)
                or (
                    visitor
                    and re.search(
                        r"\d{1,2}일|다음\s*날|이튿날|전날|지난주|며칠\s*(?:뒤|전)", continuation
                    )
                )
            ):
                break
            if subject := link.search(continuation):
                if visitor or sum(term in continuation[subject.end() :] for term in anchors) >= 2:
                    choices.append((at, left, right))
                break
            if speaker and _ROLE.search(continuation):
                break
    if len(choices) != 1 or choices[0][0] == span["start"]:
        return span
    at, left, right = choices[0]
    return {
        **span,
        "start": at,
        "end": at + len(answer),
        "quote": body[left:right],
        "quote_start": left,
        "quote_end": right,
    }
