"""선택 SDK 없이도 실패 및 재색인 보호를 검증한다."""

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.lib.config_loader import ConfigLoader
from app.lib.env_validator import validate_provider_env
from app.modules.core.embedding import EmbedderFactory, TwelveLabsEmbedder


def response(vector):
    return SimpleNamespace(model_name="marengo3.0", text_embedding=SimpleNamespace(
        error_message=None, segments=[SimpleNamespace(float_=vector)]))


@pytest.fixture
def sdk(monkeypatch):
    monkeypatch.setenv("TWELVELABS_API_KEY", "test-key")
    module = MagicMock()
    monkeypatch.setitem(sys.modules, "twelvelabs", module)
    return module.TwelveLabs


def test_factory_and_startup(sdk, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-google")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter")
    monkeypatch.setenv("EMBEDDINGS_PROVIDER", "twelvelabs")
    config = ConfigLoader().load_config(raise_on_validation_error=True)
    assert config["embeddings"]["provider"] == "twelvelabs"
    assert validate_provider_env(config, strict=True).is_valid
    embedder = EmbedderFactory.create(config)
    assert isinstance(embedder, TwelveLabsEmbedder)
    sdk.assert_called_once_with(api_key="test-key")
    assert embedder.model_name == "marengo3.0" and embedder.output_dimensionality == 512
    assert EmbedderFactory.get_model_info("marengo3.0")["provider"] == "twelvelabs"
    monkeypatch.delenv("TWELVELABS_API_KEY")
    config["embeddings"]["twelvelabs"]["api_key"] = ""
    assert "TWELVELABS_API_KEY" in validate_provider_env(config, strict=True).missing_vars
    with pytest.raises(ValueError, match="API"):
        EmbedderFactory.create(config)


def test_missing_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "twelvelabs", None)
    with pytest.raises(ImportError, match="extra twelvelabs"):
        TwelveLabsEmbedder(api_key="test-key")


@pytest.mark.parametrize("settings", [{"model": "other"}, {"output_dimensionality": 256},
                                      {"output_dimensionality": "invalid"}])
def test_bad_settings_rejected(settings, sdk):
    with pytest.raises(ValueError, match="512"):
        EmbedderFactory.create({"embeddings": {"provider": "twelvelabs", "twelvelabs": settings}})
    sdk.assert_not_called()


@pytest.mark.asyncio
async def test_document_and_query_embeddings(sdk):
    create = sdk.return_value.embed.create
    create.return_value = response([0.25] * 512)
    embedder = TwelveLabsEmbedder()
    assert embedder.embed_documents([]) == []
    with pytest.raises(ValueError):
        embedder.embed_query("   ")
    create.assert_not_called()
    assert await embedder.aembed_query("문서") == [0.25] * 512
    create.assert_called_once_with(model_name="marengo3.0", text="문서")
    assert await embedder.aembed_documents(["A", "B"]) == [[0.25] * 512] * 2


@pytest.mark.parametrize("vector", [None, [], [1.0] * 128, [0.0] * 512, [True] * 512,
                                    [float("nan")] * 512, [float("inf")] * 512, ["1"] * 512])
def test_bad_response_is_never_indexed(sdk, vector):
    embedder = TwelveLabsEmbedder()
    sdk.return_value.embed.create.return_value = response(vector)
    assert not embedder.validate_embedding(vector)
    with pytest.raises(ValueError):
        embedder.embed_query("query")


@pytest.mark.parametrize("reset", [False, True])
def test_partial_timeout_preserves_existing_collection(sdk, monkeypatch, reset):
    import weaviate

    from quickstart import load_sample_data as loader

    sdk.return_value.embed.create.side_effect = [response([0.2] * 512), TimeoutError("private input")]
    client = MagicMock()
    monkeypatch.setattr(loader, "wait_for_weaviate", lambda _: True)
    monkeypatch.setattr(loader, "initialize_embedder", TwelveLabsEmbedder)
    monkeypatch.setattr(weaviate, "connect_to_custom", lambda **kwargs: client)
    with pytest.raises(RuntimeError, match="TimeoutError") as failure:
        loader.load_sample_data(reset=reset)
    assert "private input" not in str(failure.value)
    assert not client.collections.mock_calls
    client.close.assert_called_once()


def test_installed_sdk_response_without_network(monkeypatch):
    pytest.importorskip("twelvelabs")
    import httpx

    def reply(transport, request):
        assert request.url.host == "api.twelvelabs.io"
        return httpx.Response(200, json={
            "model_name": "marengo3.0", "text_embedding": {"segments": [{"float": [0.2] * 512}]},
        })

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reply)
    assert TwelveLabsEmbedder(api_key="test-key").embed_query("사과") == [0.2] * 512


@pytest.mark.live
@pytest.mark.skipif(not os.getenv("TWELVELABS_API_KEY"), reason="TWELVELABS_API_KEY required")
def test_live_marengo():
    pytest.importorskip("twelvelabs")
    embedder = TwelveLabsEmbedder()
    assert embedder.validate_embedding(embedder.embed_query("a red car"))
