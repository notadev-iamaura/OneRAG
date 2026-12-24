from datetime import date
from pathlib import Path
from typing import Any

import pytest

from scripts import check_runtime_audit as audit
from scripts.check_runtime_audit import check


def test_gate_distinguishes_the_package_and_advisory() -> None:
    report = {"dependencies": [{"name": "alpha", "version": "1.0", "vulns": [{"id": "x"}]}]}
    assert check(report, 1, {"alpha": ["x"]}) == 0
    assert check(report, 1, {"alpha": ["y"]}) == 1
    assert check(report, 1, {"beta": ["x"]}) == 1
    assert (
        check(
            {"dependencies": [{"name": "alpha", "version": "2", "vulns": []}]}, 0, {"alpha": ["x"]}
        )
        == 0
    )
    with pytest.raises(ValueError):
        check(report, 2, {})
    with pytest.raises(ValueError):
        check({"dependencies": []}, 0, {})
    with pytest.raises(ValueError):
        check({"dependencies": [{"name": "alpha", "skip_reason": "missing"}]}, 1, {})


def test_duplicate_rows_do_not_hide_new_advisories(capsys: pytest.CaptureFixture[str]) -> None:
    report = {
        "dependencies": [
            {"name": "alpha", "version": "1.0", "vulns": [{"id": "x"}, {"id": "x"}, {"id": "y"}]},
        ]
    }
    assert check(report, 1, {"alpha": ["x"]}) == 1
    log = capsys.readouterr().out
    assert "3 rows, 2 distinct package/advisory pairs" in log
    assert "- NEW alpha y" in log and "- NEW alpha x" not in log
    assert check(report, 1, {"alpha": ["x", "y"]}) == 0


@pytest.fixture
def pillow_report(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    for directory in ("app", "easy_start", "scripts"):
        (tmp_path / directory).mkdir()
    for name in ("main.py", "demo_main.py", "app/images.py"):
        (tmp_path / name).write_text("from PIL import Image\n", encoding="utf-8")
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    monkeypatch.setattr(audit, "_utc_today", lambda: date(2026, 12, 24))
    return {"dependencies": [{
        "name": "pillow", "version": "13.0.0",
        "vulns": [{"id": "CVE-2026-137940", "fix_versions": []}],
    }]}


def test_pillow_exception_is_visible_and_does_not_hide_other_findings(
    pillow_report: dict[str, Any], capsys: pytest.CaptureFixture[str],
) -> None:
    assert check(pillow_report, 1, {}) == 0
    output = capsys.readouterr().out
    assert "1 distinct" in output and "CVE-2026-137940" in output and "2027-01-23" in output
    with pytest.raises(ValueError):
        check(pillow_report, 0, {})
    pillow_report["dependencies"][0]["vulns"].append({"id": "other", "fix_versions": []})
    assert check(pillow_report, 1, {}) == 1
    assert "NEW pillow other" in capsys.readouterr().out


@pytest.mark.parametrize("day,expected", [
    (date(2026, 12, 23), 1), (date(2027, 1, 22), 0), (date(2027, 1, 23), 1),
])
def test_pillow_exception_has_a_fixed_window(
    pillow_report: dict[str, Any], monkeypatch: pytest.MonkeyPatch, day: date, expected: int,
) -> None:
    monkeypatch.setattr(audit, "_utc_today", lambda: day)
    assert check(pillow_report, 1, {}) == expected
    assert check(pillow_report, 1, {"pillow": ["CVE-2026-137940"]}) == expected
    pillow_report["dependencies"][0]["vulns"] = []
    assert check(pillow_report, 0, {}) == 0


@pytest.mark.parametrize("field,value", [("name", "other"), ("version", "13.0.1")])
def test_pillow_exception_is_specific_to_the_package_and_version(
    pillow_report: dict[str, Any], field: str, value: str,
) -> None:
    pillow_report["dependencies"][0][field] = value
    assert check(pillow_report, 1, {}) == 1


def test_pillow_fix_or_missing_fix_information_blocks_even_on_duplicate_rows(
    pillow_report: dict[str, Any],
) -> None:
    dep = pillow_report["dependencies"][0]
    finding = {"id": "CVE-2026-137940"}
    pillow_report["dependencies"].append({**dep, "vulns": [finding]})
    assert check(pillow_report, 1, {}) == 1
    pillow_report["dependencies"][1]["vulns"][0]["fix_versions"] = ["13.0.1"]
    assert check(pillow_report, 1, {}) == 1


@pytest.mark.parametrize("file,statement", [
    ("app/images.py", "from PIL import ImageMath as math"),
    ("main.py", "import PIL.ImageMath"),
    ("scripts/convert.py", "from PIL import _imagingmath"),
])
def test_new_image_math_use_blocks_the_exception(
    pillow_report: dict[str, Any], tmp_path: Path, file: str, statement: str,
) -> None:
    (tmp_path / file).write_text(statement, encoding="utf-8")
    assert check(pillow_report, 1, {}) == 1
