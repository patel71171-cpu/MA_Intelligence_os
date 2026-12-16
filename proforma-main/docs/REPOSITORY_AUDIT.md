# REPOSITORY_AUDIT.md — Phase 0

_Audited: 2026-12-16. Baseline commit `64380f6`. All 300 tests green,
97.3% line+branch coverage, `ruff check` and `ruff format --check` clean._

---

## 1. Existing architecture

`proforma` is a **deterministic, offline-first merger-model pipeline**. One
Python engine computes every number; three deliverables (live-formula Excel,
WeasyPrint PDF memo, machine verification) derive from a single
`MergerModelBundle` — the single source of truth.

```
SEC EDGAR (XBRL CompanyFacts + DEFM14A/S-4/8-K text)
  └─ src/edgar      NormalizedFacts + DealTerms + FairnessDisclosure (provenance-stamped)
       │
  src/standalone    driver-based 3-statement models (revolver plug, fixed-point interest)
       │
  src/deal          consideration · sources & uses · purchase price accounting → goodwill
       │
  src/combine       pro forma IS/BS · EPS bridge · accretion/dilution · contribution
       ├─ src/valuation, src/comps   standalone DCF + reproduced comps
       ├─ src/scenarios              premium×synergies / mix grids + breakeven
       ├─ src/fairness               reproduce disclosed fairness ranges → overlap
       │
  src/primary  →   one MergerModelBundle (single source of truth)
       ├─ src/workbook   live-formula .xlsx (13 tabs) + cached values
       ├─ src/report     WeasyPrint memo PDF + 7 matplotlib charts
       └─ src/verify     tie-out · Excel↔Python differential · invariants · report-lint
```

**Design strengths to preserve**

| Strength | Where |
|---|---|
| Provenance on every fact (XBRL tag, accession, form, filed date) | `src/schema.py:248-274` |
| Honest-unknown `None` — missing is never zero-filled silently | `src/interfaces.py:118`, `src/comps/engine.py:117` |
| Restatement resolution, superseded facts retained | `src/schema.py:299-321` |
| Single source of truth → workbook/PDF/verify all derive from one bundle | `src/interfaces.py:527-570` |
| Excel↔Python differential to the cent | `src/workbook/writer.py:790` |
| Report-number lint (fabricated table number fails the build) | `src/verify/report_lint.py:47` |
| Byte-identical deterministic rebuilds | `src/workbook/writer.py:754`, `recalc_cache.py:80` |
| 6 financial invariants + XBRL tie-out (1,728 lines) | `src/verify/invariants.py`, `tieout.py` |
| Engine generalizes to a 2nd deal with **zero engine changes** | `src/flagship_csco_splk.py` |

---

## 2. Reusable module inventory

### 2.1 Financial calculation inventory (all verified by tests)

