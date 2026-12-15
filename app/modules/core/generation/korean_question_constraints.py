"""Conservative checks on the attributed statement, independent of model scores."""

import re

# Only treat an explicit contrast as a veto. Silence is not a contradiction.
_DIRECTIONS = (
    ("증가|상승|인상|확대|올랐|늘었", "감소|하락|인하|축소|내렸|줄었"),
    ("후임|후계", "전임|전임자"),
    ("인수한|인수했|사들인", "매각한|매각했|팔아넘긴"),
    ("승리|이겼|우승하", "패배|패했|졌으"),
    ("찬성|지지했", "반대|반발했"),
)
_PAIRS = [(re.compile(a), re.compile(b)) for a, b in _DIRECTIONS]
_YEAR = re.compile(r"(?<!\d)(\d{4})\s*년")
_HOURS = re.compile(r"(?<![가-힣0-9.,])([한두세네]|다섯|여섯|일곱|여덟|아홉|열|\d+)\s*시간")
_NUMBERS = dict(zip("한 두 세 네 다섯 여섯 일곱 여덟 아홉 열".split(), range(1, 11), strict=True))
_SUBJECT = re.compile(
    r"^\s*([가-힣A-Za-z]{3,})(?:에서|에서는|에서의|에게|으로부터|의|은|는|이|가)\s"
)
_GENERIC = {"우리나라", "그중에서", "사람들", "대부분", "이들", "전세계", "세계에서"}
_ALIAS = re.compile(r"[A-Z]{2,}|[가-힣]{2,}\s*[(（]")


def incompatible(question: str, quote: str, title: str, body: str) -> bool:
    hours = {str(_NUMBERS.get(t, t)) for t in _HOURS.findall(question)}
    if hours and not hours.issubset(str(_NUMBERS.get(t, t)) for t in _HOURS.findall(quote)):
        return True
    years = set(_YEAR.findall(question))
    if years and not years.issubset(_YEAR.findall(title + " " + body)):
        return True
    for forward, backward in _PAIRS:
        asks_a, asks_b = bool(forward.search(question)), bool(backward.search(question))
        says_a, says_b = bool(forward.search(quote)), bool(backward.search(quote))
        if asks_a != asks_b and says_a != says_b and asks_a != says_a:
            return True
    return False


def missing_subject(question: str, title: str, body: str) -> bool:
    """Require subject evidence to overrule a refusal. Allow partial spellings and aliases."""
    match = _SUBJECT.search(question)
    if not match or match[1] in _GENERIC:
        return False
    subject = match[1].casefold()
    text = "".join((title + " " + body).casefold().split())
    if subject in text or _ALIAS.search(question):
        return False
    return not any(subject[i : i + 2] in text for i in range(len(subject) - 1))
