"""Count outside pull requests without publishing names or assuming adoption."""

import json
import sys
from collections import Counter
from collections.abc import Iterable
from typing import Any


def summarize(records: Iterable[dict[str, Any]]) -> dict[str, int]:
    seen: set[int] = set()
    submitted: Counter[str] = Counter()
    merged: Counter[str] = Counter()
    unknown = 0
    for row in records:
        number, accepted = row["number"], row["merged"]
        if type(number) is not int or number < 1 or type(accepted) is not bool or number in seen:
            raise ValueError("Invalid or repeated pull request")
        seen.add(number)
        login = row["author"]
        if not isinstance(login, str) or not login.strip() or not row["type"]:
            unknown += 1
            continue
        author = login.strip().casefold()
        if row["type"] != "User" or author == "notadev-iamaura" or author.endswith("[bot]"):
            continue
        submitted[author] += 1
        if accepted:
            merged[author] += 1
    if not seen:
        raise ValueError("Expected a complete GitHub pull request export")
    return {
        "pull_requests_scanned": len(seen),
        "unknown_author": unknown,
        "outside_submissions": submitted.total(),
        "outside_authors": len(submitted),
        "authors_with_multiple_submissions": sum(n > 1 for n in submitted.values()),
        "outside_merged": merged.total(),
        "merged_authors": len(merged),
        "authors_with_multiple_merges": sum(n > 1 for n in merged.values()),
    }


if __name__ == "__main__":
    print(json.dumps(summarize(json.loads(line) for line in sys.stdin), indent=2))
