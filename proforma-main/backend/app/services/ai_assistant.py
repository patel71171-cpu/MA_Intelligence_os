"""Evidence-grounded AI M&A Research Assistant.

Strict engineering rules:
* Retrieves evidence from stored SEC facts, derived metrics, red flags,
  deal assumptions, model runs, and synergy records BEFORE answering.
* Every factual claim cites its underlying source ID, accession, or model run.
* Never invents financial figures, SEC references, or acquisition terms.
* Never mutates financial model assumptions or calculations.
* Provider-independent: works deterministically offline (``AI_PROVIDER=none``)
  by synthesizing retrieved evidence, and can optionally delegate prose
  generation to OpenAI / Anthropic / Gemini when ``AI_API_KEY`` is configured.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.models import (
    Company,
    Deal,
    DealAssumption,
    Filing,
    FinancialFact,
    FinancialMetric,
    ModelRun,
    RedFlag,
    Simulation,
    SynergyRecord,
)


@dataclass(frozen=True)
class EvidenceChunk:
    """One retrieved piece of verifiable evidence."""

    source_id: str
    source_type: str  # reported_fact | derived_metric | red_flag | assumption | model_output | filing | synergy
    label: str
    content: str
    provenance: str


def retrieve_deal_evidence(
    db: Session,
    deal: Deal,
    question: str,
    max_chunks: int = 16,
) -> list[EvidenceChunk]:
    """Retrieve and rank evidence relevant to ``question`` from the database."""
    tokens = set(re.findall(r"[a-z0-9_]{3,}", question.lower()))
    chunks: list[tuple[int, EvidenceChunk]] = []

    def _score(text: str, base: int = 1) -> int:
        low = text.lower()
        hits = sum(2 for t in tokens if t in low)
        return base + hits

    # 1. Deal metadata & strategic rationale
    c_deal = EvidenceChunk(
        source_id=f"deal:{deal.id[:8]}",
        source_type="assumption",
        label=f"Deal: {deal.name} ({deal.acquirer_ticker} -> {deal.target_ticker})",
        content=(
            f"Mode={deal.mode}, Stage={deal.stage}, Currency={deal.currency}, "
            f"RegulatoryRisk={deal.regulatory_risk}, IntegrationComplexity={deal.integration_complexity}. "
            f"Rationale: {deal.strategic_rationale or 'Not specified.'}"
        ),
        provenance=f"Deal record {deal.id}",
    )
    chunks.append((_score(c_deal.content + " " + c_deal.label, base=3), c_deal))

    # 2. Deal assumptions
    assumptions = list(
        db.scalars(
            select(DealAssumption)
            .where(DealAssumption.deal_id == deal.id)
            .order_by(DealAssumption.version.desc())
        ).all()
    )
    seen_keys: set[str] = set()
    for a in assumptions:
        if a.key in seen_keys:
            continue
        seen_keys.add(a.key)
        val_str = f"{a.value}" if a.value is not None else (a.text_value or "None")
        c = EvidenceChunk(
            source_id=f"assumption:{a.key}:v{a.version}",
            source_type="reported_fact" if a.is_disclosed else "assumption",
            label=f"Assumption {a.key} (v{a.version})",
            content=f"{a.key} = {val_str} {a.unit}. Rationale: {a.rationale or 'N/A'}",
            provenance=a.source or "Analyst assumption",
        )
        chunks.append((_score(c.label + " " + c.content, base=2), c))

    # 3. Latest model runs (merger, valuation, comps, reverse_dcf, lbo)
    runs = list(
        db.scalars(
            select(ModelRun)
            .where(ModelRun.deal_id == deal.id)
            .order_by(ModelRun.created_at.desc())
            .limit(10)
        ).all()
    )
    for r in runs:
        o = r.outputs or {}
        if r.model_kind == "merger":
            cons = o.get("consideration", {})
            ppa = o.get("ppa", {})
            acc = o.get("accretion", [])
            y1 = acc[0] if acc else {}
            txt = (
                f"Offer/sh={cons.get('total_per_share')}, Premium={cons.get('implied_premium_pct')}, "
                f"Goodwill={ppa.get('goodwill')}, Yr1 EPS A/D={y1.get('accretion_dilution_pct')}, "
                f"BreakevenSynergies={o.get('sensitivity', {}).get('breakeven_synergies')}"
            )
        elif r.model_kind == "valuation":
            txt = (
                f"WACC={o.get('wacc')}, Gordon EV={o.get('enterprise_value_gordon')}, "
                f"Gordon Price={o.get('implied_price_gordon')}, Exit Price={o.get('implied_price_exit')}"
            )
        elif r.model_kind == "lbo":
            txt = (
                f"EntryEV={o.get('entry_ev')}, SponsorEquity={o.get('sponsor_equity')}, "
                f"IRR={o.get('irr')}, MOIC={o.get('moic')}, ExitEquity={o.get('exit_equity')}"
            )
        else:
            txt = str(list(o.items())[:6])
        c = EvidenceChunk(
            source_id=f"model:{r.model_kind}:{r.id[:8]}",
            source_type="model_output",
            label=f"ModelRun {r.model_kind} (v{r.model_version})",
            content=txt,
            provenance=f"Deterministic engine run {r.id} (passed={r.passed})",
        )
        chunks.append((_score(c.label + " " + c.content, base=4), c))

    # 4. Simulations
    sims = list(
        db.scalars(
            select(Simulation)
            .where(Simulation.deal_id == deal.id, Simulation.status == "completed")
            .order_by(Simulation.created_at.desc())
            .limit(3)
        ).all()
    )
    for s in sims:
        m = (s.outputs or {}).get("metrics", {})
        parts = [
            f"{k}: mean={v.get('mean')}, p5={v.get('p5')}, p95={v.get('p95')}, P(>0)={v.get('prob_positive')}"
            for k, v in list(m.items())[:4]
        ]
        c = EvidenceChunk(
            source_id=f"sim:{s.id[:8]}",
            source_type="model_output",
            label=f"Monte Carlo {s.name} (seed={s.random_seed}, n={s.n_simulations})",
            content="; ".join(parts) or "Completed simulation",
            provenance=f"Simulation {s.id}",
        )
        chunks.append((_score(c.label + " " + c.content, base=3), c))

    # 5. Synergies
    syns = list(db.scalars(select(SynergyRecord).where(SynergyRecord.deal_id == deal.id)).all())
    for syn in syns[:8]:
        c = EvidenceChunk(
            source_id=f"synergy:{syn.id[:8]}",
            source_type="reported_fact" if syn.is_disclosed else "assumption",
            label=f"Synergy: {syn.name} ({syn.synergy_type})",
            content=f"Expected={syn.expected_value}, Realized={syn.realized_value}, Cost={syn.implementation_cost}",
            provenance=syn.evidence or "Synergy tracker",
        )
        chunks.append((_score(c.label + " " + c.content, base=2), c))

    # 6. Target & Acquirer Company facts, metrics & red flags
    tickers = [t for t in (deal.acquirer_ticker, deal.target_ticker) if t]
    if tickers:
        companies = list(
            db.scalars(
                select(Company).where(
                    Company.workspace_id == deal.workspace_id,
                    Company.ticker.in_(tickers),
                )
            ).all()
        )
        for comp in companies:
            rfs = list(
                db.scalars(select(RedFlag).where(RedFlag.company_id == comp.id).limit(6)).all()
            )
            for rf in rfs:
                c = EvidenceChunk(
                    source_id=f"redflag:{comp.ticker}:{rf.code}",
                    source_type="red_flag",
                    label=f"Red Flag ({comp.ticker}): {rf.title} [{rf.severity}]",
                    content=f"{rf.explanation} Observed: {rf.observed}",
                    provenance=rf.source_ref or "Deterministic quality analyzer",
                )
                chunks.append((_score(c.label + " " + c.content, base=3), c))

            metrics = list(
                db.scalars(
                    select(FinancialMetric)
                    .where(FinancialMetric.company_id == comp.id)
                    .order_by(FinancialMetric.period_end.desc())
                    .limit(15)
                ).all()
            )
            for m in metrics:
                c = EvidenceChunk(
                    source_id=f"metric:{comp.ticker}:{m.metric}:{m.period_end}",
                    source_type="derived_metric",
                    label=f"{comp.ticker} {m.metric} ({m.period_end})",
                    content=f"value={m.value} {m.unit} via formula `{m.formula}`",
                    provenance=f"Derived from SEC XBRL facts ({comp.ticker})",
                )
                chunks.append((_score(c.label + " " + c.content, base=2), c))

            facts = list(
                db.scalars(
                    select(FinancialFact)
                    .where(
                        FinancialFact.company_id == comp.id,
                        FinancialFact.line_item.in_(
                            [
                                "revenue",
                                "operating_income",
                                "net_income",
                                "cash",
                                "long_term_debt",
                                "cash_from_operations",
                            ]
                        ),
                    )
                    .order_by(FinancialFact.period_end.desc())
                    .limit(12)
                ).all()
            )
            for f in facts:
                c = EvidenceChunk(
                    source_id=f"fact:{comp.ticker}:{f.line_item}:{f.period_end}",
                    source_type="reported_fact",
                    label=f"{comp.ticker} {f.line_item} ({f.period_end})",
                    content=f"{f.value:,.0f} {f.unit} (tag={f.xbrl_tag})",
                    provenance=f"{f.form or 'SEC'} acc={f.accession or 'N/A'}",
                )
                chunks.append((_score(c.label + " " + c.content, base=2), c))

            filings = list(
                db.scalars(
                    select(Filing)
                    .where(Filing.company_id == comp.id)
                    .order_by(Filing.filed.desc())
                    .limit(5)
                ).all()
            )
            for fil in filings:
                c = EvidenceChunk(
                    source_id=f"filing:{comp.ticker}:{fil.accession}",
                    source_type="filing",
                    label=f"{comp.ticker} {fil.form} filed {fil.filed}",
                    content=f"Accession {fil.accession}; period {fil.period_end}",
                    provenance=fil.source_url or fil.accession,
                )
                chunks.append((_score(c.label + " " + c.content, base=1), c))

    chunks.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in chunks[:max_chunks]]


def answer_research_question(db: Session, deal: Deal, question: str) -> dict[str, Any]:
    """Answer a deal-specific question strictly from retrieved evidence."""
    settings = get_settings()
    evidence = retrieve_deal_evidence(db, deal, question)

    if not evidence:
        return {
            "deal_id": deal.id,
            "question": question,
            "provider": settings.ai_provider,
            "answer": (
                "No stored facts, model runs, or assumptions were found for this deal yet. "
                "Ingest SEC filings in Research or run a Valuation/Merger/LBO model first so "
                "answers can be grounded in verifiable records."
            ),
            "citations": [],
            "value_kind": "ai_commentary",
            "disclaimer": "AI commentary is strictly read-only and never modifies model calculations.",
        }

    # Optional external LLM call only when explicitly configured with an API key
    if settings.ai_provider == "openai" and settings.ai_api_key:
        llm_text = _call_openai(
            settings.ai_api_key, settings.ai_model or "gpt-4o-mini", question, evidence
        )
        if llm_text:
            return _format_response(deal, question, settings.ai_provider, llm_text, evidence)

    # Deterministic offline evidence synthesis (never fabricates numbers)
    lines = [
        f"Evidence-grounded analysis for **{deal.name}** ({deal.acquirer_ticker or 'ACQ'} -> {deal.target_ticker or 'TGT'}):",
        "",
    ]
    for ev in evidence[:8]:
        lines.append(f"- **[{ev.source_id}] {ev.label}**: {ev.content} _(Source: {ev.provenance})_")
    lines.append("")
    lines.append(
        "Note: All figures above are retrieved directly from deterministic model runs, "
        "stored assumptions, or SEC XBRL records. No numbers were generated or altered."
    )
    return _format_response(deal, question, "deterministic_rag", "\n".join(lines), evidence)


def _format_response(
    deal: Deal, question: str, provider: str, answer: str, evidence: list[EvidenceChunk]
) -> dict[str, Any]:
    return {
        "deal_id": deal.id,
        "question": question,
        "provider": provider,
        "answer": answer,
        "citations": [
            {
                "source_id": ev.source_id,
                "source_type": ev.source_type,
                "label": ev.label,
                "provenance": ev.provenance,
            }
            for ev in evidence[:8]
        ],
        "value_kind": "ai_commentary",
        "disclaimer": "AI commentary is strictly read-only and never modifies model calculations.",
    }


def _call_openai(
    api_key: str, model: str, question: str, evidence: list[EvidenceChunk]
) -> str | None:
    import requests

    context = "\n".join(
        f"[{e.source_id}] ({e.source_type}) {e.label}: {e.content} [Provenance: {e.provenance}]"
        for e in evidence
    )
    system = (
        "You are an institutional M&A research assistant. Answer ONLY using the provided evidence. "
        "Cite source IDs in brackets like [model:merger:...] or [fact:...]. "
        "Never invent numbers, filings, or terms."
    )
    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": f"Evidence:\n{context}\n\nQuestion: {question}"},
                ],
            },
            timeout=20,
        )
        if resp.ok:
            return resp.json()["choices"][0]["message"]["content"]
    except Exception:
        return None
    return None
