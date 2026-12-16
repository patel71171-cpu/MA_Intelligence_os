"""Multi-deal comparison and target ranking.

Wraps the deterministic ``src.ranking`` engine. Every response decomposes
each score into ``weight × normalized`` contributions so the UI can explain
a ranking, and reports which metrics were unavailable rather than filling
them with zeros.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from src.ranking import DealMetrics, RankingEngine
from src.ranking.engine import CATEGORY_METRICS, DEFAULT_WEIGHTS, RANKING_CATEGORIES

from backend.app.api._workspace import require_workspace
from backend.app.database import get_db
from backend.app.models import (
    Deal,
    ModelRun,
    ScoringWeight,
    TargetRanking,
    User,
)
from backend.app.schemas import RankingRequest, RankingResponse, RankRow, WeightIn
from backend.app.security import get_current_user

router = APIRouter(prefix="/comparison", tags=["comparison"])


@router.get("/categories")
def categories(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """The configurable scoring dimensions and their default weights."""
    return {
        "categories": list(RANKING_CATEGORIES),
        "default_weights": dict(DEFAULT_WEIGHTS),
        "metric_map": {cat: [m for m, _higher in _metrics_for(cat)] for cat in RANKING_CATEGORIES},
    }


@router.get("/weights/{workspace_id}")
def get_weights(
    workspace_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_workspace(db, user, workspace_id)
    rows = db.scalars(select(ScoringWeight).where(ScoringWeight.workspace_id == workspace_id)).all()
    stored = {r.category: r.weight for r in rows}
    merged = dict(DEFAULT_WEIGHTS)
    merged.update(stored)
    return {
        "workspace_id": workspace_id,
        "weights": merged,
        "overrides": stored,
        "weight_sum": sum(merged.values()),
    }


@router.put("/weights/{workspace_id}")
def set_weights(
    workspace_id: str,
    payloads: list[WeightIn],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Persist workspace scoring weights (validated against known categories)."""
    require_workspace(db, user, workspace_id)
    known = set(RANKING_CATEGORIES)
    for p in payloads:
        if p.category not in known:
            raise HTTPException(
                status_code=422,
                detail=f"unknown category {p.category!r}; expected one of {sorted(known)}",
            )
    for p in payloads:
        row = db.scalars(
            select(ScoringWeight).where(
                ScoringWeight.workspace_id == workspace_id,
                ScoringWeight.category == p.category,
            )
        ).first()
        if row is None:
            db.add(
                ScoringWeight(
                    workspace_id=workspace_id,
                    category=p.category,
                    weight=p.weight,
                    rationale=p.rationale,
                )
            )
        else:
            row.weight = p.weight
            row.rationale = p.rationale
    db.flush()
    return get_weights(workspace_id, user=user, db=db)


