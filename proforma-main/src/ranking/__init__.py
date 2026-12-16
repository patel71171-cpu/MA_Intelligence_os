"""Multi-deal comparison and acquisition target ranking."""

from __future__ import annotations

from src.ranking.engine import (
    CATEGORY_METRICS,
    CURRENCY_METRICS,
    DEFAULT_WEIGHTS,
    RANKING_CATEGORIES,
    CategoryScore,
    DealMetrics,
    MetricUnit,
    RankingEngine,
    RankingResult,
    normalize,
)

__all__ = [
    "CATEGORY_METRICS",
    "CURRENCY_METRICS",
    "DEFAULT_WEIGHTS",
    "RANKING_CATEGORIES",
    "CategoryScore",
    "DealMetrics",
    "MetricUnit",
    "RankingEngine",
    "RankingResult",
    "normalize",
]
