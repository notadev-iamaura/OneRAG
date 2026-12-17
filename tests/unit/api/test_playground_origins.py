"""Exact provenance for browser-extracted documents, including Unicode and repeats."""

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.playground_offline import offline


@pytest.fixture
def server() -> TestClient:
    app = FastAPI()
    app.add_api_route("/compare", offline, methods=["POST"])
    return TestClient(app)


def body() -> dict[str, Any]:
    return {
        "documents": [{"name": "manual", "text": "🤖 용량: 20 L"}],
        "cases": [{"question": "용량은?", "expected": "20 L", "source": "manual"}],
        "pipelines": [{"model": "extract"}],
    }


@pytest.mark.parametrize(
    "origin",
    [{"page": 3}, {"sheet": "제품", "cell": "AA8"}, {"table": 2, "cell": "C5", "page": 7}],
)
def test_location_is_not_matched_by_value(server: TestClient, origin: dict[str, Any]) -> None:
    data = body()
    doc = data["documents"][0]
    doc["text"] = "다른 제품: 20 L\n" + doc["text"]
    n = len(doc["text"])
    last = {**origin, "start": n - 4, "end": n}
    doc["locations"] = [{"page": 1, "start": 0, "end": 11}, last]
    response = server.post("/compare", json=data)
    assert response.status_code == 200
    row = response.json()["results"][0]["rows"][0]
    assert row["passed"] and row["evidence"]["location"] == last
    # No guessed location if only part of a selected answer has a known origin.
    last["start"] += 1
    response = server.post("/compare", json=data)
    assert "location" not in response.json()["results"][0]["rows"][0]["evidence"]


@pytest.mark.parametrize(
    "bad",
    [
        {"start": 2, "end": 70, "page": 4},
        {"start": 2, "end": 3, "page": 0},
        {"start": 2, "end": 3, "sheet": "x", "cell": "B0"},
        {"start": 2, "end": 3, "sheet": "x", "cell": "B3", "page": 1},
        {"start": 2, "end": 3, "table": 1},
        {"start": 2, "end": 3, "cell": "B1"},
        {"start": 0, "end": 2, "page": 1},
    ],
)
def test_location_bounds(server: TestClient, bad: dict[str, Any]) -> None:
    data = body()
    data["documents"][0]["locations"] = [{"start": 0, "end": 1, "page": 1}, bad]
    assert server.post("/compare", json=data).status_code == 422
