"""Serve the public comparison UI without importing chat, storage or model clients."""

import asyncio
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.playground_offline import PlaygroundRoute, offline
from app.modules.core.evaluation.playground import Experiment

# The former hosted PWA served the old chat shell for every navigation, even
# /health. A 404 at its original URL leaves that worker in control. Install a
# network-only replacement for existing registrations. The new UI never registers
# it. Leave saved inputs, caches and open pages untouched.
RETIRE_DEMO_WORKER = """\
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    await self.clients.claim();
    await self.registration.unregister();
  })());
});
"""


def browser_config() -> str:
    # Only the legacy chat UI uses this public backend origin.
    url = os.environ.get("VITE_API_BASE_URL", "").strip().rstrip("/")
    parts = urlsplit(url)
    if url and (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.query
        or parts.fragment
        or parts.path not in ("", "/api")
    ):
        raise ValueError("Expected a public HTTPS demo backend origin")
    config = {
        "API_BASE_URL": f"https://{parts.netloc}" if url else "",
        "FEATURES": {
            "chatbot": {
                "streaming": os.environ.get("VITE_FEATURE_CHATBOT_STREAMING", "false").lower()
                in ("true", "yes", "1")
            }
        },
    }
    return f"window.RUNTIME_CONFIG = {json.dumps(config)};"


def create_app(dist: Path, revision: str) -> FastAPI:
    app = FastAPI(openapi_url=None)
    app.router.route_class = PlaygroundRoute
    script = browser_config()
    index = (dist / "index.html").read_text(encoding="utf-8")
    index = index.replace("<html ", "<html data-playground-only data-public-demo ", 1)
    html = re.sub(r'<link[^>]+href="https://fonts\.[^"]+"[^>]*>', "", index)
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    slots = asyncio.Semaphore(4)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid comparison input"}, 422, headers=headers)

    @app.post("/api/playground/compare")
    async def compare_only(experiment: Experiment, request: Request) -> JSONResponse:
        if request.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "Open the demo directly")
        if slots.locked():
            raise HTTPException(429, "Try again shortly", headers={"Retry-After": "3"})
        async with slots:
            return JSONResponse(await offline(experiment), headers=headers)

    @app.get("/health")
    def health() -> JSONResponse:
        return JSONResponse(
            {"status": "ok", "version": __version__, "revision": revision}, headers=headers
        )

    @app.get("/")
    @app.get("/index.html")
    def index_page() -> RedirectResponse:
        return RedirectResponse("/playground", headers=headers)

    @app.get("/config.js")
    def config() -> Response:
        return Response(script, media_type="text/javascript", headers=headers)

    @app.get("/sw.js")
    def retire_old_worker() -> Response:
        return Response(RETIRE_DEMO_WORKER, media_type="text/javascript", headers=headers)

    @app.get("/playground")
    def playground() -> HTMLResponse:
        return HTMLResponse(
            html,
            headers={
                **headers,
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            },
        )

    # Keep existing demo deep links functional. Never serve the SPA for unknown APIs.
    @app.get("/bot")
    @app.get("/upload")
    @app.get("/prompts")
    @app.get("/admin")
    @app.get("/admin/{path:path}")
    @app.get("/embed/chat")
    def chat() -> HTMLResponse:
        return HTMLResponse(index, headers=headers)

    app.mount("/", StaticFiles(directory=dist), name="static")
    return app


def make_app() -> FastAPI:
    root = Path(__file__).resolve().parents[1]
    revision = root / "REVISION"
    return create_app(
        root / "frontend" / "dist", revision.read_text().strip() if revision.exists() else "local"
    )
