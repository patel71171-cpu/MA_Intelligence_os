# Architecture

M&A Intelligence OS is structured as a **modular monolith** with strict separation between deterministic financial calculation, HTTP persistence/orchestration, and React presentation.

```
frontend/ (React 19 + TypeScript + Vite + Tailwind CSS v4 + Plotly)
   │  REST / JSON over HTTP (JWT Bearer Auth)
backend/ (FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic)
   │  Adapts persisted inputs -> calls deterministic engines
src/ (Pure Python Financial & Quantitative Engines)
   ├─ edgar/       SEC XBRL CompanyFacts + filings
   ├─ providers/   DataProvider protocol + SecEdgarProvider + India/Generic stubs
   ├─ research/    3-statement grid + 14 derived financial ratios
   ├─ standalone/  Driver-based 3-statement projections
   ├─ valuation/   WACC, FCFF DCF, Reverse DCF
   ├─ comps/       Trading multiples
   ├─ precedents/  Curated precedent transactions + premiums-paid
   ├─ deal/        Consideration, Sources & Uses, PPA -> Goodwill
   ├─ combine/     Pro Forma IS/BS/CF, EPS bridge, A/D, Contribution
   ├─ lbo/         Multi-tranche LBO, fixed-point debt schedule, IRR/MOIC
   ├─ ranking/     Weighted multi-deal scoring & currency safety
   ├─ workbook/    Live-formula Excel (.xlsx) writers (flagship + extended)
   ├─ report/      WeasyPrint PDF memos & matplotlib charts
   └─ verify/      6 invariants, XBRL tie-out, Excel<->Python differential, lint
```

## Architectural Rules
1. `src/*` never imports FastAPI or SQLAlchemy and never fabricates missing data (`None` = honest unknown).
2. `backend/app/services/ai_assistant.py` is strictly read-only over retrieved database evidence and never computes or alters financial figures.
3. All multi-tenant endpoints scope queries by `workspace_id` and `OrganizationMember` entitlement.
