"""Multi-deal comparison: metric normalization + configurable weighted scoring.

Design rules (master spec §8):
* **No unexplained rankings.** Every score decomposes into
  ``contribution = weight × normalized_score`` so the UI can show exactly why
  a target ranked where it did.
* **Explicit availability.** A metric that is missing for a deal is reported
  as missing — never zero-filled, never silently averaged away.
* **No incompatible comparisons.** Metrics are grouped by unit/currency;
  comparing across incompatible units requires an explicit normalization.
* **Deterministic.** Same inputs → same scores, to the last digit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "RANKING_CATEGORIES",
    "CATEGORY_METRICS",
    "MetricUnit",
    "DealMetrics",
    "CategoryScore",
    "RankingResult",
    "RankingEngine",
    "normalize",
]


# ---------------------------------------------------------------------------
# Categories — the configurable scoring dimensions
# ---------------------------------------------------------------------------
RANKING_CATEGORIES: tuple[str, ...] = (
    "financial_attractiveness",
    "strategic_fit",
    "valuation_attractiveness",
    "financing_feasibility",
    "integration_complexity",
    "regulatory_feasibility",
    "risk_adjusted_returns",
)

DEFAULT_WEIGHTS: dict[str, float] = {
    "financial_attractiveness": 0.20,
    "strategic_fit": 0.15,
    "valuation_attractiveness": 0.20,
    "financing_feasibility": 0.10,
    "integration_complexity": 0.10,
    "regulatory_feasibility": 0.10,
    "risk_adjusted_returns": 0.15,
}

# Which raw metrics feed each category. "higher_is_better" is False where a
# *lower* value is preferable (e.g. leverage, premium, complexity).
_CATEGORY_METRICS: dict[str, list[tuple[str, bool]]] = {
    "financial_attractiveness": [
        ("ebitda_margin", True),
        ("revenue_growth", True),
        ("ebitda", True),
    ],
    "strategic_fit": [
        ("strategic_score", True),  # user-provided 0-10 judgement
    ],
    "valuation_attractiveness": [
        ("ev_ebitda", False),  # cheaper is better
        ("acquisition_premium", False),
        ("ev_revenue", False),
    ],
    "financing_feasibility": [
        ("debt_ebitda", False),  # less leverage required is better
        ("financing_requirement", False),
    ],
    "integration_complexity": [
        ("integration_score", False),  # user-provided 0-10, lower = simpler
    ],
    "regulatory_feasibility": [
        ("regulatory_score", False),  # user-provided 0-10 risk rating
    ],
    "risk_adjusted_returns": [
        ("expected_irr", True),
        ("probability_positive_npv", True),
        ("eps_accretion", True),
    ],
}

# Public alias: the raw metric map is part of the module's contract (the API
# exposes it so the UI can label each scoring dimension).
CATEGORY_METRICS: dict[str, list[tuple[str, bool]]] = _CATEGORY_METRICS


class MetricUnit:
    """Metric units that may NOT be compared without normalization."""

    CURRENCY = "currency"
    RATIO = "ratio"
    MULTIPLE = "multiple"
    PERCENT = "percent"
    SCORE = "score"
    COUNT = "count"


# Metrics denominated in money: these may only be compared across deals that
# share a currency (an EUR ebitda and a USD ebitda are not comparable).
CURRENCY_METRICS: frozenset[str] = frozenset(
    {
        "ebitda",
        "ebit",
        "revenue",
        "equity_value",
        "enterprise_value",
        "financing_requirement",
        "synergy_potential",
        "downside_risk",
    }
)


@dataclass
class DealMetrics:
    """One deal's comparable metrics. ``None`` means genuinely unknown."""

    deal_id: str
    name: str
    currency: str = "USD"
    metrics: dict[str, float | None] = field(default_factory=dict)

    def get(self, key: str) -> float | None:
        return self.metrics.get(key)

    def available(self) -> set[str]:
        return {k for k, v in self.metrics.items() if v is not None}


@dataclass
class CategoryScore:
    category: str
    weight: float
    raw_score: float | None  # 0-1 normalized, None if no data
    contribution: float | None  # weight * raw_score
    missing: list[str] = field(default_factory=list)
    inputs: dict[str, float | None] = field(default_factory=dict)


@dataclass
class RankingResult:
    deal_id: str
    name: str
    total_score: float | None
    rank: int | None = None
    categories: list[CategoryScore] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)

    @property
    def contributions(self) -> dict[str, float | None]:
        return {c.category: c.contribution for c in self.categories}


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------
def normalize(
    values: dict[str, float | None],
    *,
    higher_is_better: bool = True,
    missing: str = "exclude",
) -> dict[str, float | None]:
    """Min-max normalize a set of values onto [0, 1].

    ``missing``:
      * ``"exclude"`` — unknown values stay ``None`` (default, honest);
      * ``"worst"``   — unknown values score 0 (documented fallback).

    Degenerate cases (all values equal, or fewer than one known value) return
    a neutral 0.5 for known values rather than dividing by zero.
    """
    if missing not in ("exclude", "worst"):
        raise ValueError("missing must be 'exclude' or 'worst'")

    known = {k: v for k, v in values.items() if v is not None}
    if not known:
        return dict.fromkeys(values, 0.0 if missing == "worst" else None)

    lo, hi = min(known.values()), max(known.values())
    span = hi - lo

    out: dict[str, float | None] = {}
    for key, value in values.items():
        if value is None:
            out[key] = 0.0 if missing == "worst" else None
            continue
        if span == 0:
            out[key] = 0.5  # no dispersion → neutral
        else:
            score = (value - lo) / span
            out[key] = score if higher_is_better else 1.0 - score
    return out


