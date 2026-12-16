"""Extended live-formula Excel workbook & PDF builder for hypothetical, LBO,
Monte Carlo risk, Post-Merger Integration, and Multi-Deal Comparison reports.

Preserves ``src/workbook/writer.py`` (the 13-tab flagship SNPS/ANSS & CSCO/SPLK
deliverables) untouched while enabling real Excel/PDF exports for all 5
workflows in M&A Intelligence OS.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

_HDR_FILL = PatternFill("solid", fgColor="102A43")
_HDR_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="102A43")
_SEC_FONT = Font(name="Calibri", size=11, bold=True, color="102A43")
_BODY_FONT = Font(name="Calibri", size=10, color="1E293B")
_INPUT_FONT = Font(name="Calibri", size=10, color="0000FF")


def write_deal_intelligence_workbook(
    out_path: str | Path,
    *,
    deal_meta: dict[str, Any],
    merger_outputs: dict[str, Any] | None = None,
    lbo_outputs: dict[str, Any] | None = None,
    simulation_outputs: dict[str, Any] | None = None,
    integration_data: dict[str, Any] | None = None,
    comparison_data: dict[str, Any] | None = None,
) -> Path:
    """Write a multi-tab live-formula Excel workbook for any deal/portfolio."""
    wb = Workbook()
    fixed = datetime(2026, 1, 1, 0, 0, 0)
    wb.properties.created = fixed
    wb.properties.modified = fixed

    # 1. Cover
    ws_cov = wb.active
    ws_cov.title = "Cover"
    ws_cov["A1"] = "M&A INTELLIGENCE OS — DECISION INTELLIGENCE WORKBOOK"
    ws_cov["A1"].font = _TITLE_FONT
    ws_cov["A3"] = "Deal Name"
    ws_cov["B3"] = deal_meta.get("name", "")
    ws_cov["A4"] = "Mode"
    ws_cov["B4"] = deal_meta.get("mode", "hypothetical")
    ws_cov["A5"] = "Acquirer / Target"
    ws_cov["B5"] = (
        f"{deal_meta.get('acquirer_ticker', '—')} / {deal_meta.get('target_ticker', '—')}"
    )
    ws_cov["A6"] = "Currency"
    ws_cov["B6"] = deal_meta.get("currency", "USD")
    ws_cov["A7"] = "Stage"
    ws_cov["B7"] = deal_meta.get("stage", "")
    ws_cov["A9"] = "Disclaimer"
    ws_cov["B9"] = "Analytical decision-support model. Blue = inputs, Black = formulas/outputs."
    _style_sheet(ws_cov)

    # 2. Merger Model
    if merger_outputs:
        ws_m = wb.create_sheet("Merger Model")
        ws_m["A1"] = "Merger Model — Consideration, S&U, PPA & Accretion/Dilution"
        ws_m["A1"].font = _TITLE_FONT
        cons = merger_outputs.get("consideration", {})
        ppa = merger_outputs.get("ppa", {})
        r = 3
        ws_m.cell(r, 1, "Metric").font = _HDR_FONT
        ws_m.cell(r, 1).fill = _HDR_FILL
        ws_m.cell(r, 2, "Value").font = _HDR_FONT
        ws_m.cell(r, 2).fill = _HDR_FILL
        r += 1
        for k, v in [
            ("Cash per share", cons.get("cash_per_share")),
            ("Stock per share value", cons.get("stock_per_share_value")),
            ("Total offer per share", f"=B{r}+B{r + 1}"),
            ("Target shares", cons.get("target_shares")),
            ("Equity purchase price", f"=B{r + 2}*B{r + 3}"),
            ("Implied premium", cons.get("implied_premium_pct")),
            ("Goodwill created", ppa.get("goodwill")),
            (
                "Breakeven synergies",
                merger_outputs.get("sensitivity", {}).get("breakeven_synergies"),
            ),
        ]:
            ws_m.cell(r, 1, k).font = _BODY_FONT
            c = ws_m.cell(r, 2, v)
            c.font = _BODY_FONT if isinstance(v, str) and v.startswith("=") else _INPUT_FONT
            r += 1
        acc = merger_outputs.get("accretion", [])
        if acc:
            r += 1
            for col, hdr in enumerate(
                ["Year", "Acquirer EPS", "Pro Forma EPS", "Accretion / (Dilution)"], start=1
            ):
                cell = ws_m.cell(r, col, hdr)
                cell.font = _HDR_FONT
                cell.fill = _HDR_FILL
            r += 1
            for row_a in acc:
                ws_m.cell(r, 1, row_a.get("year"))
                ws_m.cell(r, 2, row_a.get("acquirer_standalone_eps"))
                ws_m.cell(r, 3, row_a.get("pro_forma_eps"))
                ws_m.cell(r, 4, f"=IF(B{r}=0,0,(C{r}-B{r})/ABS(B{r}))")
                ws_m.cell(r, 4).number_format = "0.0%"
                r += 1
        _style_sheet(ws_m)

    # 3. LBO & Debt Schedule
    if lbo_outputs:
        ws_l = wb.create_sheet("LBO")
        ws_l["A1"] = "Private Equity LBO — Entry, Returns & Operating Model"
        ws_l["A1"].font = _TITLE_FONT
        rows_kv = [
            ("Entry EV", lbo_outputs.get("entry_ev")),
            ("Entry EBITDA", lbo_outputs.get("entry_ebitda")),
            ("Entry Multiple", "=B3/B4"),
            ("Sponsor Equity", lbo_outputs.get("sponsor_equity")),
            ("Debt Funded", lbo_outputs.get("debt_funded")),
            ("Exit EV", lbo_outputs.get("exit_ev")),
            ("Exit Equity", lbo_outputs.get("exit_equity")),
            ("MOIC", "=B9/B6"),
            ("IRR", lbo_outputs.get("irr")),
        ]
        for idx, (k, v) in enumerate(rows_kv, start=3):
            ws_l.cell(idx, 1, k).font = _BODY_FONT
            c = ws_l.cell(idx, 2, v)
            c.font = _BODY_FONT if isinstance(v, str) and v.startswith("=") else _INPUT_FONT
            if k == "IRR":
                c.number_format = "0.0%"
            elif k in ("Entry Multiple", "MOIC"):
                c.number_format = '0.00"x"'
        ws_d = wb.create_sheet("Debt Schedule")
        ws_d["A1"] = "LBO Debt Schedule (Reconciled)"
        ws_d["A1"].font = _TITLE_FONT
        hdrs = [
            "Year",
            "Tranche",
            "Opening",
            "Draw",
            "PIK Accrual",
            "Mandatory Repay",
            "Optional Repay",
            "Closing",
            "Cash Interest",
        ]
        for c_i, h in enumerate(hdrs, start=1):
            cell = ws_d.cell(3, c_i, h)
            cell.font = _HDR_FONT
            cell.fill = _HDR_FILL
        for r_i, row_s in enumerate(lbo_outputs.get("schedule", []), start=4):
            ws_d.cell(r_i, 1, row_s.get("year"))
            ws_d.cell(r_i, 2, row_s.get("tranche"))
            ws_d.cell(r_i, 3, row_s.get("opening"))
            ws_d.cell(r_i, 4, row_s.get("draw"))
            ws_d.cell(r_i, 5, row_s.get("pik_accrual"))
            ws_d.cell(r_i, 6, row_s.get("mandatory_repay"))
            ws_d.cell(r_i, 7, row_s.get("optional_repay"))
            ws_d.cell(r_i, 8, f"=C{r_i}+D{r_i}+E{r_i}-F{r_i}-G{r_i}")
            ws_d.cell(r_i, 9, row_s.get("interest_cash"))
        _style_sheet(ws_l)
        _style_sheet(ws_d)

    # 4. Monte Carlo Summary
    if simulation_outputs:
        ws_r = wb.create_sheet("Monte Carlo Risk")
        ws_r["A1"] = "Quantitative Risk — Monte Carlo Summary"
        ws_r["A1"].font = _TITLE_FONT
        ws_r["A2"] = (
            f"Seed: {simulation_outputs.get('seed')} | Draws: {simulation_outputs.get('n_simulations')}"
        )
        hdrs = ["Metric", "Mean", "Std Dev", "P5 (VaR 95%)", "Median", "P95", "P(> 0)", "CVaR 95%"]
        for c_i, h in enumerate(hdrs, start=1):
            cell = ws_r.cell(4, c_i, h)
            cell.font = _HDR_FONT
            cell.fill = _HDR_FILL
        r_i = 5
        for m_name, st in (simulation_outputs.get("metrics") or {}).items():
            ws_r.cell(r_i, 1, m_name)
            ws_r.cell(r_i, 2, st.get("mean"))
            ws_r.cell(r_i, 3, st.get("std"))
            ws_r.cell(r_i, 4, st.get("var_95"))
            ws_r.cell(r_i, 5, st.get("median"))
            ws_r.cell(r_i, 6, st.get("p95"))
            ws_r.cell(r_i, 7, st.get("prob_positive"))
            ws_r.cell(r_i, 8, st.get("cvar_95"))
            r_i += 1
        _style_sheet(ws_r)

    # 5. Post-Merger Integration
    if integration_data:
        ws_p = wb.create_sheet("Post-Merger Integration")
        ws_p["A1"] = "Post-Merger Integration & Synergy Realization"
        ws_p["A1"].font = _TITLE_FONT
        hdrs = ["Synergy", "Type", "Expected", "Revised", "Realized", "Impl Cost", "Variance"]
        for c_i, h in enumerate(hdrs, start=1):
            cell = ws_p.cell(3, c_i, h)
            cell.font = _HDR_FONT
            cell.fill = _HDR_FILL
        r_i = 4
        for s in integration_data.get("synergies", []):
            ws_p.cell(r_i, 1, s.get("name"))
            ws_p.cell(r_i, 2, s.get("synergy_type"))
            ws_p.cell(r_i, 3, s.get("expected_value"))
            ws_p.cell(
                r_i,
                4,
                s.get("revised_value")
                if s.get("revised_value") is not None
                else s.get("expected_value"),
            )
            ws_p.cell(r_i, 5, s.get("realized_value"))
            ws_p.cell(r_i, 6, s.get("implementation_cost"))
            ws_p.cell(r_i, 7, f"=E{r_i}-D{r_i}")
            r_i += 1
        _style_sheet(ws_p)

    # 6. Multi-Deal Comparison
    if comparison_data:
        ws_c = wb.create_sheet("Multi-Deal Comparison")
        ws_c["A1"] = "Multi-Deal Target Ranking & Comparison"
        ws_c["A1"].font = _TITLE_FONT
        hdrs = ["Rank", "Deal", "Total Score", "Missing Metrics"]
        for c_i, h in enumerate(hdrs, start=1):
            cell = ws_c.cell(3, c_i, h)
            cell.font = _HDR_FONT
            cell.fill = _HDR_FILL
        r_i = 4
        for row_c in comparison_data.get("results", []):
            ws_c.cell(r_i, 1, row_c.get("rank"))
            ws_c.cell(r_i, 2, row_c.get("name"))
            ws_c.cell(r_i, 3, row_c.get("total_score"))
            ws_c.cell(r_i, 4, ", ".join(row_c.get("missing") or []))
            r_i += 1
        _style_sheet(ws_c)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def render_deal_intelligence_pdf(
    out_path: str | Path,
    *,
    deal_meta: dict[str, Any],
    merger_outputs: dict[str, Any] | None = None,
    lbo_outputs: dict[str, Any] | None = None,
    simulation_outputs: dict[str, Any] | None = None,
    integration_data: dict[str, Any] | None = None,
    comparison_data: dict[str, Any] | None = None,
) -> Path:
    """Render an institutional Investment Committee PDF for any deal/workflow."""
    from weasyprint import HTML

    def _fmt(v: Any, pct: bool = False) -> str:
        if v is None:
            return "—"
        if isinstance(v, (int, float)):
            return f"{v * 100:.1f}%" if pct else f"{v:,.2f}"
        return str(v)

    sections: list[str] = [
        "<h1>M&amp;A Intelligence OS — Investment Committee Report</h1>",
        f"<p><strong>Deal:</strong> {deal_meta.get('name')} | <strong>Mode:</strong> {deal_meta.get('mode')} | "
        f"<strong>Pair:</strong> {deal_meta.get('acquirer_ticker') or '—'} → {deal_meta.get('target_ticker') or '—'} | "
        f"<strong>Currency:</strong> {deal_meta.get('currency', 'USD')}</p>",
    ]
    if merger_outputs:
        cons = merger_outputs.get("consideration", {})
        ppa = merger_outputs.get("ppa", {})
        sections.append("<h2>1. Merger Model &amp; Purchase Accounting</h2>")
        sections.append(
            f"<table><tr><th>Offer/sh</th><th>Equity Purchase Price</th><th>Goodwill</th><th>Breakeven Synergies</th></tr>"
            f"<tr><td>{_fmt(cons.get('total_per_share'))}</td><td>{_fmt(cons.get('equity_purchase_price'))}</td>"
            f"<td>{_fmt(ppa.get('goodwill'))}</td><td>{_fmt(merger_outputs.get('sensitivity', {}).get('breakeven_synergies'))}</td></tr></table>"
        )
    if lbo_outputs:
        sections.append("<h2>2. Private Equity LBO Analysis</h2>")
        sections.append(
            f"<table><tr><th>Entry EV</th><th>Sponsor Equity</th><th>Exit Equity</th><th>IRR</th><th>MOIC</th></tr>"
            f"<tr><td>{_fmt(lbo_outputs.get('entry_ev'))}</td><td>{_fmt(lbo_outputs.get('sponsor_equity'))}</td>"
            f"<td>{_fmt(lbo_outputs.get('exit_equity'))}</td><td>{_fmt(lbo_outputs.get('irr'), pct=True)}</td>"
            f"<td>{_fmt(lbo_outputs.get('moic'))}x</td></tr></table>"
        )
    if simulation_outputs:
        sections.append("<h2>3. Quantitative Risk (Monte Carlo)</h2>")
        rows = "".join(
            f"<tr><td>{k}</td><td>{_fmt(v.get('mean'))}</td><td>{_fmt(v.get('var_95'))}</td>"
            f"<td>{_fmt(v.get('p95'))}</td><td>{_fmt(v.get('prob_positive'), pct=True)}</td></tr>"
            for k, v in (simulation_outputs.get("metrics") or {}).items()
        )
        sections.append(
            f"<p>Seed: {simulation_outputs.get('seed')} | Draws: {simulation_outputs.get('n_simulations')}</p>"
            f"<table><tr><th>Metric</th><th>Mean</th><th>VaR 95%</th><th>P95</th><th>P(&gt;0)</th></tr>{rows}</table>"
        )
    if integration_data and integration_data.get("synergies"):
        sections.append("<h2>4. Post-Merger Integration &amp; Synergies</h2>")
        rows = "".join(
            f"<tr><td>{s.get('name')}</td><td>{s.get('synergy_type')}</td>"
            f"<td>{_fmt(s.get('expected_value'))}</td><td>{_fmt(s.get('realized_value'))}</td></tr>"
            for s in integration_data.get("synergies", [])
        )
        sections.append(
            f"<table><tr><th>Synergy</th><th>Type</th><th>Expected</th><th>Realized</th></tr>{rows}</table>"
        )
    if comparison_data and comparison_data.get("results"):
        sections.append("<h2>5. Multi-Deal Ranking</h2>")
        rows = "".join(
            f"<tr><td>#{r.get('rank')}</td><td>{r.get('name')}</td><td>{_fmt(r.get('total_score'))}</td></tr>"
            for r in comparison_data.get("results", [])
        )
        sections.append(f"<table><tr><th>Rank</th><th>Deal</th><th>Score</th></tr>{rows}</table>")

    html = (
        "<!doctype html><html><head><meta charset='utf-8'><style>"
        "body{font-family:sans-serif;font-size:11px;color:#0f172a;margin:28px;}"
        "h1{color:#102a43;border-bottom:2px solid #102a43;padding-bottom:6px;}"
        "h2{color:#1e3a5f;margin-top:18px;}"
        "table{width:100%;border-collapse:collapse;margin-top:8px;}"
        "th,td{border:1px solid #cbd5e1;padding:5px 8px;text-align:left;}"
        "th{background:#f1f5f9;font-weight:600;}"
        "</style></head><body>"
        + "\n".join(sections)
        + "<p style='margin-top:24px;color:#64748b;font-size:9px;'>"
        "Analytical decision-support report generated from deterministic Python engine outputs. Not investment advice.</p>"
        "</body></html>"
    )
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html).write_pdf(str(out))
    return out


def _style_sheet(ws) -> None:
    ws.column_dimensions["A"].width = 34
    for col in ("B", "C", "D", "E", "F", "G", "H", "I"):
        ws.column_dimensions[col].width = 18
    for cell in ws[1]:
        cell.alignment = Alignment(vertical="center")
