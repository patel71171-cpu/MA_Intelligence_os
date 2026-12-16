"""Report generation: Excel workbooks and PDF memos for a deal.

Generation calls the *existing* deterministic builders in ``src/`` — this
router never re-implements layout or financial logic. Artifacts are written
to the configured output directory and registered in the ``reports`` table.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models import (
    AuditLog,
    ModelRun,
    Report,
    Simulation,
    SynergyRecord,
    TargetRanking,
    User,
)
from backend.app.schemas import ReportCreate, ReportOut
from backend.app.security import get_current_user

router = APIRouter(prefix="/reports", tags=["reports"])

# Which tickers each committed fixture covers. Kept explicit (rather than
# inferred from filenames) so a missing fixture is reported honestly.
_FIXTURE_TICKERS: dict[str, frozenset[str]] = {
    "snps_anss": frozenset({"SNPS", "ANSS"}),
    "csco_splk": frozenset({"CSCO", "SPLK"}),
}


def _fixture_tickers(deal_key: str) -> frozenset[str]:
    return _FIXTURE_TICKERS.get(deal_key, frozenset())


@router.get("", response_model=list[ReportOut])
def list_reports(
    deal_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if deal_id:
        _get_deal(db, user, deal_id)
        stmt = select(Report).where(Report.deal_id == deal_id)
    else:
        # Reports are workspace-scoped; listing them unfiltered would leak
        # titles and file paths across organizations.
        from backend.app.api._workspace import user_workspaces

        ws_ids = [w.id for w in user_workspaces(db, user)]
        if not ws_ids:
            return []
        stmt = select(Report).where(Report.workspace_id.in_(ws_ids))
    return list(db.scalars(stmt.order_by(Report.created_at.desc()).limit(200)).all())


@router.post("", response_model=ReportOut, status_code=201)
def generate_report(
    payload: ReportCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Report:
    """Build an Excel or PDF deliverable for a deal.

    Historical benchmark deals (Synopsys/ANSYS, Cisco/Splunk) use the
    committed flagship 13-tab workbook & 9-section memo builders. All other
    deals (hypothetical, LBO, Monte Carlo risk, PMI, multi-deal comparison)
    generate a live-formula workbook or PDF from their persisted model runs.
    """
    import importlib.util

    if payload.deal_id is None:
        raise HTTPException(status_code=422, detail="deal_id is required")
    deal = _get_deal(db, user, payload.deal_id)

    if payload.kind not in ("excel", "pdf", "comparison"):
        raise HTTPException(
            status_code=422,
            detail=f"unsupported report kind {payload.kind!r}; expected 'excel', 'pdf', or 'comparison'",
        )

    settings = get_settings()
    settings.out_dir.mkdir(parents=True, exist_ok=True)

    spec_path = Path(__file__).resolve().parents[3] / "scripts" / "build_deliverables.py"
    module_spec = importlib.util.spec_from_file_location("_build_deliverables", spec_path)
    if module_spec is None or module_spec.loader is None:
        raise HTTPException(status_code=500, detail="deliverable builder not found")
    builder = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(builder)

    tickers = {deal.acquirer_ticker.upper(), deal.target_ticker.upper()}
    deal_key = next(
        (key for key in builder.DEALS if tickers & _fixture_tickers(key)),
        None,
    )

    path: Path | None = None
    if deal.mode == "historical":
        if deal_key is None:
            available = ", ".join(sorted(builder.DEALS)) or "(none)"
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No committed data fixture for "
                    f"{deal.acquirer_ticker}/{deal.target_ticker or '(unset)'}; "
                    f"available fixtures: {available}. Import SEC EDGAR fixtures "
                    f"before generating a deliverable."
                ),
            )
        if payload.kind in ("excel", "pdf"):
            try:
                written = builder._build_deal(deal_key)
            except FileNotFoundError as exc:
                raise HTTPException(status_code=409, detail=f"fixture missing: {exc}") from exc
            except Exception as exc:
                raise HTTPException(
                    status_code=500, detail=f"report generation failed: {exc}"
                ) from exc

            cfg = builder.DEALS[deal_key]
            filename = cfg["xlsx"] if payload.kind == "excel" else cfg["pdf"]
            candidates = [Path(settings.out_dir) / filename]
            ext = ".xlsx" if payload.kind == "excel" else ".pdf"
            candidates.extend(Path(p) for p in written if Path(p).suffix == ext)
            path = next((p for p in candidates if p.exists()), None)
    if path is None:
        # Dynamic workbook / PDF from persisted model runs, simulations, PMI, and rankings
        from src.workbook.extended import (
            render_deal_intelligence_pdf,
            write_deal_intelligence_workbook,
        )

        runs = list(
            db.scalars(
                select(ModelRun)
                .where(ModelRun.deal_id == deal.id)
                .order_by(ModelRun.created_at.desc())
            ).all()
        )
        latest_merger = next((r.outputs for r in runs if r.model_kind == "merger"), None)
        latest_lbo = next((r.outputs for r in runs if r.model_kind == "lbo"), None)
        latest_sim = db.scalars(
            select(Simulation)
            .where(Simulation.deal_id == deal.id, Simulation.status == "completed")
            .order_by(Simulation.created_at.desc())
        ).first()
        synergies = list(
            db.scalars(select(SynergyRecord).where(SynergyRecord.deal_id == deal.id)).all()
        )
        latest_rank = db.scalars(
            select(TargetRanking)
            .where(TargetRanking.workspace_id == deal.workspace_id)
            .order_by(TargetRanking.created_at.desc())
        ).first()

        deal_meta = {
            "id": deal.id,
            "name": deal.name,
            "mode": deal.mode,
            "stage": deal.stage,
            "acquirer_ticker": deal.acquirer_ticker,
            "target_ticker": deal.target_ticker,
            "currency": deal.currency,
        }
        int_data = (
            {
                "synergies": [
                    {
                        "name": s.name,
                        "synergy_type": s.synergy_type,
                        "expected_value": s.expected_value,
                        "revised_value": s.revised_value,
                        "realized_value": s.realized_value,
                        "implementation_cost": s.implementation_cost,
                    }
                    for s in synergies
                ]
            }
            if synergies
            else None
        )
        comp_data = (
            {"results": latest_rank.results} if latest_rank and latest_rank.results else None
        )

        safe_slug = "".join(c if c.isalnum() else "_" for c in deal.name)[:40] or deal.id[:8]
        if payload.kind == "excel":
            target_path = Path(settings.out_dir) / f"{safe_slug}_{deal.id[:8]}.xlsx"
            path = write_deal_intelligence_workbook(
                target_path,
                deal_meta=deal_meta,
                merger_outputs=latest_merger,
                lbo_outputs=latest_lbo,
                simulation_outputs=latest_sim.outputs if latest_sim else None,
                integration_data=int_data,
                comparison_data=comp_data,
            )
        else:
            target_path = Path(settings.out_dir) / f"{safe_slug}_{deal.id[:8]}.pdf"
            try:
                path = render_deal_intelligence_pdf(
                    target_path,
                    deal_meta=deal_meta,
                    merger_outputs=latest_merger,
                    lbo_outputs=latest_lbo,
                    simulation_outputs=latest_sim.outputs if latest_sim else None,
                    integration_data=int_data,
                    comparison_data=comp_data,
                )
            except OSError as exc:
                raise HTTPException(
                    status_code=503,
                    detail=f"PDF renderer native library unavailable: {exc}",
                ) from exc

    if path is None or not path.exists():
        raise HTTPException(status_code=500, detail="expected report output missing")

    report = Report(
        deal_id=deal.id,
        workspace_id=deal.workspace_id,
        kind=payload.kind,
        title=payload.title or f"{deal.name} — {payload.kind.upper()}",
        file_path=str(path),
        size_bytes=path.stat().st_size,
        model_version="1",
        created_by=user.id,
    )
    db.add(report)
    db.flush()
    db.add(
        AuditLog(
            user_id=user.id,
            action="report.generate",
            entity_type="report",
            entity_id=report.id,
            detail={"kind": payload.kind, "deal_id": deal.id, "bytes": report.size_bytes},
        )
    )
    return report


@router.get("/{report_id}/download")
def download_report(
    report_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.deal_id:
        _get_deal(db, user, report.deal_id)

    path = Path(report.file_path)
    if not path.exists():
        raise HTTPException(
            status_code=410,
            detail="Report file no longer exists on disk; regenerate it.",
        )
    media = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if path.suffix == ".xlsx"
        else "application/pdf"
    )
    return FileResponse(path, media_type=media, filename=path.name)


@router.get("/{report_id}/checksum")
def report_checksum(
    report_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """SHA-256 of the artifact — used to prove reproducible builds."""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.deal_id:
        _get_deal(db, user, report.deal_id)
    path = Path(report.file_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Report file missing on disk")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "report_id": report.id,
        "sha256": digest,
        "size_bytes": path.stat().st_size,
        "model_version": report.model_version,
    }