| Capability | Module | Public API | Status |
|---|---|---|---|
| XBRL normalization, restatement resolution | `src/edgar/normalize.py` | `load_normalized_facts(ticker, facts_dir=)` | ✅ reusable, ticker-generic |
| SEC client (offline-first, rate-limited) | `src/edgar/client.py` | `EdgarClient(offline=)`, `lookup_cik`, `get_company_facts` | ✅ |
| Filing discovery + document text | `src/edgar/filings.py` | `list_filings`, `find_documents`, `get_document_text` | ✅ |
| 3-statement driver model | `src/standalone/builder.py` | `ThreeStatementBuilder.build_historical/project` | ✅ company-agnostic |
| DCF (FCFF, Gordon + exit multiple, mid-year) | `src/valuation/engine.py` | `DCFValuationEngine.wacc/dcf`, `dcf_from_ufcf` | ✅ |
| WACC / CAPM | `src/valuation/engine.py:72` | `WACCInputs` → `float` | ✅ |
| Comparable companies | `src/comps/engine.py` | `CompsEngine.build_peer_multiples`, `implied_range_from_multiple` | ✅ |
| Precedent transactions | `src/precedents/loader.py` | `load_precedents`, `summary_stats` | ⚠️ see §5.1 |
| Consideration / S&U / PPA → goodwill | `src/deal/engine.py` | `DealEngineImpl.build` | ✅ |
| Pro forma IS/BS, EPS bridge, A/D, contribution | `src/combine/engine.py` | `CombinationEngine.combine` | ✅ |
| Sensitivity grids + breakeven synergies | `src/scenarios/engine.py` | `build_sensitivities`, `breakeven_synergies` | ✅ |
| Fairness-opinion differential | `src/fairness/engine.py` | `run_fairness_differential` | ✅ |
| Financial invariants | `src/verify/invariants.py` | `run_all(bundle)` (6 invariants) | ✅ |
| XBRL tie-out | `src/verify/tieout.py` | `tie_out_historical`, `balance_sheet_ties` | ✅ |
| Live-formula workbook (13 tabs) | `src/workbook/writer.py` | `ExcelWorkbookWriter.write` | ✅ extensible (§5.3) |
| PDF memo (9 sections) + 7 charts | `src/report/` | `render_memo`, `build_all_charts` | ✅ |
| Report number lint | `src/verify/report_lint.py` | `lint_report_numbers` | ✅ |

### 2.2 Frozen contracts (do not break)
- `src/schema.py` — `LineItem` (56 members), `Period`, `Fact`, `Provenance`,
  `NormalizedFacts`, `DealTerms`, `FairnessDisclosure`, `SourcedValue/Range`.
- `src/interfaces.py` — engine `Protocol`s + `MergerModelBundle`.
- `docs/WORKBOOK_SPEC.md`, `docs/MEMO_SPEC.md`.

---

## 3. Dependency analysis

| Package | Version | Role |
|---|---|---|
| requests, openpyxl, matplotlib, formulas, weasyprint, python-dateutil | pinned in `pyproject.toml` | existing engine |
| **numpy 2.5.1, scipy 1.18.1, pandas 3.0.5** | already installed | **required by Monte Carlo (Phase 3)** |
| fastapi 0.142.2, uvicorn, pydantic 2.13.4 | installed | Phase 1 backend |
| SQLAlchemy 2.1.1, alembic 1.20.1, psycopg 3.3.10 | installed | Phase 1 persistence |
| python-jose, passlib, bcrypt | installed | Phase 1 auth |
| React 19.3, Vite, Tailwind 4.3, plotly.js-dist-min, react-router | installed in `frontend/` | Phase 1 frontend |

**Environment notes (this machine)**
- Python 3.14.6 (project targets ≥3.12 — compatible).
- WeasyPrint needs GTK: installed via MSYS2 → `C:\msys64\mingw64\bin` must be
  on `PATH` for PDF rendering. **Affects only PDF tests.**
- PostgreSQL 16 running in Docker (`ma_intel_pg`, port 5432), connectivity verified.
- Docker daemon available; no local `psql` client.

---

## 4. Current testing status

```
300 tests · 97.3% coverage (gate ≥90%) · ruff check ✓ · ruff format ✓
PROFORMA_OFFLINE=1 pytest -m "not live"  →  ALL GREEN
scripts/build_deliverables.py            →  both deals built, byte-identical on rebuild
```

**Three defects found and fixed in Phase 0 (baseline commit `64380f6`):**

1. **`src/primary.py` missing.** 11 test modules, `scripts/build_deliverables.py`
   and `src/fairness/engine.py` import `from src.primary import
   build_flagship_bundle`, but the file was absent from the archive while
   `src/flagship.py` held its exact contents. → Added a re-export shim
   `src/primary.py` (preserves both import paths; no logic duplication).
