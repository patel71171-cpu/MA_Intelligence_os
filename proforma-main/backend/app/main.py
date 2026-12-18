"""FastAPI application factory.

Serves the M&A Intelligence API and (in development) the Vite dev server's
CORS origin. The deterministic financial engine lives in ``src/`` and is
imported lazily by service modules so the app starts without fixtures.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Nothing heavy at startup: engines load on demand, DB connects lazily.
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=(
            "Institutional-grade M&A, investment banking, private equity and "
            "quantitative decision intelligence platform. "
            "Model-driven analytics based on cited sources and explicit assumptions."
        ),
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from backend.app.api import (
        ai,
        audit,
        auth,
        companies,
        comparison,
        deals,
        health,
        integration,
        lbo,
        reports,
        risk,
        valuation,
    )

    prefix = "/api/v1"
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(ai.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(companies.router, prefix=prefix)
    app.include_router(deals.router, prefix=prefix)
    app.include_router(valuation.router, prefix=prefix)
    app.include_router(lbo.router, prefix=prefix)
    app.include_router(risk.router, prefix=prefix)
    app.include_router(integration.router, prefix=prefix)
    app.include_router(comparison.router, prefix=prefix)
    app.include_router(reports.router, prefix=prefix)

    # Generated deliverables (Excel / PDF) are served from disk, not the DB.
    settings.out_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/files", StaticFiles(directory=str(settings.out_dir)), name="files")
    return app


app = create_app()
