# M&A INTELLIGENCE OS

**Research. Value. Structure. Simulate. Integrate. Decide.**

An institutional-grade M&A, investment banking, private equity, and quantitative decision intelligence platform built on top of the deterministic `proforma` SEC EDGAR financial engine.

---

## Terminal Screenshots

### Executive M&A Terminal (`OVRV <GO>`)
![Executive M&A Terminal](docs/screenshots/overview.png)

### Merger Model & Pro Forma Engine (`MRGR <GO>`)
![Merger Model](docs/screenshots/merger.png)

### Valuation & Fairness Range (`VALN <GO>`)
![Valuation & Fairness Range](docs/screenshots/valuation.png)

### Private Equity LBO Simulator (`LBO <GO>`)
![LBO Simulator](docs/screenshots/lbo.png)

### Monte Carlo Risk & Sensitivity (`RISK <GO>`)
![Monte Carlo Risk](docs/screenshots/risk.png)

### Company Research & SEC Filings (`RSRCH <GO>`)
![Company Research](docs/screenshots/research.png)

### Multi-Deal Comparison & Ranking (`COMP <GO>`)
![Multi-Deal Comparison](docs/screenshots/comparison.png)

---

## Core Modules

1. **M&A Decision Intelligence & Financial Modelling**: SEC EDGAR / XBRL ingestion, extensible jurisdiction providers (`IndiaProvider` / `GenericProvider` stubs), 3-statement historicals, 14+ derived financial ratios, quality red-flag detection, DCF, Comparable Companies, Precedent Transactions, Reverse DCF, Valuation Football Field, editable Merger Model (all-cash, all-stock, debt-financed, hybrid), Pro Forma IS/BS/CF, Accretion/Dilution, and Evidence-Grounded AI Research Assistant.
2. **Quantitative Risk & Monte Carlo Engine**: Seeded, reproducible simulations (100–100,000 draws) across Normal, Uniform, Triangular, Lognormal, and PERT distributions with Cholesky Gaussian-copula correlations, VaR 95%, CVaR 95%, CDFs, Tornado Sensitivity, Correlation Heatmaps, Reverse Stress Testing, and Scenario Management.
3. **Post-Merger Integration (PMI) & Value Creation Tracker**: Departmental workstreams, milestones, budget burn, synergy realization (expected vs revised vs realized), CSV/Excel actuals import, plan-vs-actual variance, and value creation attribution.
4. **Private Equity LBO & Returns Simulator**: Entry S&U, multi-tranche capital structure (Revolver, Term Loans, Subordinated, Mezzanine with cash/PIK interest, mandatory amortization, cash sweep), fixed-point circularity debt schedule, IRR, MOIC, value attribution, management promote, and 2D sensitivity matrices.
5. **Multi-Deal Comparison & Target Ranking**: Side-by-side 18-metric comparison matrix, currency conflict detection, explicit missing-data handling, configurable weighted scoring, and CSV export.

---

## Quickstart

### 1. Backend & Deterministic Engine Tests
```bash
cd proforma-main
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]" fastapi uvicorn[standard] pydantic[email] sqlalchemy alembic psycopg[binary] python-jose[cryptography] passlib[bcrypt] python-multipart numpy scipy pandas

# Run offline verification suite
PROFORMA_OFFLINE=1 .venv/bin/python -m pytest -m "not live"
```

### 2. Run Backend API & Frontend SPA
```bash
# Terminal 1: Backend (from proforma-main/)
PROFORMA_OFFLINE=1 uvicorn backend.app.main:app --reload --port 8000

# Terminal 2: Frontend (from frontend/)
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Docker Compose (Full Stack)
```bash
cp .env.example .env
docker compose up --build
```
- Frontend: `http://localhost:8080`
- Backend API Docs: `http://localhost:8000/api/docs`

---

## Documentation Index
- [Architecture](proforma-main/docs/ARCHITECTURE.md)
- [Database Schema](proforma-main/docs/DATABASE_SCHEMA.md)
- [Financial Methodology](proforma-main/docs/FINANCIAL_METHODOLOGY.md)
- [API Documentation](proforma-main/docs/API_DOCUMENTATION.md)
- [Data Provenance](proforma-main/docs/DATA_PROVENANCE.md)
- [Assumptions](proforma-main/docs/ASSUMPTIONS.md)
- [Testing](proforma-main/docs/TESTING.md)
- [Deployment](proforma-main/docs/DEPLOYMENT.md)
- [Development Roadmap](proforma-main/docs/DEVELOPMENT_ROADMAP.md)
- [Changelog](proforma-main/docs/CHANGELOG.md)
