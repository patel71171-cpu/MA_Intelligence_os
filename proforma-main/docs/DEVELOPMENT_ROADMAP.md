# Development Roadmap & Status

| Phase | Scope | Status |
|---|---|---|
| **Phase 0** | Repository audit, `src/primary.py` shim, `recalc_cache` fix | ✅ Complete |
| **Phase 1** | FastAPI backend, 24-table PostgreSQL schema + Alembic, JWT auth, `src/lbo`, `src/ranking`, `monte_carlo`, React shell | ✅ Complete |
| **Phase 2** | `src/providers`, `src/research`, SEC ingestion, Comps, Reverse DCF, editable Merger Model, Pro Forma IS/BS/CF | ✅ Complete |
| **Phase 3** | LBO 2D sensitivities & promote, Monte Carlo CDF/Heatmap/Reverse-Stress/Scenarios | ✅ Complete |
| **Phase 4** | Multi-deal 18-metric comparison matrix, CSV export, weighted ranking | ✅ Complete |
| **Phase 5** | PMI CSV/XLSX actuals import, plan-vs-actual wiring, value creation attribution | ✅ Complete |
| **Phase 6** | Evidence-grounded AI Research Assistant (RAG), extended Excel & PDF deliverables | ✅ Complete |
| **Phase 7** | Docker Compose, CI pipeline, end-to-end workflow tests, full documentation | ✅ Complete |

## Known Limitations
- `IndiaProvider` and `GenericProvider` are intentional stubs raising `NotImplementedError` (HTTP 501) until external regional filing feeds/credentials are configured.
- Live SEC EDGAR fetching requires `PROFORMA_OFFLINE=0` and network access; offline mode uses committed SNPS/ANSS/CSCO/SPLK fixtures.
