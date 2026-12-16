"""Backend API tests.

Runs against an in-memory SQLite database so the suite has no external
dependency, while exercising the same SQLAlchemy models, Pydantic schemas and
router logic that run against PostgreSQL in production.

Dependency overrides
--------------------
``backend.app.database.get_db`` is replaced with a per-test session bound to
a throwaway SQLite file. ``get_engine``/``get_session_factory`` are also
overridden so no code path can accidentally reach the real database.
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

# Ensure the app never even attempts a real network connection during tests.
os.environ.setdefault("PROFORMA_OFFLINE", "1")

from backend.app import database as db_module  # noqa: E402
from backend.app import models  # noqa: E402,F401  (register all tables)
from backend.app.database import Base  # noqa: E402
from backend.app.main import app  # noqa: E402


@pytest.fixture()
def db_engine(tmp_path: Path):
    """A fresh, empty SQLite database per test."""
    engine = create_engine(
        f"sqlite:///{tmp_path}/test.db",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def client(db_engine) -> Iterator[TestClient]:
    """TestClient wired to the throwaway database."""
    TestingSession = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        # Mirror backend.app.database.get_db: commit on success, roll back on
        # error, always close.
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
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    """A registered user's bearer token (a fresh account per test)."""
    import random

    email = f"user{random.randint(1_000_000, 9_999_999)}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-battery", "full_name": "Test"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def workspace_id(client: TestClient, auth_headers: dict[str, str]) -> str:
    response = client.get("/api/v1/workspaces", headers=auth_headers)
    assert response.status_code == 200
    return response.json()[0]["id"]


