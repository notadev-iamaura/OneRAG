"""Fail on new package/advisory pairs and incomplete pip-audit runs."""

import json
import sys
from pathlib import Path
from typing import Any

BASELINE = Path("docs/security/runtime-advisories.json")


def findings(report: dict[str, Any]) -> set[tuple[str, str]]:
    if not report["dependencies"]:
        raise ValueError("Empty runtime audit")
    result = set()
    for dep in report["dependencies"]:
        if dep.get("skip_reason") or not dep.get("version") or not isinstance(dep["vulns"], list):
            raise ValueError(f"Incomplete audit for {dep['name']}")
        for advisory in dep["vulns"]:
            result.add((dep["name"], advisory["id"]))
    return result


def check(report: dict[str, Any], status: int, baseline: dict[str, list[str]]) -> int:
    current = findings(report)
    if status != int(bool(current)):
        raise ValueError("Audit command failed or produced an inconsistent report")
    prior = {(package, item) for package, items in baseline.items() for item in items}
    rows = sum(len(dep["vulns"]) for dep in report["dependencies"])
    print(
        f"Runtime audit found {rows} rows, {len(current)} distinct package/advisory pairs "
        f"in {len({p for p, _ in current})} packages"
    )
    for package, item in sorted(current - prior):
        print(f"- NEW {package} {item}")
    for package, item in sorted(prior - current):
        print(f"- No longer reported {package} {item}")
    return int(bool(current - prior))


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    known = json.loads(BASELINE.read_text(encoding="utf-8"))
    sys.exit(check(data, int(sys.argv[2]), known))