@router.post("/rank", response_model=RankingResponse)
def rank_targets(
    payload: RankingRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RankingResponse:
    """Rank the deals in a workspace using the configured weights.

    Metric inputs are assembled from each deal's stored assumptions and latest
    model run. A metric with no stored value stays ``None`` and is reported as
    missing — it is never defaulted to zero.
    """
    require_workspace(db, user, payload.workspace_id)

    weights = dict(DEFAULT_WEIGHTS)
    stored = db.scalars(
        select(ScoringWeight).where(ScoringWeight.workspace_id == payload.workspace_id)
    ).all()
    weights.update({r.category: r.weight for r in stored})
    weights.update(payload.weights)

    if payload.deal_ids:
        missing = set(payload.deal_ids) - _workspace_deal_ids(db, payload.workspace_id)
        if missing:
            raise HTTPException(
                status_code=400, detail=f"deals not in workspace: {sorted(missing)}"
            )
        stmt = select(Deal).where(Deal.id.in_(payload.deal_ids))
    else:
        stmt = select(Deal).where(Deal.workspace_id == payload.workspace_id)

    deals = list(db.scalars(stmt.order_by(Deal.name)).all())
    if not deals:
        raise HTTPException(status_code=400, detail="no deals to rank in this workspace")

    metric_inputs = [_deal_metrics(db, deal) for deal in deals]
    engine = RankingEngine(weights)
    results = engine.rank(metric_inputs)

    notes: list[str] = []
    notes.extend(engine.currency_conflicts(metric_inputs))
    unscored = [r.name for r in results if r.total_score is None]
    if unscored:
        notes.append(
            f"{len(unscored)} deal(s) had no comparable metrics and were left "
            f"unranked rather than scored zero: {', '.join(unscored)}."
        )

    rows = [
        RankRow(
            deal_id=r.deal_id,
            name=r.name,
            total_score=r.total_score if r.total_score is not None else 0.0,
            category_scores={c.category: c.raw_score for c in r.categories},
            contributions={c.category: c.contribution for c in r.categories},
            missing=r.missing_data,
            rank=r.rank or 0,
        )
        for r in results
    ]

    response = RankingResponse(
        workspace_id=payload.workspace_id,
        weights=engine.normalized_weights(),
        weight_sum=engine.weight_sum,
        rows=rows,
        missing_data_notes=notes,
        metric_availability=engine.metric_availability(metric_inputs),
    )

    db.add(
        TargetRanking(
            workspace_id=payload.workspace_id,
            weights=response.weights,
            results=[row.model_dump(mode="json") for row in rows],
            missing_data_notes=notes,
        )
    )
    db.flush()
    return response


@router.get("/rankings/{workspace_id}")
def list_rankings(
    workspace_id: str,
    limit: int = 20,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stored ranking runs (each is reproducible from its weights + inputs)."""
    require_workspace(db, user, workspace_id)
    rows = db.scalars(
        select(TargetRanking)
        .where(TargetRanking.workspace_id == workspace_id)
        .order_by(TargetRanking.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "weights": r.weights,
            "results": r.results,
            "missing_data_notes": r.missing_data_notes,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/matrix")
def comparison_matrix(
    workspace_id: str,
    deal_ids: str | None = Query(None, description="Comma-separated deal IDs"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Side-by-side comparison matrix across 18 institutional metrics."""
    require_workspace(db, user, workspace_id)
    stmt = select(Deal).where(Deal.workspace_id == workspace_id)
    if deal_ids:
        ids = [d.strip() for d in deal_ids.split(",") if d.strip()]
        stmt = stmt.where(Deal.id.in_(ids))
    deals = list(db.scalars(stmt.order_by(Deal.name)).all())

    metric_defs = [
        ("enterprise_value", "Enterprise Value", "currency"),
        ("equity_value", "Equity Value", "currency"),
        ("revenue", "Revenue", "currency"),
        ("ebitda", "EBITDA", "currency"),
        ("ebitda_margin", "EBITDA Margin", "percent"),
        ("revenue_growth", "Revenue Growth", "percent"),
        ("ev_ebitda", "EV / EBITDA", "multiple"),
        ("ev_revenue", "EV / Revenue", "multiple"),
        ("acquisition_premium", "Acquisition Premium", "percent"),
        ("eps_accretion", "Year-1 EPS Accretion", "percent"),
        ("expected_irr", "Expected IRR", "percent"),
        ("moic", "MOIC", "multiple"),
        ("synergy_potential", "Synergy Potential", "currency"),
        ("financing_requirement", "Financing Requirement", "currency"),
        ("integration_score", "Integration Complexity (0-10)", "score"),
        ("regulatory_score", "Regulatory Risk (0-10)", "score"),
        ("downside_risk", "Downside Risk (VaR 95%)", "currency"),
        ("probability_positive_npv", "P(Positive NPV)", "percent"),
    ]

    deal_cols = []
    for d in deals:
        dm = _deal_metrics(db, d)
        deal_cols.append(
            {
                "deal_id": d.id,
                "name": d.name,
                "mode": d.mode,
                "stage": d.stage,
                "currency": d.currency,
                "metrics": {key: dm.metrics.get(key) for key, _, _ in metric_defs},
            }
        )

    currencies = sorted({d.currency for d in deals})
    return {
        "workspace_id": workspace_id,
        "currencies": currencies,
        "currency_warning": (
            f"Multiple currencies present ({', '.join(currencies)}); currency metrics are not directly comparable."
            if len(currencies) > 1
            else None
        ),
        "metric_definitions": [
            {"key": k, "label": lbl, "unit": unit} for k, lbl, unit in metric_defs
        ],
        "deals": deal_cols,
    }


@router.get("/export")
def export_comparison_csv(
    workspace_id: str,
    deal_ids: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Downloadable side-by-side comparison matrix as CSV."""
    import csv
    import io

    matrix = comparison_matrix(workspace_id=workspace_id, deal_ids=deal_ids, user=user, db=db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    deals = matrix["deals"]
    writer.writerow(["Metric", "Unit"] + [f"{d['name']} ({d['currency']})" for d in deals])
    for m in matrix["metric_definitions"]:
        row = [m["label"], m["unit"]]
        for d in deals:
            v = d["metrics"].get(m["key"])
            row.append("" if v is None else v)
        writer.writerow(row)
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="multi_deal_comparison.csv"'},
    )


# ---------------------------------------------------------------------------
# Metric assembly
# ---------------------------------------------------------------------------
def _workspace_deal_ids(db: Session, workspace_id: str) -> set[str]:
    return set(db.scalars(select(Deal.id).where(Deal.workspace_id == workspace_id)))


def _metrics_for(category: str) -> list[tuple[str, bool]]:
    return CATEGORY_METRICS[category]


def _deal_metrics(db: Session, deal: Deal) -> DealMetrics:
    """Extract comparable metrics from stored assumptions + model outputs.

    Every value is traced back to a stored, provenance-carrying record; a
    metric that was never recorded comes back as ``None``.
    """
    assumptions = {a.key: a for a in deal.assumptions}
    latest = db.scalars(
        select(ModelRun).where(ModelRun.deal_id == deal.id).order_by(ModelRun.created_at.desc())
    ).first()

    outputs: dict[str, Any] = {}
    if latest is not None and isinstance(latest.outputs, dict):
        outputs = latest.outputs

    def as_num(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    metrics: dict[str, float | None] = {}
    # Explicit assumption keys (analyst judgement, 0-10 scales).
    for key in (
        "strategic_score",
        "integration_score",
        "regulatory_score",
        "expected_irr",
        "moic",
        "probability_positive_npv",
        "eps_accretion",
        "acquisition_premium",
        "ev_ebitda",
        "ev_revenue",
        "debt_ebitda",
        "financing_requirement",
        "ebitda_margin",
        "revenue_growth",
        "ebitda",
        "revenue",
        "enterprise_value",
        "equity_value",
        "synergy_potential",
        "downside_risk",
    ):
        metrics[key] = as_num(assumptions[key].value) if key in assumptions else None

    # Fall back to engine/model outputs when the assumption is absent.
    for key in (
        "ev_ebitda",
        "ev_revenue",
        "acquisition_premium",
        "eps_accretion",
        "expected_irr",
        "moic",
        "ebitda_margin",
        "revenue_growth",
        "ebitda",
        "revenue",
        "debt_ebitda",
        "enterprise_value",
        "equity_value",
    ):
        if metrics.get(key) is None and key in outputs:
            metrics[key] = as_num(outputs[key])
    # Map LBO outputs (`irr`, `entry_ev`, `debt_funded`) if present
    if metrics.get("expected_irr") is None and "irr" in outputs:
        metrics["expected_irr"] = as_num(outputs["irr"])
    if metrics.get("enterprise_value") is None and "entry_ev" in outputs:
        metrics["enterprise_value"] = as_num(outputs["entry_ev"])
    if metrics.get("financing_requirement") is None and "debt_funded" in outputs:
        metrics["financing_requirement"] = as_num(outputs["debt_funded"])

    return DealMetrics(
        deal_id=deal.id,
        name=deal.name,
        currency=deal.currency or "USD",
        metrics=metrics,
    )
