# Changelog

## 0.2.0 — M&A Intelligence OS Full Platform Completion
- Added `src/providers` (`DataProvider`, `SecEdgarProvider`, `FixtureProvider`, `IndiaProvider` stub, `GenericProvider` stub) and `src/research` (3-statement assembly + 14 derived financial ratios).
- Fixed `PrecedentTransaction.premium_pct` parsing and stats.
- Extended `engine_bridge.py` to dispatch both Synopsys/ANSYS and Cisco/Splunk plus editable merger models (with Pro Forma CF).
- Added backend APIs: `/companies/{id}/ingest|filings|statements`, `/valuation/comps|reverse-dcf`, `/deals/{id}/merger/run`, `/risk/simulations/{id}/heatmap`, `/risk/reverse-stress`, `/risk/scenarios/*`, `/lbo/sensitivities`, `/integration/actuals/import`, `/integration/{id}/attribution`, `/comparison/matrix|export`, `/ai/query|memo-draft`, and dynamic Excel/PDF report generation (`src/workbook/extended.py`).
- Completed all 12+ frontend pages and added the evidence-grounded AI Research Assistant drawer.
- Added Docker Compose, Dockerfiles, `.env.example`, end-to-end workflow tests, and §14 documentation.

## 0.1.0 — Phase 1 Foundation
- FastAPI backend, 24-table SQLAlchemy schema + Alembic, JWT auth, `src/lbo`, `src/ranking`, Monte Carlo service, and initial React + Vite SPA.
