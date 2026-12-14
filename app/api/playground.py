"""Stateless comparisons shared by the standalone app and the full server."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

from app.api.services.openai_model_resolver import parse_model, resolve_model_config
from app.lib.auth import get_api_key
from app.modules.core.evaluation.playground import Experiment, compare


class PlaygroundRoute(APIRoute):
    """Bound both Content-Length and streamed bodies before JSON decoding."""

    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        remaining = 1_048_576

        async def bounded() -> dict[str, Any]:
            nonlocal remaining
            message: dict[str, Any] = await receive()
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise HTTPException(413, "Playground body limit exceeded")
            return message

        await super().handle(scope, bounded, send)


def _disable_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/playground",
    tags=["Playground"],
    route_class=PlaygroundRoute,
    dependencies=[Depends(_disable_cache)],
)
_factory: Any = None
_config: dict[str, Any] = {}


def configure(factory: Any, config: dict[str, Any]) -> None:
    global _factory, _config
    _factory = factory
    _config = config


def _resolve(model: str) -> tuple[Any, str]:
    if _factory is None:
        raise HTTPException(503, "Connect the full OneRAG server for model comparisons")
    try:
        provider, sub = parse_model(model)
        resolved = resolve_model_config(provider, sub)
        client = _factory.get_client(resolved["provider"])
        return client, resolved["model"]
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, "Requested model provider is unavailable") from exc


@router.get("/settings", dependencies=[Depends(get_api_key)])
async def settings() -> dict[str, Any]:
    available = []
    for provider in ("google", "openai", "anthropic", "openrouter", "requesty", "ollama"):
        try:
            _resolve(provider)
        except HTTPException:
            continue
        available.append(provider)
    return {
        "available": available,
        "llm": _config.get("llm", {}).get("default_provider"),
        "generation": _config.get("generation", {}).get("default_provider"),
        "embedding": _config.get("embeddings", {}).get("provider"),
    }


@router.post("/compare")
async def offline(experiment: Experiment) -> dict[str, Any]:
    # No retrieval from the operator's index, server files or network on this route.
    if any(p.model != "extract" for p in experiment.pipelines):
        raise HTTPException(403, "Use the authenticated endpoint for language models")
    try:
        result: dict[str, Any] = await run_in_threadpool(asyncio.run, compare(experiment))
        return result
    except ValueError as exc:
        raise HTTPException(422, "Invalid passage count") from exc


@router.post("/models", dependencies=[Depends(get_api_key)])
async def models(experiment: Experiment, request: Request) -> dict[str, Any]:
    # Resolve every client before starting a potentially billable run.
    clients = {p.model: _resolve(p.model) for p in experiment.pipelines if p.model != "extract"}

    async def generate(model: str, prompt: str) -> str:
        if await request.is_disconnected():
            raise asyncio.CancelledError
        client, name = clients[model]
        return str(
            await client.generate_text(prompt=prompt, model=name, temperature=0.0, max_tokens=512)
        )

    try:
        return await compare(experiment, generate)
    except ValueError as exc:
        raise HTTPException(422, "Invalid passage count") from exc
