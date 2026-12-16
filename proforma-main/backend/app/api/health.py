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
            "Educational and analytical decision-support platform. "
            "Not a substitute for professional investment, financial or legal advice."
        ),
    }
