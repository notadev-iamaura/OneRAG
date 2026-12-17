"""Input-only Playground handlers shared by the public demo and the full API."""

import asyncio
from typing import Any

from fastapi import HTTPException
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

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


async def offline(experiment: Experiment) -> dict[str, Any]:
    # No retrieval from the operator's index, server files or network on this route.
    if any(p.model != "extract" for p in experiment.pipelines):
        raise HTTPException(403, "Use the authenticated endpoint for language models")
    try:
        result: dict[str, Any] = await run_in_threadpool(asyncio.run, compare(experiment))
        return result
    except ValueError as exc:
        raise HTTPException(422, "Invalid passage count") from exc
