# Testing & Verification

## Running the Test Suite
```bash
cd proforma-main
PROFORMA_OFFLINE=1 python -m pytest -m "not live"
```

On Windows, WeasyPrint requires GTK DLLs (`C:\msys64\mingw64\bin`) on `PATH`:
```powershell
$env:PROFORMA_OFFLINE = "1"
$env:PATH = "C:\msys64\mingw64\bin;" + $env:PATH
python -m pytest -m "not live"
```

## Coverage & Linting
```bash
ruff check src tests backend
ruff format --check src tests backend
pytest -m "not live" --cov=src --cov-fail-under=90
```

## Frontend Build & Lint
```bash
cd frontend
npm run build
npm run lint
```

## Test Categories
- **Financial Engine & Invariants**: `test_deal_engine.py`, `test_combine_engine.py`, `test_valuation_dcf.py`, `test_comps_engine.py`, `test_lbo_engine.py`, `test_ranking_engine.py`, `test_invariants.py`, `test_tieout.py`.
- **Differential & Report Verification**: `test_workbook_writer.py`, `test_recalc_cache.py`, `test_report_render.py`, `test_report_lint.py`, `test_fairness_engine.py`.
- **Benchmark Regressions**: `test_flagship.py` (Synopsys/ANSYS), `test_flagship_csco_splk.py` (Cisco/Splunk).
- **Monte Carlo & API Workflows**: `test_monte_carlo.py`, `test_api.py`, `test_platform_workflows.py`.
