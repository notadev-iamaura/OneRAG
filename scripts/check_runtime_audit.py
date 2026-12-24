"""Fail on new package/advisory pairs and incomplete pip-audit runs."""

import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs/security/runtime-advisories.json"
PILLOW_EXCEPTION = ("pillow", "CVE-2026-137940")
EXPIRES = date(2027, 1, 23)


def _utc_today() -> date:
    return datetime.now(UTC).date()


def _pillow_exception_active(report: dict[str, Any]) -> bool:
    """Time-limited acceptance for the unused ImageMath path. See dependency-triage.md."""
    if not date(2026, 12, 24) <= _utc_today() < EXPIRES:
        return False
    for dep in report["dependencies"]:
        for advisory in dep["vulns"]:
            if (dep["name"], advisory["id"]) == PILLOW_EXCEPTION:
                if dep["version"] != "13.0.0" or advisory.get("fix_versions") != []:
                    return False

    # Include aliases and literal dynamic imports. A reference requires a fresh review.
    sources = [ROOT / "main.py", ROOT / "demo_main.py"]
    for directory in ("app", "easy_start", "scripts"):
        root = ROOT / directory
        if not root.is_dir():
            return False
        sources.extend(root.rglob("*.py"))
    for source in sources:
        if source.resolve() == Path(__file__).resolve():
            continue
        code = source.read_bytes().lower()
        if b"imagemath" in code or b"_imagingmath" in code:
            return False
    return True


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
    new = current - prior
    if PILLOW_EXCEPTION in current:
        if _pillow_exception_active(report):
            new.discard(PILLOW_EXCEPTION)
            print(f"- TEMPORARY pillow 13.0.0 {PILLOW_EXCEPTION[1]} expires {EXPIRES} 00:00 UTC")
        else:
            new.add(PILLOW_EXCEPTION)
    for package, item in sorted(new):
        print(f"- NEW {package} {item}")
    for package, item in sorted(prior - current):
        print(f"- No longer reported {package} {item}")
    return int(bool(new))


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    known = json.loads(BASELINE.read_text(encoding="utf-8"))
    sys.exit(check(data, int(sys.argv[2]), known))
