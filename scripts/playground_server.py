"""Loopback-only Playground. Only the input-only comparison route is mounted."""

import argparse
import re
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.playground_offline import PlaygroundRoute, offline

ROOT = Path(__file__).resolve().parents[1]


def make_app(dist: Path) -> FastAPI:
    app = FastAPI(title="OneRAG Playground", docs_url=None, redoc_url=None)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    app.router.route_class = PlaygroundRoute
    app.add_api_route("/api/playground/compare", offline, methods=["POST"])
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/")
    def index() -> RedirectResponse:
        return RedirectResponse("/playground")

    @app.get("/config.js")
    def config() -> Response:
        return Response("window.RUNTIME_CONFIG = {};", media_type="text/javascript")

    @app.get("/chatbot.svg")
    def icon() -> FileResponse:
        return FileResponse(dist / "chatbot.svg")

    @app.get("/playground")
    def playground() -> HTMLResponse:
        html = (dist / "index.html").read_text(encoding="utf-8")
        html = re.sub(r'<link[^>]+href="https://fonts\.[^"]+"[^>]*>', "", html)
        return HTMLResponse(
            html.replace("<html ", "<html data-playground-only ", 1),
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; frame-ancestors 'none'",
            },
        )

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5017)
    args = parser.parse_args()
    uvicorn.run(make_app(ROOT / "frontend/dist"), host="127.0.0.1", port=args.port)
