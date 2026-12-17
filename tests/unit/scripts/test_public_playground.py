"""The public demo must work without credentials and never serve model endpoints."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.public_playground import browser_config, create_app


@pytest.fixture()
def demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("VITE_API_BASE_URL", "https://chat.example.org/api/")
    monkeypatch.setenv("VITE_ADMIN_API_KEY", "never-publish-this-value")
    (tmp_path / "index.html").write_text('<html lang="ko"><div id="root"></div></html>')
    (tmp_path / "chatbot.svg").write_text("<svg/>")
    return TestClient(create_app(tmp_path, "test-revision"))


def test_public_entrypoint_and_legacy_chat(demo: TestClient) -> None:
    page = demo.get("/")
    assert page.url.path == "/playground"
    assert "data-public-demo" in page.text and "data-playground-only" in page.text
    assert "no-store" in page.headers["cache-control"]
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert demo.get("/health").json()["revision"] == "test-revision"
    assert demo.get("/chatbot.svg").status_code == 200
    assert demo.get("/bot").url.path == "/bot"
    config = demo.get("/config.js").text
    assert '"API_BASE_URL": "https://chat.example.org"' in config
    assert "never-publish" not in config
    for path in ("/api/playground/settings", "/openapi.json", "/api/admin", "/docs"):
        assert demo.get(path).status_code == 404
    assert demo.post("/api/playground/models", json={}).status_code in (404, 405)


def test_former_pwa_can_update_without_cache_deletion_or_forced_navigation(demo: TestClient) -> None:
    worker = demo.get("/sw.js")
    assert worker.status_code == 200
    assert worker.headers["content-type"].startswith("text/javascript")
    assert worker.headers["cache-control"] == "no-store"
    assert "skipWaiting()" in worker.text and "clients.claim()" in worker.text
    assert "registration.unregister()" in worker.text
    assert "fetch" not in worker.text
    assert "caches.delete" not in worker.text and "navigate(" not in worker.text
    assert "registerSW.js" not in demo.get("/playground").text


def test_public_api_accepts_only_bounded_extract_requests(demo: TestClient) -> None:
    url = "/api/playground/compare"
    data = json.loads(Path("frontend/src/playground/sample.json").read_bytes())
    data.update(
        pipelines=[{"search": "keyword"}, {"search": "korean", "rerank": True}],
        cases=[{"question": "AR-200의 탑재 무게는?"}],
        fixed_context=False,
    )
    result = demo.post(url, json=data)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    a, b = result.json()["results"]
    assert a["rows"][0]["status"] == "insufficient"
    assert b["rows"][0]["answer"] == "50 kg"
    assert demo.post(url, json=data, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    data["pipelines"] = [{"model": "openai/example"}]
    assert demo.post(url, json=data).status_code == 403
    bad = demo.post(url, json={"documents": "private-text"})
    assert bad.status_code == 422 and "private-text" not in bad.text
    assert demo.post(url, json={"documents": "x" * 1_048_576}).status_code == 413


@pytest.mark.parametrize(
    "value", ["http://example.org", "https://me@example.org", "https://example.org/?token=x"]
)
def test_public_config_rejects_non_origins(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITE_API_BASE_URL", value)
    with pytest.raises(ValueError):
        browser_config()