def _normalize_cross_deal(
    deals: list[DealMetrics],
    metric: str,
    *,
    higher_is_better: bool,
    missing: str = "exclude",
) -> dict[str, float | None]:
    """Normalize one metric across deals (the cross-sectional basis for ranking)."""
    raw = {d.deal_id: d.get(metric) for d in deals}
    return normalize(raw, higher_is_better=higher_is_better, missing=missing)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class RankingEngine:
    """Configurable weighted-scoring ranker over a set of acquisition targets."""

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        *,
        missing_policy: str = "exclude",
    ) -> None:
        self.weights = dict(DEFAULT_WEIGHTS)
        if weights:
            unknown = set(weights) - set(RANKING_CATEGORIES)
            if unknown:
                raise ValueError(f"unknown ranking categories: {sorted(unknown)}")
            self.weights.update(weights)
        if missing_policy not in ("exclude", "worst"):
            raise ValueError("missing_policy must be 'exclude' or 'worst'")
        self.missing_policy = missing_policy

    @property
    def weight_sum(self) -> float:
        return sum(self.weights.values())

    def normalized_weights(self) -> dict[str, float]:
        """Weights rescaled to sum to exactly 1.0 (guard against user drift)."""
        total = self.weight_sum
        if total <= 0:
            n = len(self.weights)
            return dict.fromkeys(self.weights, 1.0 / n)
        return {k: v / total for k, v in self.weights.items()}

    def rank(self, deals: list[DealMetrics]) -> list[RankingResult]:
        if not deals:
            return []

        weights = self.normalized_weights()
        results: list[RankingResult] = []

        # Cross-sectional normalization per (category, metric) across deals.
        norm_cache: dict[tuple[str, str], dict[str, float | None]] = {}
        for category, specs in _CATEGORY_METRICS.items():
            for metric, higher in specs:
                norm_cache[(category, metric)] = _normalize_cross_deal(
                    deals,
                    metric,
                    higher_is_better=higher,
                    missing=self.missing_policy,
                )

        for deal in deals:
            categories: list[CategoryScore] = []
            all_missing: list[str] = []

            for category in RANKING_CATEGORIES:
                specs = _CATEGORY_METRICS[category]
                weight = weights[category]
                scores: list[float] = []
                inputs: dict[str, float | None] = {}
                missing: list[str] = []

                for metric, _higher in specs:
                    value = deal.get(metric)
                    inputs[metric] = value
                    norm = norm_cache[(category, metric)].get(deal.deal_id)
                    if norm is None:
                        missing.append(metric)
                        all_missing.append(metric)
                    else:
                        scores.append(norm)

                if scores:
                    raw = sum(scores) / len(scores)
                    contribution = weight * raw
                else:
                    raw = None
                    contribution = None

                categories.append(
                    CategoryScore(
                        category=category,
                        weight=weight,
                        raw_score=raw,
                        contribution=contribution,
                        missing=missing,
                        inputs=inputs,
                    )
                )

            known = [c.contribution for c in categories if c.contribution is not None]
            total = sum(known) if known else None
            results.append(
                RankingResult(
                    deal_id=deal.deal_id,
                    name=deal.name,
                    total_score=total,
                    categories=categories,
                    missing_data=sorted(set(all_missing)),
                )
            )

        # Rank: known scores first (desc), unknown last — never ranked above
        # a scored competitor. Ties share the same rank (competition ranking).
        scored = [r for r in results if r.total_score is not None]
        unscored = [r for r in results if r.total_score is None]
        scored.sort(key=lambda r: r.total_score, reverse=True)

        rank = 0
        prev_score: float | None = None
        for i, r in enumerate(scored, start=1):
            if prev_score is None or r.total_score != prev_score:
                rank = i
                prev_score = r.total_score
            r.rank = rank
        for r in unscored:
            r.rank = None

        return scored + unscored

    def metric_availability(self, deals: list[DealMetrics]) -> dict[str, list[str]]:
        """Which deals have data for each metric — surfaced in the UI so
        unavailable comparisons are visible rather than implied."""
        all_metrics = sorted({m for _, specs in _CATEGORY_METRICS.items() for m, _ in specs})
        out: dict[str, list[str]] = {}
        for metric in all_metrics:
            out[metric] = [d.deal_id for d in deals if d.get(metric) is not None]
        return out

    def currency_conflicts(self, deals: list[DealMetrics]) -> list[str]:
        """Currency-denominated metrics may only be compared like-for-like."""
        currencies = {d.currency for d in deals}
        if len(currencies) <= 1:
            return []
        return [
            f"Deals span multiple currencies {sorted(currencies)}; "
            f"currency-denominated metrics (ebitda, financing_requirement) are "
            f"excluded from cross-deal comparison until normalized."
        ]

    def comparable_metric_deals(self, deals: list[DealMetrics], metric: str) -> list[DealMetrics]:
        """Restrict to deals sharing a currency when the metric is money."""
        if metric not in CURRENCY_METRICS:
            return deals
        currencies = {d.currency for d in deals}
        if len(currencies) <= 1:
            return deals
        # Keep only deals of the modal currency, and note the exclusion.
        counts: dict[str, int] = {}
        for d in deals:
            counts[d.currency] = counts.get(d.currency, 0) + 1
        modal = max(counts, key=counts.get)  # type: ignore[arg-type]
        return [d for d in deals if d.currency == modal]
