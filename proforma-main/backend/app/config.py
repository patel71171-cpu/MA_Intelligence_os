"""Application configuration.

Reads the environment (with safe local-dev defaults) and exposes one frozen
settings object. No secret is ever hard-coded — see ``.env.example``.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# backend/ -> repo root (so `import src.*` works from the service too)
REPO_ROOT = Path(__file__).resolve().parents[2]


def _env(name: str, default: str) -> str:
    import os

    value = os.environ.get(name)
    return default if value is None or value == "" else value


@dataclass(frozen=True)
class Settings:
    app_name: str
    environment: str
    debug: bool

    # HTTP
    host: str
    port: int
    cors_origins: tuple[str, ...]

    # Persistence
    database_url: str

    # Auth
    jwt_secret: str
    jwt_algorithm: str
    access_token_ttl_minutes: int
    refresh_token_ttl_days: int

    # SEC / data providers
    sec_user_agent: str
    offline_mode: bool

    # AI provider (optional; never required for financial calculations)
    ai_provider: str
    ai_api_key: str | None
    ai_model: str

    # Deliverables
    out_dir: Path
    releases_dir: Path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = _env("APP_ENV", "development").lower()
    origins = _env(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    return Settings(
        app_name=_env("APP_NAME", "M&A Intelligence OS"),
        environment=env,
        debug=_env("APP_DEBUG", "1") == "1",
        host=_env("APP_HOST", "127.0.0.1"),
        port=int(_env("APP_PORT", "8000")),
        cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        database_url=_env(
            "DATABASE_URL",
            "postgresql+psycopg://ma_intel:ma_intel_dev_pw@127.0.0.1:5432/ma_intel",
        ),
        jwt_secret=_env("JWT_SECRET", "dev-only-change-me-in-production"),
        jwt_algorithm=_env("JWT_ALGORITHM", "HS256"),
        access_token_ttl_minutes=int(_env("ACCESS_TOKEN_TTL_MINUTES", "60")),
        refresh_token_ttl_days=int(_env("REFRESH_TOKEN_TTL_DAYS", "14")),
        sec_user_agent=_env("SEC_USER_AGENT", "M-A-Intelligence-OS research@example.com"),
        offline_mode=_env("PROFORMA_OFFLINE", "1") == "1",
        ai_provider=_env("AI_PROVIDER", "none"),
        ai_api_key=_env("AI_API_KEY", "") or None,
        ai_model=_env("AI_MODEL", ""),
        out_dir=Path(_env("OUT_DIR", str(REPO_ROOT / "out"))),
        releases_dir=Path(_env("RELEASES_DIR", str(REPO_ROOT / "releases"))),
    )