2. **`src/workbook/recalc_cache.py` sheet-name regex too strict.** It matched
   `<sheet name="..."` requiring `name` to be the first attribute; openpyxl
   emits `xmlns:r` first, so `_sheet_names_by_worksheet_file` returned `{}` and
   **every cached formula value was silently skipped** (2 test failures). →
   Rewrote as order-independent attribute parsing.
3. **Ruff lint/format drift** (4 trailing-whitespace errors, 1 file). → fixed.

Pre-existing **environment** failure, not a code defect: WeasyPrint's native
GTK libraries were absent on Windows (9 test errors). → installed via MSYS2.

---

## 5. Identified architectural limitations

### 5.1 Precedent `premium_pct` is dead data
`data/curated/precedents_software.csv` has a `premium_pct` column and
`loader.py:44` lists it in `_STAT_METRICS`, but `PrecedentTransaction`
(`interfaces.py:203`) has **no `premium_pct` field**. `getattr(p,
"premium_pct", None)` at `loader.py:104` is always `None` → **premium-paid
statistics are never produced**, and `ev` (parsed) is never used. Premiums-paid
is a core M&A valuation method the platform must expose.

### 5.2 Deal extraction is not generic
`extract.py` / `extract_csco_splk.py` hard-code accessions, dates, regex
anchors and advisor names. A third historical deal requires a new module.
`load_normalized_facts` *is* ticker-generic, but requires a committed
`companyfacts_{TICKER}_{CIK}.json`.

### 5.3 Workbook has no tab registry
Adding a tab requires touching 4+ places (`SH_*` constant, `SHEET_ORDER`,
`_tab()` method, `write()` call). No registry abstraction — acceptable for the
existing 13 tabs, but new deliverable tabs (LBO, Monte Carlo, comparison) need
a deliberate extension point.

### 5.4 Pro forma has no cash-flow statement
`src/combine/engine.py` pushes IS + BS only. No pro forma CF statement.

### 5.5 No Decimal / no currency layer
100% native `float`; precision managed via tolerances only. Single implicit
USD. No FX conversion. (Documented convention: raw USD magnitudes.)

---

## 6. Missing modules (verified by exhaustive grep)

| Required capability | Present? | Evidence |
|---|---|---|
| **LBO / IRR / MOIC / debt schedule / cash sweep / mezzanine** | ❌ | zero matches for `lbo\|irr\|moic\|mezzanine\|cash_sweep\|term_loan` in `*.py` |
| **Monte Carlo / distributions / correlation / VaR / CVaR** | ❌ | no numpy/scipy import in `src/`; only seeded `random` in one test file |
| **Multi-deal comparison / ranking / weighted scoring** | ❌ | two deals built independently via a dict in `scripts/build_deliverables.py:57` |
| **Post-merger integration / synergy actuals / milestones** | ❌ | `SynergyCase` is a *planned ramp* only; no actuals, no variance, no milestones |
| **Database / SQLAlchemy / Alembic** | ❌ | zero matches; persistence is flat files only |
| **HTTP API / FastAPI** | ❌ | only outbound SEC client |
| **Frontend (React/TS/Vite)** | ❌ | no `package.json`/`.tsx` in repo |
| **Authentication** | ❌ | zero matches |
| **Financial quality / red-flag analysis** | ❌ | no flagging module |
| **AI research assistant / RAG** | ❌ | absent |

---

## 7. Proposed final architecture

Modular monolith: **one Python package** hosting the deterministic engine, a
**FastAPI service layer** exposing it, a **React SPA** consuming it, and
**PostgreSQL** persisting workspaces/models/simulations. The existing engine is
never re-implemented — it is *wrapped*.

