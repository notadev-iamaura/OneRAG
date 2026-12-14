import pytest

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