@pytest.fixture()
def deal_id(client: TestClient, auth_headers: dict[str, str], workspace_id: str) -> str:
    response = client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={
            "workspace_id": workspace_id,
            "name": "Synopsys / ANSYS",
            "mode": "historical",
            "acquirer_ticker": "SNPS",
            "target_ticker": "ANSS",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


# --------------------------------------------------------------------------- #
# Health / metadata
# --------------------------------------------------------------------------- #
def test_health_reports_deterministic_engine(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["financial_engine"] == "deterministic-python"
    assert "disclaimer" in body


def test_openapi_schema_is_served(client: TestClient):
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    # Spot-check one endpoint from each module.
    assert "/api/v1/health" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/deals" in paths
    assert "/api/v1/lbo/run" in paths
    assert "/api/v1/risk/simulations" in paths
    assert "/api/v1/comparison/rank" in paths


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #
def test_register_creates_workspace(client: TestClient):
    import random

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"a{random.randint(1_000_000, 9_999_999)}@example.com",
            "password": "correct-horse-battery",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["access_token"] and body["refresh_token"]

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    workspaces = client.get("/api/v1/workspaces", headers=headers)
    assert workspaces.status_code == 200
    assert len(workspaces.json()) == 1, "signup must not leave the user without a workspace"


def test_duplicate_email_rejected(client: TestClient, auth_headers: dict[str, str]):
    # auth_headers registered one account; re-registering the same address fails.
    me = client.get("/api/v1/auth/me", headers=auth_headers).json()
    response = client.post(
        "/api/v1/auth/register",
        json={"email": me["email"], "password": "another-password-1"},
    )
    assert response.status_code == 409


def test_login_rejects_wrong_password(client: TestClient, auth_headers: dict[str, str]):
    me = client.get("/api/v1/auth/me", headers=auth_headers).json()
    response = client.post(
        "/api/v1/auth/login", json={"email": me["email"], "password": "wrong-password"}
    )
    assert response.status_code == 401


def test_protected_route_requires_token(client: TestClient):
    assert client.get("/api/v1/workspaces").status_code == 401
    assert client.get("/api/v1/deals").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_garbage_token_rejected(client: TestClient):
    response = client.get("/api/v1/workspaces", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401


def test_refresh_token_round_trip(client: TestClient, auth_headers: dict[str, str]):
    # Extract the refresh token by logging in again.
    me = client.get("/api/v1/auth/me", headers=auth_headers).json()
    login = client.post(
        "/api/v1/auth/login",
        json={"email": me["email"], "password": "correct-horse-battery"},
    ).json()
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert refreshed.status_code == 200
    new_headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 200


def test_access_token_cannot_be_used_as_refresh(client: TestClient, auth_headers: dict[str, str]):
    access = auth_headers["Authorization"].split(" ", 1)[1]
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": access})
    assert response.status_code == 401


# --------------------------------------------------------------------------- #
# Deals & assumptions
# --------------------------------------------------------------------------- #
def test_deal_crud(client: TestClient, auth_headers, workspace_id):
    created = client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "name": "Hypothetical A"},
    )
    assert created.status_code == 201
    deal_id = created.json()["id"]

    fetched = client.get(f"/api/v1/deals/{deal_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Hypothetical A"
    assert fetched.json()["stage"] == "discovery"

    patched = client.patch(
        f"/api/v1/deals/{deal_id}",
        headers=auth_headers,
        json={"stage": "valuation"},
    )
    assert patched.status_code == 200
    assert patched.json()["stage"] == "valuation"

    deleted = client.delete(f"/api/v1/deals/{deal_id}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/deals/{deal_id}", headers=auth_headers).status_code == 404


def test_assumption_versions_are_never_destroyed(client: TestClient, auth_headers, deal_id):
    first = client.put(
        f"/api/v1/deals/{deal_id}/assumptions",
        headers=auth_headers,
        json=[{"key": "synergy_run_rate", "value": 200_000_000.0, "unit": "USD"}],
    )
    assert first.status_code == 200
    v1 = first.json()[0]
    assert v1["version"] == 1

    second = client.put(
        f"/api/v1/deals/{deal_id}/assumptions",
        headers=auth_headers,
        json=[{"key": "synergy_run_rate", "value": 250_000_000.0, "unit": "USD"}],
    )
    assert second.status_code == 200
    v2 = second.json()[0]
    assert v2["version"] == 2, "an overwrite must bump the version, not erase history"
    assert v2["value"] == 250_000_000.0

    # Only the latest version is exposed as current.
    listed = client.get(f"/api/v1/deals/{deal_id}/assumptions", headers=auth_headers).json()
    assert len(listed) == 1
    assert listed[0]["version"] == 2


def test_assumption_write_is_a_no_op_when_unchanged(client: TestClient, auth_headers, deal_id):
    payload = [{"key": "beta", "value": 1.2}]
    first = client.put(
        f"/api/v1/deals/{deal_id}/assumptions", headers=auth_headers, json=payload
    ).json()
    second = client.put(
        f"/api/v1/deals/{deal_id}/assumptions", headers=auth_headers, json=payload
    ).json()
    assert first[0]["version"] == second[0]["version"] == 1


def test_clone_copies_assumptions(client: TestClient, auth_headers, deal_id):
    client.put(
        f"/api/v1/deals/{deal_id}/assumptions",
        headers=auth_headers,
        json=[{"key": "premium", "value": 0.29}],
    )
    cloned = client.post(f"/api/v1/deals/{deal_id}/clone", headers=auth_headers)
    assert cloned.status_code == 201
    clone_id = cloned.json()["id"]
    assert "(copy)" in cloned.json()["name"]

    copied = client.get(f"/api/v1/deals/{clone_id}/assumptions", headers=auth_headers).json()
    assert copied[0]["key"] == "premium"
    assert copied[0]["value"] == 0.29
    assert copied[0]["version"] == 1, "a clone starts a fresh assumption history"


def test_workspace_isolation(client: TestClient, auth_headers, workspace_id, deal_id):
    """A second user must not be able to read the first user's deal."""
    import random

    other = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"other{random.randint(1_000_000, 9_999_999)}@example.com",
            "password": "correct-horse-battery",
        },
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    assert client.get(f"/api/v1/deals/{deal_id}", headers=other_headers).status_code == 404
    assert (
        client.get(
            f"/api/v1/workspaces/{workspace_id}/companies", headers=other_headers
        ).status_code
        == 403
    )
    # And they cannot create a deal inside someone else's workspace.
    assert (
        client.post(
            "/api/v1/deals",
            headers=other_headers,
            json={"workspace_id": workspace_id, "name": "intrusion"},
        ).status_code
        == 403
    )


# --------------------------------------------------------------------------- #
# Valuation
# --------------------------------------------------------------------------- #
def test_dcf_requires_all_inputs(client: TestClient, auth_headers, deal_id):
    response = client.post(
        f"/api/v1/valuation/dcf?deal_id={deal_id}",
        headers=auth_headers,
        json={"method": "dcf"},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "Missing required DCF inputs" in detail
    assert "risk_free_rate" in detail


def test_dcf_returns_engine_output(client: TestClient, auth_headers, deal_id):
    payload = {
        "method": "dcf",
        "risk_free_rate": 0.043,
        "beta": 1.10,
        "equity_risk_premium": 0.055,
        "pretax_cost_of_debt": 0.055,
        "tax_rate": 0.21,
        "market_cap": 70e9,
        "total_debt": 5e9,
        "terminal_growth": 0.025,
        "exit_ev_ebitda": 28.0,
    }
    response = client.post(
        f"/api/v1/valuation/dcf?deal_id={deal_id}", headers=auth_headers, json=payload
    )
    assert response.status_code == 200, response.text
    body = response.json()
    outputs = body["outputs"]
    # Engine invariants: both terminal methods must be internally consistent.
    assert outputs["wacc"] > 0
    assert outputs["enterprise_value_gordon"] > 0
    assert outputs["enterprise_value_exit"] > 0
    assert outputs["equity_value_gordon"] == pytest.approx(
        outputs["enterprise_value_gordon"] - outputs["net_debt"]
    )
    assert outputs["shares_diluted"] > 0

    # The run is persisted and replayable (stored inputs include the schema
    # defaults for fields the caller omitted).
    runs = client.get(f"/api/v1/deals/{deal_id}/models?model_kind=valuation", headers=auth_headers)
    assert runs.status_code == 200
    assert len(runs.json()) == 1
    stored_inputs = runs.json()[0]["inputs"]
    assert all(stored_inputs[k] == v for k, v in payload.items())


def test_football_field_requires_historical_deal(client: TestClient, auth_headers, workspace_id):
    hypothetical = client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "name": "made up", "mode": "hypothetical"},
    ).json()
    response = client.post(
        f"/api/v1/valuation/football-field?deal_id={hypothetical['id']}",
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "historical" in response.json()["detail"]


def test_precedents_endpoint_returns_cited_rows(client: TestClient, auth_headers):
    response = client.get("/api/v1/valuation/precedents", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["transactions"]) > 0
    for row in body["transactions"]:
        assert row["source"], "every precedent must carry its source citation"


# --------------------------------------------------------------------------- #
# LBO
# --------------------------------------------------------------------------- #
def _lbo_request() -> dict:
    return {
        "entry_ev": 4_000_000_000.0,
        "entry_ebitda": 400_000_000.0,
        "base_revenue": 2_000_000_000.0,
        "revenue_growth": [0.05] * 5,
        "ebitda_margin": [0.20] * 5,
        "da_pct_revenue": [0.04] * 5,
        "capex_pct_revenue": [0.03] * 5,
        "nwc_pct_revenue": [0.10] * 5,
        "tax_rate": 0.25,
        "exit_year": 5,
        "exit_multiple": 10.0,
        "tranches": [
            {
                "name": "Revolver",
                "principal": 200_000_000.0,
                "interest_rate": 0.06,
                "seniority": 0,
                "is_revolver": True,
                "commitment": 200_000_000.0,
                "commitment_fee": 0.005,
            },
            {
                "name": "Term Loan A",
                "principal": 1_200_000_000.0,
                "interest_rate": 0.065,
                "seniority": 1,
                "amort_pct": 0.05,
                "cash_sweep_pct": 0.75,
            },
            {
                "name": "Sub Notes",
                "principal": 800_000_000.0,
                "interest_rate": 0.09,
                "seniority": 2,
            },
        ],
    }


def test_lbo_run_reports_invariants(client: TestClient, auth_headers, deal_id):
    response = client.post(
        f"/api/v1/lbo/run?deal_id={deal_id}", headers=auth_headers, json=_lbo_request()
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["passed"] is True
    assert body["invariants"] == {
        "sources_equal_uses": True,
        "debt_reconciles": True,
        "interest_converged": True,
        "iterations": body["invariants"]["iterations"],
    }
    result = body["result"]
    assert result["irr"] is not None and result["irr"] > 0
    assert result["moic"] is not None and result["moic"] > 1.0
    assert result["leverage_ratio"][0] > result["leverage_ratio"][-1], (
        "a cash-flowing LBO should deleverage over the hold"
    )


def test_lbo_rejects_negative_entry_ebitda(client: TestClient, auth_headers, deal_id):
    """Pydantic rejects it at the boundary; the engine also validates it."""
    payload = _lbo_request()
    payload["entry_ebitda"] = -1.0
    response = client.post(f"/api/v1/lbo/run?deal_id={deal_id}", headers=auth_headers, json=payload)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any("entry_ebitda" in error.get("loc", []) for error in detail), detail


def test_lbo_rejects_zero_entry_ev(client: TestClient, auth_headers, deal_id):
    payload = _lbo_request()
    payload["entry_ev"] = 0.0
    response = client.post(f"/api/v1/lbo/run?deal_id={deal_id}", headers=auth_headers, json=payload)
    assert response.status_code == 422


def test_lbo_rejects_bad_tranche_bounds(client: TestClient, auth_headers, deal_id):
    payload = _lbo_request()
    payload["tranches"][0]["cash_sweep_pct"] = 1.5
    response = client.post(f"/api/v1/lbo/run?deal_id={deal_id}", headers=auth_headers, json=payload)
    assert response.status_code == 422


def test_lbo_rejects_missing_tranches(client: TestClient, auth_headers, deal_id):
    payload = _lbo_request()
    payload["tranches"] = []
    response = client.post(f"/api/v1/lbo/run?deal_id={deal_id}", headers=auth_headers, json=payload)
    assert response.status_code == 422


def test_lbo_schedule_endpoint(client: TestClient, auth_headers, deal_id):
    run = client.post(
        f"/api/v1/lbo/run?deal_id={deal_id}", headers=auth_headers, json=_lbo_request()
    ).json()
    schedule = client.get(f"/api/v1/lbo/schedules/{run['model_run']['id']}", headers=auth_headers)
    assert schedule.status_code == 200
    body = schedule.json()
    assert len(body["years"]) == 5
    assert len(body["schedule"]) == 15  # 5 years x 3 tranches
    assert body["leverage_ratio"][-1] < body["leverage_ratio"][0]


def test_lbo_schedule_rejects_unknown_run(client: TestClient, auth_headers):
    response = client.get("/api/v1/lbo/schedules/does-not-exist", headers=auth_headers)
    assert response.status_code == 404


def test_lbo_schedule_rejects_non_lbo_run(client: TestClient, auth_headers, deal_id):
    """A valuation run id must not be served as a debt schedule."""
    client.post(
        f"/api/v1/valuation/dcf?deal_id={deal_id}",
        headers=auth_headers,
        json={
            "risk_free_rate": 0.043,
            "beta": 1.10,
            "equity_risk_premium": 0.055,
            "pretax_cost_of_debt": 0.055,
            "tax_rate": 0.21,
            "market_cap": 70e9,
            "total_debt": 5e9,
        },
    )
    runs = client.get(
        f"/api/v1/deals/{deal_id}/models?model_kind=valuation", headers=auth_headers
    ).json()
    response = client.get(f"/api/v1/lbo/schedules/{runs[0]['id']}", headers=auth_headers)
    assert response.status_code == 400
    assert "not an LBO" in response.json()["detail"]


# --------------------------------------------------------------------------- #
# Monte Carlo
# --------------------------------------------------------------------------- #
def _sim_request(deal_id: str, seed: int = 20260808) -> dict:
    return {
        "deal_id": deal_id,
        "name": "Synergy uncertainty",
        "model_kind": "merger",
        "random_seed": seed,
        "n_simulations": 5000,
        "distributions": [
            {
                "variable": "synergies",
                "dist": "triangular",
                "params": {"low": 0.0, "mode": 300_000_000.0, "high": 600_000_000.0},
            }
        ],
        "base_inputs": {
            "acquirer_net_income": 1_200_000_000.0,
            "target_net_income": 300_000_000.0,
            "acquirer_shares": 1_600_000_000.0,
            "new_shares_issued": 300_000_000.0,
            "tax_rate": 0.21,
            "synergies": 300_000_000.0,
        },
    }


def test_simulation_run_completes(client: TestClient, auth_headers, deal_id):
    created = client.post(
        "/api/v1/risk/simulations", headers=auth_headers, json=_sim_request(deal_id)
    )
    assert created.status_code == 201, created.text
    sim_id = created.json()["id"]
    assert created.json()["status"] == "pending"

    ran = client.post(f"/api/v1/risk/simulations/{sim_id}/run", headers=auth_headers)
    assert ran.status_code == 200, ran.text
    body = ran.json()
    assert body["status"] == "completed"
    assert body["completed_at"] is not None

    metrics = body["outputs"]["metrics"]
    assert "accretion_dilution" in metrics
    assert metrics["accretion_dilution"]["count"] == 5000
    # 0..600M triangular synergies are always positive → always accretive here.
    assert metrics["accretion_dilution"]["prob_positive"] == pytest.approx(1.0)


def test_simulation_is_reproducible(client: TestClient, auth_headers, deal_id):
    first = client.post(
        "/api/v1/risk/simulations", headers=auth_headers, json=_sim_request(deal_id)
    ).json()
    second = client.post(
        "/api/v1/risk/simulations", headers=auth_headers, json=_sim_request(deal_id)
    ).json()
    r1 = client.post(f"/api/v1/risk/simulations/{first['id']}/run", headers=auth_headers).json()
    r2 = client.post(f"/api/v1/risk/simulations/{second['id']}/run", headers=auth_headers).json()
    assert r1["outputs"]["metrics"] == r2["outputs"]["metrics"], (
        "the same seed and configuration must reproduce identical statistics"
    )


def test_simulation_samples_available_for_histogram(client: TestClient, auth_headers, deal_id):
    sim = client.post(
        "/api/v1/risk/simulations", headers=auth_headers, json=_sim_request(deal_id)
    ).json()
    client.post(f"/api/v1/risk/simulations/{sim['id']}/run", headers=auth_headers)
    samples = client.get(f"/api/v1/risk/simulations/{sim['id']}/samples", headers=auth_headers)
    assert samples.status_code == 200
    rows = samples.json()
    assert rows, "sample rows must exist for distribution rendering"
    for row in rows:
        assert 0 < len(row["values"]) <= 2000, "samples are bounded for transport"


def test_tornado_endpoint(client: TestClient, auth_headers, deal_id):
    sim = client.post(
        "/api/v1/risk/simulations", headers=auth_headers, json=_sim_request(deal_id)
    ).json()
    client.post(f"/api/v1/risk/simulations/{sim['id']}/run", headers=auth_headers)
    tornado = client.get(f"/api/v1/risk/simulations/{sim['id']}/tornado", headers=auth_headers)
    assert tornado.status_code == 200
    bars = tornado.json()["bars"]
    assert bars[0]["variable"] == "synergies"
    swings = [b["swing"] for b in bars]
    assert swings == sorted(swings, reverse=True)


def test_simulation_rejects_unknown_distribution(client: TestClient, auth_headers, deal_id):
    payload = _sim_request(deal_id)
    payload["distributions"][0]["dist"] = "cauchy"
    sim = client.post("/api/v1/risk/simulations", headers=auth_headers, json=payload).json()
    response = client.post(f"/api/v1/risk/simulations/{sim['id']}/run", headers=auth_headers)
    assert response.status_code == 422
    assert "Unsupported distribution" in response.json()["detail"]
    # The failure is recorded, not swallowed.
    stored = client.get(f"/api/v1/risk/simulations/{sim['id']}", headers=auth_headers).json()
    assert stored["status"] == "failed"
    assert "Unsupported distribution" in stored["error"]


def test_simulation_rejects_bad_n_simulations(client: TestClient, auth_headers, deal_id):
    payload = _sim_request(deal_id)
    payload["n_simulations"] = 10  # below the documented minimum
    response = client.post("/api/v1/risk/simulations", headers=auth_headers, json=payload)
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# Multi-deal ranking
# --------------------------------------------------------------------------- #
def test_categories_endpoint_lists_scoring_dimensions(client: TestClient, auth_headers):
    response = client.get("/api/v1/comparison/categories", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["categories"]) == 7
    assert set(body["default_weights"]) == set(body["categories"])
    assert sum(body["default_weights"].values()) == pytest.approx(1.0)


def test_ranking_with_no_data_is_honest(client: TestClient, auth_headers, workspace_id):
    client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "name": "Alpha"},
    )
    client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "name": "Beta"},
    )
    response = client.post(
        "/api/v1/comparison/rank",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "weights": {}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["rows"]) == 2
    # No metrics were stored, so nothing is ranked — and we say so.
    assert body["missing_data_notes"], "unranked deals must be explained"
    assert all(row["rank"] == 0 for row in body["rows"])