```
frontend/  React 19 + TS (strict) + Vite + Tailwind 4 + Plotly + react-router
   │  HTTP/JSON  (typed API client, no financial logic in the browser)
backend/  FastAPI + Pydantic + SQLAlchemy 2 + Alembic + JWT auth
   │  imports (never re-implements)
src/      ── EXISTING ENGINE (preserved) ─────────────────────────
   edgar · standalone · valuation · comps · precedents · deal · combine
   scenarios · fairness · workbook · report · verify · schema · interfaces
   │  + NEW deterministic engines (same conventions: float, raw USD, None=unknown)
   lbo/        entry, capital structure, debt schedule w/ circularity, IRR/MOIC, exit
   risk/       distributions, correlated sampling, Monte Carlo, VaR/CVaR, tornado
   ranking/    multi-metric normalization + configurable weighted scoring
   quality/    financial red-flag detection (evidence-linked)
   research/   company profile, historical metrics, ratios
   providers/  data-provider adapter interface (SEC implemented, others stubbed)
data/      PostgreSQL (via backend) + committed SEC fixtures (preserved)
```

**Layering rule:** `src/*` = deterministic, pure, no I/O beyond fixtures, no
FastAPI/SQLAlchemy imports. `backend/` = HTTP, auth, persistence, orchestration.
`frontend/` = presentation only. **AI never computes a financial figure.**

---

## 8. Database schema (summary — full DDL in `DATABASE_SCHEMA.md`)

Normalized, versioned, provenance-carrying:

- **Identity:** `users`, `organizations`, `org_members`, `workspaces`
- **Reference data:** `companies`, `filings`, `financial_facts`
  (line_item, period, value, currency, unit, accession, form, filed, source_url,
  extraction_method, validation_status), `financial_metrics`
- **Deals:** `deals`, `deal_participants`, `deal_assumptions` (versioned),
  `valuation_models`, `merger_models`, `lbo_models`, `debt_tranches`
- **Risk:** `simulations` (id, seed, n_sims, model_version, correlation matrix,
  timestamp), `simulation_results`, `scenarios`
- **PMI:** `integration_projects`, `integration_milestones`, `synergy_records`,
  `actual_financial_results`
- **Portfolio:** `target_comparisons`, `scoring_weights`, `rankings`
- **Governance:** `reports`, `audit_logs`, `model_versions`

Indexes on `(workspace_id, ...)`, `(company_id, line_item, period_end)`, and
partial indexes on active deals.

---

## 9. Financial engine design

- **Deterministic core.** Every figure from a pure Python function. LBO/risk
  engines reuse `src/schema.LineItem`, `StatementSet`, `WACCInputs`,
  `DealTerms`, `DealAssumptions` — *shared primitives, separate transaction
  logic* (strategic merger ≠ PE buyout).
- **Precision.** Keep the engine's documented `float` + tolerance convention
  (already enforced by 300 tests); add explicit `currency` and `unit` on every
  persisted figure. Do **not** retrofit Decimal — it would invalidate the
  verified differential tie-outs for zero financial benefit at these magnitudes.
- **Provenance taxonomy** (persisted on every figure):
  `reported_fact | derived_metric | assumption | model_output | ai_commentary`.
- **Reconciliation gates** extended beyond the existing 6: sources=uses,
  A=L+E, goodwill↔PPA, EPS bridge, debt schedule roll-forward
  (opening + draw − repay = closing), IRR↔cash flows, Monte Carlo
  reproducibility, ranking weight normalization.

---

## 10. API structure (REST, `/api/v1`)

```
auth/        POST register · login · refresh · me
companies/   GET search · GET {ticker} · GET {ticker}/facts · GET {ticker}/metrics
             GET {ticker}/filings · POST {ticker}/redflags
deals/       CRUD · POST {id}/clone · GET {id}/bundle
valuation/   POST dcf · comps · precedents · footballfield   (reads a deal)
merger/      GET {dealId} · PATCH assumptions → recalculate
lbo/         CRUD model · POST {id}/calculate · GET sensitivities
risk/        POST simulations (seed, n_sims, distributions, correlation)
             GET {id} · GET {id}/tornado · GET {id}/heatmap
integration/ projects · milestones · synergies · actuals (CSV/Excel import)
comparison/  targets CRUD · POST rank (weights) · GET matrix
reports/     POST excel · POST pdf · GET {id} download
audit/       GET provenance for any figure · GET model versions
```

