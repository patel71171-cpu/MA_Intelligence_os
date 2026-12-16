"""Pydantic request/response schemas.

Kept separate from ORM models so the API contract never leaks storage details.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(ORMModel):
    id: str
    email: str
    full_name: str
    is_active: bool


# ---------------------------------------------------------------------------
# Workspace / company
# ---------------------------------------------------------------------------
class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    currency: str = "USD"


class WorkspaceOut(ORMModel):
    id: str
    name: str
    description: str
    currency: str
    created_at: datetime


class CompanyCreate(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    name: str = Field(min_length=1, max_length=255)
    cik: str | None = None
    country: str = "US"
    industry: str = ""
    sector: str = ""
    currency: str = "USD"
    provider: str = "sec_edgar"


class CompanyOut(ORMModel):
    id: str
    ticker: str
    name: str
    cik: str | None
    country: str
    industry: str
    sector: str
    currency: str
    provider: str


class FactOut(ORMModel):
    line_item: str
    statement: str
    period_type: str
    period_start: date | None
    period_end: date
    value: float
    currency: str
    unit: str
    value_kind: str
    accession: str | None
    form: str | None
    filed: date | None
    source_url: str | None
    xbrl_tag: str | None
    validation_status: str


class MetricOut(ORMModel):
    metric: str
    period_end: date
    value: float | None
    unit: str
    formula: str
    value_kind: str


class RedFlagOut(ORMModel):
    id: str
    code: str
    severity: str
    title: str
    explanation: str
    metric: str | None
    period_end: date | None
    observed: dict[str, Any] | None
    source_ref: str | None
    flagged_at: datetime


# ---------------------------------------------------------------------------
# Deal
# ---------------------------------------------------------------------------
class DealCreate(BaseModel):
    workspace_id: str
    name: str = Field(min_length=1, max_length=255)
    mode: str = "hypothetical"  # historical | hypothetical
    acquirer_ticker: str = ""
    target_ticker: str = ""
    acquirer_company_id: str | None = None
    target_company_id: str | None = None
    announce_date: date | None = None
    close_date: date | None = None
    currency: str = "USD"
    strategic_rationale: str = ""
    regulatory_risk: str = "medium"
    integration_complexity: str = "medium"


class DealUpdate(BaseModel):
    name: str | None = None
    stage: str | None = None
    strategic_rationale: str | None = None
    regulatory_risk: str | None = None
    integration_complexity: str | None = None
    announce_date: date | None = None
    close_date: date | None = None


class DealOut(ORMModel):
    id: str
    workspace_id: str
    name: str
    stage: str
    mode: str
    acquirer_ticker: str
    target_ticker: str
    announce_date: date | None
    close_date: date | None
    currency: str
    strategic_rationale: str
    regulatory_risk: str
    integration_complexity: str
    created_at: datetime
    updated_at: datetime


class AssumptionIn(BaseModel):
    key: str
    value: float | None = None
    text_value: str | None = None
    unit: str = ""
    rationale: str = ""
    source: str = ""
    is_disclosed: bool = False


class AssumptionOut(ORMModel):
    id: str
    key: str
    value: float | None
    text_value: str | None
    unit: str
    version: int
    rationale: str
    source: str
    is_disclosed: bool
    value_kind: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Model runs
# ---------------------------------------------------------------------------
class ModelRunOut(ORMModel):
    id: str
    deal_id: str
    model_kind: str
    model_version: str
    inputs: dict[str, Any]
    outputs: dict[str, Any]
    invariants: dict[str, Any] | None
    passed: bool | None
    created_at: datetime


class ValuationRequest(BaseModel):
    """DCF / comps / precedents inputs. Every field is an editable assumption."""

    method: str = "dcf"  # dcf | comps | precedents
    risk_free_rate: float | None = None
    beta: float | None = None
    equity_risk_premium: float | None = None
    pretax_cost_of_debt: float | None = None
    tax_rate: float | None = None
    market_cap: float | None = None
    total_debt: float | None = None
    terminal_growth: float | None = None
    exit_ev_ebitda: float | None = None
    mid_year_convention: bool = True
    peer_tickers: list[str] = Field(default_factory=list)
    n_years: int = 5


class MergerAssumptionsIn(BaseModel):
    """Editable deal + financing assumptions driving the merger model."""

    new_debt: float | None = None
    new_debt_rate: float | None = None
    cash_on_hand_used: float | None = None
    foregone_cash_yield: float | None = None
    advisory_fees: float | None = None
    financing_fees: float | None = None
    intangible_step_up: float | None = None
    intangible_useful_life_years: float | None = None
    deferred_tax_rate: float | None = None
    marginal_tax_rate: float | None = None
    synergy_run_rate: float | None = None
    synergy_phase_in: list[float] | None = None
    revenue_growth: list[float] | None = None
    note: str = ""


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------
class DistributionSpec(BaseModel):
    variable: str
    dist: str = "normal"  # normal|uniform|triangular|lognormal|pert
    params: dict[str, float] = Field(default_factory=dict)


class SimulationCreate(BaseModel):
    deal_id: str
    name: str = ""
    model_kind: str = "merger"  # merger | lbo | valuation
    random_seed: int = 20260808
    n_simulations: int = Field(default=10_000, ge=100, le=100_000)
    distributions: list[DistributionSpec] = Field(default_factory=list)
    correlation: dict[str, dict[str, float]] | None = None
    base_inputs: dict[str, Any] = Field(default_factory=dict)


class SimulationOut(ORMModel):
    id: str
    deal_id: str
    name: str
    status: str
    random_seed: int
    n_simulations: int
    model_kind: str
    model_version: str
    distributions: dict[str, Any]
    outputs: dict[str, Any]
    error: str | None
    created_at: datetime
    completed_at: datetime | None


# ---------------------------------------------------------------------------
# Post-merger integration
# ---------------------------------------------------------------------------
class ProjectCreate(BaseModel):
    deal_id: str
    name: str
    department: str = "finance"
    owner: str = ""
    planned_start: date | None = None
    planned_end: date | None = None
    budget: float = 0.0
    risks: str = ""


class ProjectOut(ORMModel):
    id: str
    deal_id: str
    name: str
    department: str
    owner: str
    status: str
    completion_pct: float
    planned_start: date | None
    planned_end: date | None
    actual_end: date | None
    budget: float
    actual_cost: float
    risks: str


class MilestoneCreate(BaseModel):
    project_id: str
    title: str
    owner: str = ""
    due_date: date | None = None
    budget: float = 0.0
    notes: str = ""


class MilestoneUpdate(BaseModel):
    status: str | None = None
    completion_pct: float | None = None
    completed_date: date | None = None
    actual_cost: float | None = None
    owner: str | None = None
    due_date: date | None = None
    notes: str | None = None


class MilestoneOut(ORMModel):
    id: str
    project_id: str
    title: str
    owner: str
    due_date: date | None
    completed_date: date | None
    status: str
    completion_pct: float
    budget: float
    actual_cost: float
    notes: str


class SynergyCreate(BaseModel):
    deal_id: str
    name: str
    synergy_type: str = "cost"
    department: str = ""
    owner: str = ""
    expected_value: float = 0.0
    revised_value: float | None = None
    realized_value: float = 0.0
    implementation_cost: float = 0.0
    realization_date: date | None = None
    evidence: str = ""
    is_disclosed: bool = False


class SynergyOut(ORMModel):
    id: str
    deal_id: str
    name: str
    synergy_type: str
    department: str
    owner: str
    expected_value: float
    revised_value: float | None
    realized_value: float
    implementation_cost: float
    realization_date: date | None
    evidence: str
    is_disclosed: bool


class ActualResultIn(BaseModel):
    deal_id: str
    metric: str
    period_type: str = "quarter"
    period_end: date
    value: float
    currency: str = "USD"
    source: str = "manual"
    source_ref: str | None = None


class ActualResultOut(ORMModel):
    id: str
    deal_id: str
    metric: str
    period_type: str
    period_end: date
    value: float
    currency: str
    source: str
    source_ref: str | None


# ---------------------------------------------------------------------------
# Multi-deal comparison
# ---------------------------------------------------------------------------
class WeightIn(BaseModel):
    category: str
    weight: float = Field(ge=0.0, le=1.0)
    rationale: str = ""


class RankingRequest(BaseModel):
    workspace_id: str
    weights: dict[str, float] = Field(default_factory=dict)
    deal_ids: list[str] | None = None


class RankRow(BaseModel):
    deal_id: str
    name: str
    total_score: float
    category_scores: dict[str, float | None]
    contributions: dict[str, float | None]
    missing: list[str] = Field(default_factory=list)
    rank: int = 0


class RankingResponse(BaseModel):
    workspace_id: str
    weights: dict[str, float]
    weight_sum: float
    rows: list[RankRow]
    missing_data_notes: list[str] = Field(default_factory=list)
    metric_availability: dict[str, list[str]] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
class ReportCreate(BaseModel):
    deal_id: str | None = None
    workspace_id: str | None = None
    kind: str = "excel"  # excel | pdf | comparison
    title: str = ""


class ReportOut(ORMModel):
    id: str
    deal_id: str | None
    workspace_id: str | None
    kind: str
    title: str
    file_path: str
    size_bytes: int
    model_version: str
    created_at: datetime