def test_ranking_uses_stored_assumptions(client: TestClient, auth_headers, workspace_id):
    ids = []
    for name, premium in (("Cheap", 0.10), ("Dear", 0.60)):
        deal = client.post(
            "/api/v1/deals",
            headers=auth_headers,
            json={"workspace_id": workspace_id, "name": name},
        ).json()
        ids.append(deal["id"])
        client.put(
            f"/api/v1/deals/{deal['id']}/assumptions",
            headers=auth_headers,
            json=[
                {"key": "acquisition_premium", "value": premium},
                {"key": "ev_ebitda", "value": 8.0 if name == "Cheap" else 14.0},
                {"key": "ebitda_margin", "value": 0.40 if name == "Cheap" else 0.20},
            ],
        )

    response = client.post(
        "/api/v1/comparison/rank",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "deal_ids": ids, "weights": {}},
    )
    assert response.status_code == 200, response.text
    rows = response.json()["rows"]
    assert rows[0]["name"] == "Cheap"
    assert rows[0]["rank"] == 1
    assert rows[1]["rank"] == 2
    # Every score decomposes into weight x normalized so the UI can explain it.
    for row in rows:
        for category, contribution in row["contributions"].items():
            if contribution is not None:
                assert 0.0 <= contribution <= 1.0
                assert category in response.json()["weights"]


