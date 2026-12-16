"""End-to-end platform workflow tests covering all 5 M&A Intelligence OS modules.

Uses the offline SQLite FastAPI TestClient pattern from ``tests/test_api.py``
and committed SEC fixtures (``PROFORMA_OFFLINE=1``).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("PROFORMA_OFFLINE", "1")

from backend.app import database as db_module  # noqa: E402
from backend.app import models  # noqa: E402,F401
from backend.app.database import Base  # noqa: E402
from backend.app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    engine = create_engine(
        f"sqlite:///{tmp_path}/workflows.db",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = TestingSession()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[db_module.get_db] = override_get_db
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.fixture()
def auth(client: TestClient) -> tuple[dict[str, str], str]:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": "analyst@example.com",
            "password": "strong-password-123",
            "full_name": "Analyst",
        },
    )
    assert r.status_code == 201
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()[0]["id"]
    return headers, ws


# ---------------------------------------------------------------------------
# Providers & Research
# ---------------------------------------------------------------------------
def test_providers_and_india_stub(client: TestClient, auth: tuple[dict[str, str], str]):
    headers, ws = auth
    provs = client.get("/api/v1/providers", headers=headers)
    assert provs.status_code == 200
    ids = {p["id"] for p in provs.json()}
    assert {"sec_edgar", "fixture", "india_mca_sebi", "generic"} <= ids

    # India provider stub must return 501 NotImplementedError, never fabricated data
    in_comp = client.post(
        f"/api/v1/workspaces/{ws}/companies",
        headers=headers,
        json={
            "ticker": "TCS",
            "name": "Tata Consultancy Services",
            "country": "IN",
            "provider": "india_mca_sebi",
        },
    )
    assert in_comp.status_code == 201
    cid = in_comp.json()["id"]
    ing = client.post(f"/api/v1/companies/{cid}/ingest", headers=headers)
    assert ing.status_code == 501


def test_sec_ingestion_statements_metrics_and_filings(
    client: TestClient, auth: tuple[dict[str, str], str]
):
    headers, ws = auth
    c = client.post(
        f"/api/v1/workspaces/{ws}/companies",
        headers=headers,
        json={"ticker": "SNPS", "name": "Synopsys Inc", "country": "US", "provider": "sec_edgar"},
    ).json()
    ing = client.post(f"/api/v1/companies/{c['id']}/ingest", headers=headers)
    assert ing.status_code == 200, ing.text
    body = ing.json()
    assert body["facts_ingested"] > 50
    assert body["metrics_computed"] > 10
    assert body["filings_ingested"] >= 1

    stmts = client.get(f"/api/v1/companies/{c['id']}/statements", headers=headers).json()
    assert len(stmts["periods"]) >= 3
    assert "revenue" in stmts["statements"]["income_statement"]

    filings = client.get(f"/api/v1/companies/{c['id']}/filings", headers=headers).json()
    assert len(filings) >= 1


# ---------------------------------------------------------------------------
# Workflow A: Valuation (Comps, Reverse DCF, Football Field) & Editable Merger
# ---------------------------------------------------------------------------
def test_valuation_comps_reverse_dcf_and_editable_merger(
    client: TestClient, auth: tuple[dict[str, str], str]
):
    headers, ws = auth
    deal = client.post(
        "/api/v1/deals",
        headers=headers,
        json={
            "workspace_id": ws,
            "name": "Hypothetical Tech Buyout",
            "mode": "hypothetical",
            "acquirer_ticker": "ACQ",
            "target_ticker": "TGT",
            "currency": "USD",
        },
    ).json()
    did = deal["id"]

    # Comps
    comps = client.post(
        f"/api/v1/valuation/comps?deal_id={did}",
        headers=headers,
        json={
            "target_revenue_ltm": 2_000_000_000,
            "target_ebitda_ltm": 600_000_000,
            "target_net_income_ltm": 400_000_000,
            "target_net_debt": 200_000_000,
            "target_shares_diluted": 100_000_000,
            "peers": [
                {
                    "ticker": "P1",
                    "share_price": 50.0,
                    "shares_diluted": 100_000_000,
                    "total_debt": 500_000_000,
                    "cash": 200_000_000,
                    "revenue_ltm": 1_500_000_000,
                    "ebitda_ltm": 450_000_000,
                    "net_income_ltm": 300_000_000,
                }
            ],
        },
    )
    assert comps.status_code == 200, comps.text
    assert comps.json()["outputs"]["implied_prices"]["ev_ebitda_median"] > 0

    # Reverse DCF
    rdcf = client.post(
        f"/api/v1/valuation/reverse-dcf?deal_id={did}",
        headers=headers,
        json={
            "target_share_price": 120.0,
            "base_revenue": 2_000_000_000,
            "ebit_margin": 0.28,
            "wacc": 0.095,
            "terminal_growth": 0.025,
            "net_debt": 200_000_000,
            "shares_diluted": 100_000_000,
            "annual_synergies_pretax": 150_000_000,
        },
    )
    assert rdcf.status_code == 200, rdcf.text
    assert rdcf.json()["outputs"]["bracketed"] is True
    assert rdcf.json()["outputs"]["synergy_adjusted_price"] > 120.0

    # Football field now populates for hypothetical deal from persisted runs
    ff = client.post(f"/api/v1/valuation/football-field?deal_id={did}", headers=headers)
    assert ff.status_code == 200
    assert len(ff.json()["ranges"]) >= 2

    # Editable merger model run
    merger = client.post(
        f"/api/v1/deals/{did}/merger/run",
        headers=headers,
        json={
            "cash_per_share": 80.0,
            "exchange_ratio": 0.25,
            "reference_acquirer_price": 160.0,
            "premium_reference_price": 100.0,
            "target_shares": 100_000_000,
            "new_debt": 6_080_000_000,
            "new_debt_rate": 0.055,
            "cash_on_hand_used": 2_000_000_000,
            "synergy_run_rate": 250_000_000,
        },
    )
    assert merger.status_code == 200, merger.text
    m_res = merger.json()["result"]
    assert m_res["invariants"]["sources_equal_uses"] is True
    assert m_res["invariants"]["ppa_ties"] is True
    assert m_res["invariants"]["pro_forma_bs_balances"] is True
    assert len(m_res["pro_forma_cf"]["free_cash_flow"]) > 0


# ---------------------------------------------------------------------------
# Workflow B: Risk (Heatmap, Reverse Stress, Scenarios, Delete)
# ---------------------------------------------------------------------------
def test_risk_heatmap_reverse_stress_and_scenarios(
    client: TestClient, auth: tuple[dict[str, str], str]
):
    headers, ws = auth
    did = client.post(
        "/api/v1/deals",
        headers=headers,
        json={"workspace_id": ws, "name": "Risk Deal", "mode": "hypothetical"},
    ).json()["id"]

    sim = client.post(
        "/api/v1/risk/simulations",
        headers=headers,
        json={
            "deal_id": did,
            "name": "Correlated MC",
            "random_seed": 42,
            "n_simulations": 500,
            "model_kind": "merger",
            "distributions": [
                {
                    "variable": "synergies",
                    "dist": "triangular",
                    "params": {"low": 1e8, "mode": 2e8, "high": 4e8},
                },
                {
                    "variable": "incremental_interest",
                    "dist": "normal",
                    "params": {"mu": 3e8, "sigma": 5e7},
                },
            ],
            "correlation": {"synergies": {"incremental_interest": 0.3}},
            "base_inputs": {
                "acquirer_net_income": 1_500_000_000,
                "target_net_income": 400_000_000,
                "acquirer_shares": 150_000_000,
                "new_shares_issued": 20_000_000,
                "tax_rate": 0.24,
            },
        },
    ).json()
    run = client.post(f"/api/v1/risk/simulations/{sim['id']}/run", headers=headers)
    assert run.status_code == 200

    hm = client.get(f"/api/v1/risk/simulations/{sim['id']}/heatmap", headers=headers)
    assert hm.status_code == 200
    assert hm.json()["variables"] == ["synergies", "incremental_interest"]
    assert abs(hm.json()["realized_matrix"][0][1] - 0.3) < 0.15

    rs = client.post(
        "/api/v1/risk/reverse-stress",
        headers=headers,
        json={
            "deal_id": did,
            "model_kind": "merger",
            "variable": "synergies",
            "target_metric": "accretion_dilution",
            "threshold": 0.0,
            "low": 0.0,
            "high": 2_000_000_000,
            "base_inputs": {
                "acquirer_net_income": 1_500_000_000,
                "target_net_income": 100_000_000,
                "acquirer_shares": 150_000_000,
                "new_shares_issued": 30_000_000,
                "tax_rate": 0.24,
                "incremental_interest": 500_000_000,
            },
        },
    )
    assert rs.status_code == 200
    assert rs.json()["bracketed"] is True

    # Scenario CRUD + duplicate + compare
    s1 = client.post(
        "/api/v1/risk/scenarios",
        headers=headers,
        json={
            "deal_id": did,
            "name": "Base Case",
            "config": {"seed": 42},
            "results": {"p_pos": 0.6},
        },
    ).json()
    s2 = client.post(f"/api/v1/risk/scenarios/{s1['id']}/duplicate", headers=headers).json()
    cmp_res = client.post(
        "/api/v1/risk/scenarios/compare",
        headers=headers,
        json={"deal_id": did, "scenario_ids": [s1["id"], s2["id"]]},
    )
    assert cmp_res.status_code == 200
    assert len(cmp_res.json()["scenarios"]) == 2
    assert (
        client.delete(f"/api/v1/risk/simulations/{sim['id']}", headers=headers).status_code == 204
    )


# ---------------------------------------------------------------------------
# Workflow C, D, E, AI & Reports
# ---------------------------------------------------------------------------
def test_lbo_sensitivities_pmi_import_comparison_ai_and_reports(
    client: TestClient, auth: tuple[dict[str, str], str]
):
    headers, ws = auth
    did = client.post(
        "/api/v1/deals",
        headers=headers,
        json={
            "workspace_id": ws,
            "name": "Platform LBO",
            "mode": "hypothetical",
            "acquirer_ticker": "PE",
            "target_ticker": "TGT",
        },
    ).json()["id"]

    # LBO sensitivities
    lbo_payload = {
        "entry_ev": 1_000_000_000,
        "entry_ebitda": 100_000_000,
        "tranches": [
            {
                "name": "TLA",
                "principal": 500_000_000,
                "interest_rate": 0.07,
                "seniority": 0,
                "amort_pct": 0.05,
                "cash_sweep_pct": 0.5,
            }
        ],
        "n_years": 5,
        "base_revenue": 500_000_000,
        "revenue_growth": [0.06] * 5,
        "ebitda_margin": [0.22] * 5,
        "da_pct_revenue": [0.04] * 5,
        "capex_pct_revenue": [0.04] * 5,
        "nwc_pct_revenue": [0.01] * 5,
        "exit_year": 5,
        "exit_multiple": 10.0,
        "entry_multiples": [9.0, 10.0],
        "exit_multiples": [9.0, 10.0, 11.0],
        "mgmt_promote_pct": 0.15,
    }
    assert (
        client.post(f"/api/v1/lbo/run?deal_id={did}", headers=headers, json=lbo_payload).status_code
        == 200
    )
    sens = client.post(
        f"/api/v1/lbo/sensitivities?deal_id={did}", headers=headers, json=lbo_payload
    )
    assert sens.status_code == 200
    assert len(sens.json()["irr_grid"]) == 2
    assert len(sens.json()["holding_period_sensitivity"]) == 5

    # PMI CSV import & attribution
    csv_bytes = b"metric,period_end,value,period_type,currency,source_ref\nrevenue,2026-12-31,540000000,year,USD,FY26_actuals\n"
    imp = client.post(
        f"/api/v1/integration/actuals/import?deal_id={did}",
        headers=headers,
        files={"file": ("actuals.csv", csv_bytes, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["created"] == 1

    attr = client.get(f"/api/v1/integration/{did}/attribution", headers=headers)
    assert attr.status_code == 200
    assert "components" in attr.json()

    # Comparison matrix & CSV export
    mat = client.get(f"/api/v1/comparison/matrix?workspace_id={ws}", headers=headers)
    assert mat.status_code == 200
    assert len(mat.json()["metric_definitions"]) == 18
    exp = client.get(f"/api/v1/comparison/export?workspace_id={ws}", headers=headers)
    assert exp.status_code == 200
    assert "Enterprise Value" in exp.text

    # AI Research Assistant (grounded in LBO model run)
    ai = client.post(
        "/api/v1/ai/query",
        headers=headers,
        json={"deal_id": did, "question": "What is the expected IRR and MOIC?"},
    )
    assert ai.status_code == 200
    assert ai.json()["value_kind"] == "ai_commentary"
    assert len(ai.json()["citations"]) >= 1

    # Hypothetical Excel report generation
    rep = client.post("/api/v1/reports", headers=headers, json={"deal_id": did, "kind": "excel"})
    assert rep.status_code == 201, rep.text
    dl = client.get(f"/api/v1/reports/{rep.json()['id']}/download", headers=headers)
    assert dl.status_code == 200
    assert len(dl.content) > 1000