Every response that carries a financial figure also carries its provenance and
`model_version`.

---

## 11. Data-provider architecture

```python
class DataProvider(Protocol):
    def available(self) -> bool: ...
    def company_profile(self, ref: CompanyRef) -> CompanyProfile: ...
    def financial_statements(self, ref, periods) -> NormalizedFacts: ...
    def filings(self, ref, forms) -> list[FilingRef]: ...
```

- **`SecEdgarProvider`** — implemented, wraps existing `src/edgar`. Offline
  mode reads committed fixtures; live mode respects SEC fair-access.
- **`FixtureProvider`** — always-available offline demo path (clearly labelled).
- **`GenericProvider` / `IndiaProvider`** — stubs raising `NotImplementedError`
  with a documented extension guide. **No fabricated data for unsupported
  jurisdictions.**

---

## 12. Development phases

| Phase | Scope | Entry gate |
|---|---|---|
| **0** Repository audit | ✅ done — this document | 300 tests green |
| **1** Foundation | backend app, DB schema + migrations, auth, workspaces, API skeleton, frontend shell, engine bridge | migrations apply; login works; bundle served over API |
| **2** Financial intelligence | company research, historical analysis, red flags, valuation workspace, merger model UI, Excel/PDF export | Workflow A end-to-end |
| **3** LBO + quantitative risk | `src/lbo`, `src/risk`, sensitivity tables, risk visuals, scenario mgmt | Workflows B & C end-to-end |
| **4** Multi-deal intelligence | `src/ranking`, target workspaces, comparison matrix, weighted scoring, portfolio dashboard | Workflow E end-to-end |
| **5** Post-merger integration | projects, milestones, synergy actuals, actual-vs-projected, attribution | Workflow D end-to-end |
| **6** AI research + reporting | provider-independent AI abstraction, RAG over filings, evidence-linked answers, report improvements | AI cites evidence, never invents figures |
| **7** Integration & deployment | E2E tests, financial audit, Docker, docs, final demo | all acceptance criteria |

Each phase leaves the application **runnable** and the test suite **green**.

---

## 13. Main implementation risks

| # | Risk | Mitigation |
|---|---|---|
| 1 | Breaking the verified engine while wrapping it | Engine is treated as frozen. New code lives in new packages. Full 300-test suite runs as a gate on every phase. |
| 2 | Monte Carlo × merger model performance (10k–100k runs) | Vectorize with NumPy; precompute fixed model structure; offer1k/10k/50k/100k tiers; cache by (model_version, seed, config hash). |
| 3 | Debt-schedule circularity (interest ↔ cash sweep ↔ repayment) | Reuse the builder's proven fixed-point pattern (`builder.py:247-279`, `_TOL=1e-9`, `_MAX_ITERS=200`); explicit convergence flag surfaced in API, never silently accepted. |
| 4 | Cross-deal metric compatibility (currency, period, availability) | Comparison matrix declares availability per cell; refuse to rank on incompatible metrics without normalization; explicit `currency` + `period` on every stored figure. |
| 5 | Postgres unavailable in target env | SQLAlchemy URL configurable; documented Docker path; SQLite allowed for local dev/tests only. |
| 6 | WeasyPrint/GTK on Windows | PATH documented in `DEPLOYMENT.md`; PDF tests skip cleanly when GTK absent rather than erroring. |
| 7 | AI hallucinating financial figures | AI layer is read-only over retrieved evidence; every claim must cite a source id; **no AI path may write to a model or return an unsourced number**. Enforced by tests. |
| 8 | Scope explosion across 5 modules | Vertical slices: complete each workflow end-to-end before starting the next; maintain `DEVELOPMENT_ROADMAP.md` + known-limitations list. |