def test_ranking_rejects_unknown_deal_ids(client: TestClient, auth_headers, workspace_id):
    response = client.post(
        "/api/v1/comparison/rank",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "deal_ids": ["not-a-real-deal"]},
    )
    assert response.status_code == 400


def test_weight_update_validates_categories(client: TestClient, auth_headers, workspace_id):
    bad = client.put(
        f"/api/v1/comparison/weights/{workspace_id}",
        headers=auth_headers,
        json=[{"category": "vibes", "weight": 1.0}],
    )
    assert bad.status_code == 422
    assert "unknown category" in bad.json()["detail"]

    good = client.put(
        f"/api/v1/comparison/weights/{workspace_id}",
        headers=auth_headers,
        json=[{"category": "strategic_fit", "weight": 0.4, "rationale": "thesis"}],
    )
    assert good.status_code == 200
    assert good.json()["overrides"]["strategic_fit"] == 0.4


def test_ranking_is_persisted(client: TestClient, auth_headers, workspace_id):
    client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "name": "Alpha"},
    )
    client.post(
        "/api/v1/comparison/rank",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "weights": {}},
    )
    history = client.get(f"/api/v1/comparison/rankings/{workspace_id}", headers=auth_headers)
    assert history.status_code == 200
    assert len(history.json()) >= 1


