"""Health / service metadata."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
        "offline_mode": settings.offline_mode,
        "ai_provider": settings.ai_provider,
        "financial_engine": "deterministic-python",
        "disclaimer": (
            "M&A Intelligence OS — institutional decision-support platform. "
            "Outputs are model-driven analytics based on cited sources and user assumptions; "
            "validate material decisions with your advisors and source filings."
        ),
    }
