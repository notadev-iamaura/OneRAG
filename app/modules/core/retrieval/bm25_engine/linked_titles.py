"""Promote candidates explicitly linked to top passages without replacing the first three hits."""

import re
import unicodedata
from typing import Any


def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())) + " "


def prioritize_linked_titles(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(candidates) < 5:
        return candidates
    titles = []
    bodies = []
    for doc in candidates:
        title = (doc.get("metadata") or {}).get("title") or ""
        title = _words(str(title).partition(" (")[0])
        titles.append(title if len(title.strip()) >= 4 else "")
        bodies.append(_words(doc["content"]))

    def priority(i: int) -> int:
        if i < 3:
            return i
        for j in range(3):
            if (titles[i] and titles[i] in bodies[j]) or (titles[j] and titles[j] in bodies[i]):
                return max(3, i - 3)
        return i

    return [candidates[i] for i in sorted(range(len(candidates)), key=priority)]


# A compound name can be split differently in the query and in a full sentence.
# Only use literal Korean terms from a bounded prefix of the user's question.
_ENDING = re.compile(
    r"(?:으로부터|에서는|에서의|에게서|까지|에서|으로|에게|은|는|을|를|의|과|와|이|가|에|로|부터|보다)$"
)


def prioritize_unique_mention(query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the leading three hits. A unique, corroborated mention may earn the next slot."""
    if len(candidates) <= 4:
        return candidates
    preferred = _nearby_match(query, candidates)
    if preferred is not candidates:
        return preferred
    # A long Korean name can be split at a different boundary in the query.
    # Look deeper only for a repeated literal that points to a single document.
    terms = {_ENDING.sub("", w) for w in re.findall(r"[가-힣]{5,}", query[:512])}
    anchors = {term for term in terms if len(term) >= 5}
    if not anchors:
        return candidates
    texts = [doc["content"][:12000] for doc in candidates[:64]]
    targets = set()
    for term in anchors:
        matches = [i for i, text in enumerate(texts) if term in text]
        if len(matches) == 1 and texts[matches[0]].count(term) >= 2:
            targets.add(matches[0])
    if len(targets) != 1:
        return candidates
    index = targets.pop()
    if index < 4:
        return candidates
    return candidates[:3] + [candidates[index]] + candidates[3:index] + candidates[index + 1 :]


def _nearby_match(query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words = set()
    for word in re.findall(r"[가-힣A-Za-z0-9]{3,}", query[:512]):
        term = _ENDING.sub("", word)
        if len(term) >= 4:
            term = re.sub(r"(?:씨|님)$", "", term)
        if len(term) >= 3 and re.search("[가-힣]", term):
            words.add(term)
    texts = [doc["content"][:12000] for doc in candidates[:32]]
    unique: set[int] = set()
    for word in words:
        hits = [i for i, text in enumerate(texts) if word in text]
        if len(hits) == 1:
            unique.add(hits[0])
    if len(unique) != 1:
        return candidates
    index = next(iter(unique))
    if index < 4:
        return candidates
    matches = [word for word in words if word in texts[index]]
    if max(map(len, matches)) < 6 and not any(
        a not in b and b not in a for a in matches for b in matches
    ):
        return candidates
    return candidates[:3] + [candidates[index]] + candidates[3:index] + candidates[index + 1 :]
