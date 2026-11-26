"""FastAPI application entrypoint with lifespan seeding, correlation IDs, and Ops UI."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from bluepoint import __version__
from bluepoint.config import BASE_DIR
from bluepoint.db.database import create_db_and_tables, get_session_factory
from bluepoint.db.seed import seed_initial_data

from .routes_actions import router as actions_router
from .routes_agent import router as agent_router
from .routes_audit import router as audit_router
from .routes_calls import router as calls_router
from .routes_leads import router as leads_router
from .routes_properties import router as properties_router
from .routes_webhooks import router as webhooks_router

VITE_DIST_DIR = BASE_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize schema and idempotent seed data on server startup."""
    create_db_and_tables()
    session_factory = get_session_factory()
    with session_factory() as db:
        seed_initial_data(db)
    yield


def create_app() -> FastAPI:
    """Create configured FastAPI application."""
    app = FastAPI(
        title="Bluepoint AI — Autonomous Real Estate Voice Agent",
        version=__version__,
        description=(
            "Platform-independent real estate voice qualification backend, eligibility gate, "
            "idempotent business actions, CallKaro AI adapter, and 10-scenario QA runner."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_correlation_id(request: Request, call_next) -> Response:
        correlation_id = request.headers.get("X-Correlation-ID") or f"CORR-{uuid.uuid4().hex[:10].upper()}"
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    app.include_router(properties_router)
    app.include_router(leads_router)
    app.include_router(calls_router)
    app.include_router(actions_router)
    app.include_router(webhooks_router)
    app.include_router(agent_router)
    app.include_router(audit_router)

    vite_assets = VITE_DIST_DIR / "assets"
    if vite_assets.exists():
        app.mount("/assets", StaticFiles(directory=str(vite_assets)), name="vite-assets")

    @app.get("/health", tags=["Health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/v1/openapi.json", include_in_schema=False)
    def openapi_v1() -> dict:
        return app.openapi()

    @app.get("/", include_in_schema=False)
    def serve_console() -> Response:
        vite_index = VITE_DIST_DIR / "index.html"
        if vite_index.exists():
            return FileResponse(vite_index)
        return Response(
            content="Bluepoint AI API is running. Run `cd frontend && npm run dev` or `npm run build` for the Vite UI.",
            media_type="text/plain",
        )

    return app


app = create_app()
