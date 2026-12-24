"""Resolve a repeated numeric value in a Korean list of explicitly labeled facts."""

import re

_FACT_LABEL = r"(?<![\w])([가-힣]{2,})"
_QUESTION = re.compile(_FACT_LABEL + r"(?:은|는|이|가)\s*얼마(?:인가요|입니까|예요|야|죠|인가|였나요|였나)?\s*[?？]?\s*$")
_LABEL = re.compile(_FACT_LABEL + r"(?:은|는|이|가|도)\s*[:：]?\s*$")
_AFFIRMATIVE = re.compile(r"(?:이고|이며|입니다|이다|였습니다|이었다|였다)(?=$|[\s.!?。！？,])")
_SENTENCE_END = re.compile(r"(?<=[.!?。！？])\s+|\n+")


def numeric_citation_offset(question: str, quote: str, answer: str, selected: int) -> int:
    """Return a quote-relative offset. Ambiguous or nonparallel clauses keep the model's choice."""
    if not re.fullmatch(r"\d[\d.,]*(?:\s*[가-힣a-zA-Z%₩]+)?", answer) or quote.count(answer) < 2:
        return selected
    requested = _QUESTION.search(question)
    if requested is None or selected < 0 or quote[selected:selected + len(answer)] != answer:
        return selected
    left, right = 0, len(quote)
    for boundary in _SENTENCE_END.finditer(quote):
        if boundary.end() <= selected:
            left = boundary.end()
        elif boundary.start() > selected:
            right = boundary.start()
            break
    matches = list(re.finditer(re.escape(answer), quote[left:right]))
    if len(matches) < 2:
        return selected
    qualifier = question[:requested.start()].split()
    targets = []
    for occurrence in matches:
        start, end = left + occurrence.start(), left + occurrence.end()
        label = _LABEL.search(quote[left:start])
        if label is None or not _AFFIRMATIVE.match(quote, end):
            return selected
        prefix_words = quote[left:left + label.start()].split()
        if label[1] == requested[1] and (not qualifier or prefix_words[-len(qualifier):] == qualifier):
            targets.append(start)
    return targets[0] if len(targets) == 1 else selected