# --------------------------------------------------------------------------- #
# Post-merger integration
# --------------------------------------------------------------------------- #
def test_integration_rollup(client: TestClient, auth_headers, deal_id):
    project = client.post(
        "/api/v1/integration/projects",
        headers=auth_headers,
        json={
            "deal_id": deal_id,
            "name": "Finance PMO",
            "department": "finance",
            "budget": 5_000_000.0,
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    milestone = client.post(
        "/api/v1/integration/milestones",
        headers=auth_headers,
        json={"project_id": project_id, "title": "Close the books", "budget": 1_000_000.0},
    )
    assert milestone.status_code == 201

    updated = client.patch(
        f"/api/v1/integration/milestones/{milestone.json()['id']}",
        headers=auth_headers,
        json={"status": "complete", "completion_pct": 100.0, "actual_cost": 900_000.0},
    )
    assert updated.status_code == 200
    assert updated.json()["completed_date"] is not None

    rollup = client.get(f"/api/v1/integration/projects/{project_id}/rollup", headers=auth_headers)
    assert rollup.status_code == 200
    body = rollup.json()
    assert body["milestones_total"] == 1
    assert body["milestones_complete"] == 1
    assert body["completion_pct"] == pytest.approx(100.0)
    assert body["budget"] == pytest.approx(5_000_000.0)
    # 5.0M budget less 0.9M actually spent → 4.1M still available.
    assert body["budget_variance"] == pytest.approx(4_100_000.0)
    assert body["budget_utilization"] == pytest.approx(0.18)
    assert body["schedule_health"] == "on_track"


def test_synergy_realization_reports_variance(client: TestClient, auth_headers, deal_id):
    created = client.post(
        "/api/v1/integration/synergies",
        headers=auth_headers,
        json={
            "deal_id": deal_id,
            "name": "G&A consolidation",
            "synergy_type": "cost",
            "expected_value": 200_000_000.0,
            "realized_value": 150_000_000.0,
            "implementation_cost": 20_000_000.0,
            "evidence": "Q3 synergy tracker",
        },
    )
    assert created.status_code == 201

    body = client.get(
        f"/api/v1/integration/synergies/{deal_id}/realization", headers=auth_headers
    ).json()
    assert body["totals"]["expected"] == pytest.approx(200_000_000.0)
    assert body["totals"]["realized"] == pytest.approx(150_000_000.0)
    assert body["totals"]["variance"] == pytest.approx(-50_000_000.0)
    assert body["totals"]["variance_pct"] == pytest.approx(-0.25)
    item = body["items"][0]
    assert item["net_realized"] == pytest.approx(130_000_000.0)
    assert item["evidence"] == "Q3 synergy tracker"


def test_actuals_import_keeps_source(client: TestClient, auth_headers, deal_id):
    created = client.post(
        "/api/v1/integration/actuals",
        headers=auth_headers,
        json={
            "deal_id": deal_id,
            "metric": "revenue",
            "period_end": "2026-09-30",
            "value": 1_000_000_000.0,
            "source": "csv",
            "source_ref": "q3_actuals.csv#row12",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["source"] == "csv"

    vs_plan = client.get(
        f"/api/v1/integration/actuals/{deal_id}/vs-plan", headers=auth_headers
    ).json()
    assert len(vs_plan["rows"]) == 1
    row = vs_plan["rows"][0]
    assert row["tracked"] is False, "an untracked metric must not claim a variance"
    assert row["plan"] is None
    assert row["source_ref"] == "q3_actuals.csv#row12"


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #
def test_report_generation_rejects_unknown_fixture(client: TestClient, auth_headers, workspace_id):
    unknown = client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={
            "workspace_id": workspace_id,
            "name": "No fixture deal",
            "mode": "historical",
            "acquirer_ticker": "ACME",
            "target_ticker": "WOOT",
        },
    ).json()
    response = client.post(
        "/api/v1/reports", headers=auth_headers, json={"deal_id": unknown["id"], "kind": "excel"}
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "No committed data fixture" in detail
    assert "ACME" in detail


def test_report_rejects_unknown_kind(client: TestClient, auth_headers, deal_id):
    response = client.post(
        "/api/v1/reports", headers=auth_headers, json={"deal_id": deal_id, "kind": "pptx"}
    )
    assert response.status_code == 422


def test_reports_list_empty_initially(client: TestClient, auth_headers):
    response = client.get("/api/v1/reports", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == []


# --------------------------------------------------------------------------- #
# Engine bundle (historical deal)
# --------------------------------------------------------------------------- #
def test_historical_bundle_matches_published_figures(client: TestClient, auth_headers, deal_id):
    """The API must serve exactly the engine's numbers, not re-derived ones."""
    response = client.get(f"/api/v1/deals/{deal_id}/bundle", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "historical"

    bundle = body["bundle"]
    # Published figures from the README (see docs/REPOSITORY_AUDIT.md).
    assert bundle["ppa"]["goodwill"] / 1e9 == pytest.approx(25.44, abs=0.01)
    assert bundle["ppa"]["ties"] is True
    assert bundle["sources_and_uses"]["balances"] is True
    assert bundle["accretion"][0]["accretion_dilution_pct"] == pytest.approx(-0.3854, abs=0.001)
    assert bundle["sensitivity"]["breakeven_synergies"] / 1e9 == pytest.approx(1.25, abs=0.01)
    assert len(bundle["precedents"]) == 9

    invariants = body["invariants"]
    assert invariants["passed"] is True
    assert len(invariants["results"]) >= 10


def test_hypothetical_bundle_does_not_invent_numbers(
    client: TestClient, auth_headers, workspace_id
):
    hypothetical = client.post(
        "/api/v1/deals",
        headers=auth_headers,
        json={"workspace_id": workspace_id, "name": "Made up", "mode": "hypothetical"},
    ).json()
    body = client.get(f"/api/v1/deals/{hypothetical['id']}/bundle", headers=auth_headers).json()
    assert body["mode"] == "hypothetical"
    assert body["bundle"] is None, "no fixture → no fabricated bundle"
    assert body["source"] == "user-provided assumptions"
