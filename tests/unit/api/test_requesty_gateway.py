"""Requesty 설정부터 OpenAI 호환 HTTP 전송까지 검증한다."""

import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routers import openai_compat_router as router
from app.lib.config_loader import ConfigLoader
from app.lib.env_validator import validate_provider_env
from app.lib.llm_client import LLMClientFactory


@pytest.fixture
def config(monkeypatch):
    monkeypatch.delenv("REQUESTY_API_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-fixture")
    monkeypatch.setenv("GOOGLE_API_KEY", "google-fixture")
    monkeypatch.setattr(LLMClientFactory, "_load_admin_provider_key", staticmethod(lambda _: None))
    return ConfigLoader().load_config(raise_on_validation_error=True)


def _api(config, monkeypatch):
    factory = LLMClientFactory(config)
    retrieval = AsyncMock()
    retrieval.search.return_value = []
    monkeypatch.setattr(router, "_modules", {"llm_factory": factory, "retrieval": retrieval})
    app = FastAPI()
    app.include_router(router.router)
    return TestClient(app)


def _chat(client, model, stream=False):
    return client.post("/v1/chat/completions", json={
        "model": model, "stream": stream, "messages": [{"role": "user", "content": "테스트"}],
    })


def test_unconfigured_gateway_hidden_and_rejected_before_streaming(config, monkeypatch):
    with _api(config, monkeypatch) as client:
        ids = [m["id"] for m in client.get("/v1/models").json()["data"]]
        assert "openrouter" in ids
        assert not any(name.startswith("requesty") for name in ids)
        for stream in (True, False):
            assert _chat(client, "requesty", stream).status_code == 400


def test_requesty_preflight_requires_own_key(config, monkeypatch):
    config["llm"]["default_provider"] = "requesty"
    assert "REQUESTY_API_KEY" in validate_provider_env(config, strict=True).missing_vars
    monkeypatch.setenv("REQUESTY_API_KEY", "requesty-fixture")
    assert validate_provider_env(config, strict=True).is_valid


def test_normal_and_streaming_gateway_isolation(monkeypatch, config):
    monkeypatch.setenv("REQUESTY_API_KEY", "requesty-fixture")
    config = ConfigLoader().load_config(raise_on_validation_error=True)
    assert config["llm"]["requesty"]["api_key"] == "requesty-fixture"
    assert "requesty" not in config["llm"]["fallback_order"]
    calls = []

    def respond(transport, request):
        data = json.loads(request.content)
        calls.append((str(request.url), request.headers["authorization"], data["model"]))
        msg = {"role": "assistant", "content": "answer-ok"}
        body = {"id": "test", "created": 1, "model": data["model"]}
        if data.get("stream"):
            body.update(object="chat.completion.chunk", choices=[{"index": 0, "delta": msg}])
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                                  content=f"data: {json.dumps(body)}\n\ndata: [DONE]\n\n")
        body.update(object="chat.completion", choices=[{"index": 0, "message": msg}])
        return httpx.Response(200, json=body)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    with _api(config, monkeypatch) as client:
        ids = [m["id"] for m in client.get("/v1/models").json()["data"]]
        assert "requesty" in ids
        for model, stream in [("requesty", False), ("requesty/openai/other", True), ("openrouter", False)]:
            response = _chat(client, model, stream)
            assert response.status_code == 200 and "answer-ok" in response.text
    url = "https://router.requesty.ai/v1/chat/completions"
    assert calls == [
        (url, "Bearer requesty-fixture", "openai/gpt-4o-mini"),
        (url, "Bearer requesty-fixture", "openai/other"),
        ("https://openrouter.ai/api/v1/chat/completions", "Bearer router-fixture", "google/gemini-2.5-flash"),
    ]
