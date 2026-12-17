"""Public contribution counts and safe entry points for users."""

import json
from pathlib import Path

import pytest
import yaml

from scripts.community_report import summarize


def test_multiple_proposals_do_not_imply_multiple_merges():
    def record(n, name, merged=True, kind="User"):
        return {"number": n, "author": name, "type": kind, "merged": merged}

    data = [
        record(1, "NOTADEV-IAMAURA"), record(2, "ci", kind="Bot"), record(3, "new-user"),
        record(4, "New-User", False), record(5, "returning"), record(6, "returning"),
        record(7, None), record(8, "test[bot]"),
    ]
    summary = summarize(data)
    assert summary == {
        "pull_requests_scanned": 8,
        "outside_submissions": 4, "outside_authors": 2, "authors_with_multiple_submissions": 2,
        "outside_merged": 3, "merged_authors": 2, "authors_with_multiple_merges": 1,
        "unknown_author": 1,
    }
    assert "new-user" not in json.dumps(summary)
    for broken in ([], [data[2], data[2]], [record(1, "user", "false")]):
        with pytest.raises(ValueError):
            summarize(broken)


@pytest.mark.parametrize("form", ["playground_case", "adoption"])
def test_public_forms_separate_consent_to_list_from_consent_to_post(form):
    root = Path(__file__).resolve().parents[3]
    text = (root / ".github/ISSUE_TEMPLATE" / f"{form}.yml").read_text(encoding="utf-8")
    body = yaml.safe_load(text)["body"]
    assert body[0]["type"] == "markdown" and "공개" in body[0]["attributes"]["value"]
    fields = {field["id"]: field for field in body[1:]}
    assert len(fields) == len(body) - 1
    checks = fields["consent"]["attributes"]["options"]
    assert checks[0]["required"] is True
    if form == "adoption":
        assert len(checks) == 2 and "required" not in checks[1]
        assert "validations" not in fields["excerpt"]
        assert fields["stage"]["validations"]["required"] is True
        assert fields["evidence"]["validations"]["required"] is True
        for key in ("related", "result"):
            assert "validations" not in fields[key]
    else:
        assert "validations" not in fields["followup"]
        for key in ("example", "observed", "expected"):
            assert fields[key]["validations"]["required"] is True
