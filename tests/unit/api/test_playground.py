"""Provider contract tests use a local fake. No keys or external traffic."""

import json
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import playground
from app.lib import auth
from app.lib.request_cost import get_current_ledger
from app.middleware.rate_limiter import RateLimiter, RateLimitMiddleware
from scripts.playground_server import make_app

TEST_KEY = "only-a-local-test-fixture"
HEADERS = {"X-API-Key": TEST_KEY}
PREFIX = "/api/playground/"
QUOTE = "🤖 용량: 20 L"


def body(*models: str) -> dict[str, Any]:
    return {
        "documents": [{"name": "manual", "text": " \n  " + QUOTE}],
        "cases": [{"question": "용량은?", "expected": "20 L", "source": "manual"}],
        "pipelines": [{"model": model, "usd_per_million": 2} for model in models],
    }


@pytest.fixture()
def server(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    app = FastAPI()
    app.include_router(playground.router)
    app.add_middleware(RateLimitMiddleware, rate_limiter=RateLimiter())
    monkeypatch.setattr(auth, "get_api_key_auth", lambda: SimpleNamespace(api_key=TEST_KEY))
    monkeypatch.setattr(playground, "_factory", None)
    monkeypatch.setattr(playground, "_config", {})
    return TestClient(app)


def test_offline_bounds(server: TestClient) -> None:
    route = PREFIX + "compare"
    result = server.post(route, json=body("extract"))
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    row = result.json()["results"][0]["rows"][0]
    assert row["status"] == "matched" and row["passed"] and row["tokens"] == 0
    e = row["evidence"]
    assert e["quote"] == QUOTE and e["quote_start"] == 4
    doc = body("extract")["documents"][0]["text"]
    assert doc[e["answer_start"] : e["answer_end"]] == "20 L"
    assert server.post(route, json=body("openai")).status_code == 403
    assert server.post(route, json=body("extract"), headers=HEADERS).status_code == 200
    extra = {**body("extract"), "documents": [{"name": "a", "text": "x\n" * 1501}]}
    assert server.post(route, json=extra).status_code == 422
    assert server.post(route, json={"oversized": "x" * 1_048_576}).status_code == 413


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer " + TEST_KEY}, {"X-API-Key": "invalid"}]
)
def test_models_and_settings_need_operator_key(server: TestClient, headers: dict[str, str]) -> None:
    assert server.post(PREFIX + "models", json=body("openai"), headers=headers).status_code in {
        401,
        403,
    }
    assert server.get(PREFIX + "settings", headers=headers).status_code in {401, 403}


@pytest.mark.parametrize(
    ("identifier", "canonical", "model"),
    [
        ("gemini/test-model", "google", "test-model"),
        ("claude/test-model", "anthropic", "test-model"),
        ("openai/test-model", "openai", "test-model"),
        ("openrouter/vendor/test-model", "openrouter", "vendor/test-model"),
        ("requesty/vendor/test-model", "requesty", "vendor/test-model"),
        ("ollama/local:3b", "ollama", "local:3b"),
    ],
)
def test_each_provider_uses_selected_reader(
    server: TestClient, identifier: str, canonical: str, model: str
) -> None:
    calls: list[tuple[str, str]] = []

    async def generate(**kwargs: Any) -> str:
        calls.append((kwargs["model"], kwargs["prompt"]))
        assert kwargs["temperature"] == 0 and kwargs["max_tokens"] == 512
        ledger = get_current_ledger()
        assert ledger
        ledger.add(prompt_tokens=17, completion_tokens=3)
        return json.dumps({"passage": 0, "answer": "20 L", "start": QUOTE.index("20 L")})

    def get(provider: str) -> Any:
        if provider != canonical:
            raise ValueError("not configured")
        return SimpleNamespace(generate_text=generate)

    playground.configure(
        SimpleNamespace(get_client=get),
        {
            "llm": {"default_provider": "a", "api_key": "never-return-this"},
            "generation": {"default_provider": "b"},
            "embeddings": {"provider": "c"},
        },
    )
    info = server.get(PREFIX + "settings", headers=HEADERS).json()
    assert info == {"available": [canonical], "llm": "a", "generation": "b", "embedding": "c"}
    bad = server.post(PREFIX + "models", headers=HEADERS, json=body(identifier, "unknown"))
    assert bad.status_code == 422 and not calls
    response = server.post(PREFIX + "models", headers=HEADERS, json=body(identifier))
    result = response.json()["results"][0]
    assert len(calls) == 1
    assert calls[0][0] == model and "manual" not in calls[0][1]
    assert result["summary"]["tokens"] == 20
    assert result["summary"]["cost"] == pytest.approx(0.00004)
    assert result["rows"][0]["passed"] is True
    assert get_current_ledger() is None


def test_standalone_does_not_expose_models_or_remote_fonts(tmp_path: Any) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(
        '<html lang="ko"><link href="https://fonts.googleapis.com/foo"></html>'
    )
    client = TestClient(make_app(tmp_path))
    html = client.get("/").text
    assert "data-playground-only" in html and "https://" not in html
    assert client.post(PREFIX + "compare", json=body("extract")).is_success
    assert client.post(PREFIX + "models", json=body("openai")).status_code == 404
    assert client.get(PREFIX + "settings").status_code == 404
    assert client.get("/", headers={"host": "wrong.invalid"}).status_code == 400


@pytest.mark.asyncio
async def test_readme_v1_authentication_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    from httpx import ASGITransport, AsyncClient
    from openai import AsyncOpenAI, AuthenticationError

    from app.api.routers import openai_compat_router as compat

    monkeypatch.delenv("FASTAPI_PROTECTED_PATHS", raising=False)
    app = FastAPI()
    app.middleware("http")(auth.APIKeyAuth(api_key=TEST_KEY).authenticate_request)
    app.include_router(compat.router)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://localhost:8000"
    ) as transport:
        sdk = AsyncOpenAI(
            api_key="unused",
            base_url="http://localhost:8000/v1",
            http_client=transport,
            max_retries=0,
        )
        with pytest.raises(AuthenticationError):
            await sdk.models.list()
        result = await sdk.with_options(default_headers=HEADERS).models.list()
        assert any(m.id == "gemini" for m in result.data)


def test_compare_uses_the_ip_limit_without_replaying_post_data() -> None:
    app = FastAPI()
    app.include_router(playground.router)
    app.add_middleware(RateLimitMiddleware, rate_limiter=RateLimiter(ip_limit=1))
    client = TestClient(app, client=("192.0.2.5", 5401))
    assert client.post(PREFIX + "compare", json=body("extract")).status_code == 200
    assert client.post(PREFIX + "compare", json=body("extract")).status_code == 429
