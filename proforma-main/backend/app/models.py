"""ORM models — the M&A Intelligence OS relational schema.

Design rules (see docs/DATABASE_SCHEMA.md):
* Every persisted financial figure carries provenance: value, currency, unit,
  period, filing/accession, source URL, extraction method and validation status.
* Assumptions and model outputs are versioned; nothing is silently overwritten.
* ``value_kind`` distinguishes reported facts, derived metrics, assumptions,
  model outputs and AI commentary — the platform's provenance taxonomy.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    """Naive UTC timestamp.

    Columns are ``DateTime`` (no timezone) so values round-trip identically on
    PostgreSQL and SQLite; the aware-now → naive-UTC conversion avoids the
    deprecated ``datetime.utcnow()`` while keeping UTC semantics.
    """
    return datetime.now(UTC).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Provenance taxonomy
# ---------------------------------------------------------------------------
class ValueKind(StrEnum):
    """What kind of figure a stored number is."""

    REPORTED_FACT = "reported_fact"  # straight from an SEC filing
    DERIVED_METRIC = "derived_metric"  # computed from reported facts
    ASSUMPTION = "assumption"  # analyst input (blue cell)
    MODEL_OUTPUT = "model_output"  # deterministic engine output
    AI_COMMENTARY = "ai_commentary"  # generated text — never a number source


class DealStage(StrEnum):
    DISCOVERY = "discovery"
    RESEARCH = "research"
    VALUATION = "valuation"
    MODELING = "modeling"
    DILIGENCE = "diligence"
    IC_REVIEW = "ic_review"
    SELECTED = "selected"
    PASSED = "passed"
    CLOSED = "closed"


class SimulationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Identity & workspaces
# ---------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    memberships: Mapped[list[OrganizationMember]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    members: Mapped[list[OrganizationMember]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    workspaces: Mapped[list[Workspace]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )


class OrganizationMember(Base):
    __tablename__ = "org_members"
    __table_args__ = (UniqueConstraint("user_id", "organization_id", name="uq_member"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(32), default="member")

    user: Mapped[User] = relationship(back_populates="memberships")
    organization: Mapped[Organization] = relationship(back_populates="members")


class Workspace(Base):
    """A container for one acquisition opportunity / analysis."""

    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    organization: Mapped[Organization] = relationship(back_populates="workspaces")
    companies: Mapped[list[Company]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    deals: Mapped[list[Deal]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("workspace_id", "ticker", name="uq_company_ticker"),
        Index("ix_company_cik", "cik"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    ticker: Mapped[str] = mapped_column(String(16))
    cik: Mapped[str | None] = mapped_column(String(16), nullable=True)
    name: Mapped[str] = mapped_column(String(255))
    country: Mapped[str] = mapped_column(String(8), default="US")
    industry: Mapped[str] = mapped_column(String(128), default="")
    sector: Mapped[str] = mapped_column(String(128), default="")
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    provider: Mapped[str] = mapped_column(String(32), default="sec_edgar")
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    workspace: Mapped[Workspace] = relationship(back_populates="companies")
    facts: Mapped[list[FinancialFact]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    filings: Mapped[list[Filing]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class Filing(Base):
    __tablename__ = "filings"
    __table_args__ = (
        UniqueConstraint("company_id", "accession", name="uq_filing_accession"),
        Index("ix_filing_form_filed", "form", "filed"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    form: Mapped[str] = mapped_column(String(32))
    accession: Mapped[str] = mapped_column(String(32))
    filed: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_url: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(String(512), default="")
    document_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    company: Mapped[Company] = relationship(back_populates="filings")
    facts: Mapped[list[FinancialFact]] = relationship(
        back_populates="filing", cascade="all, delete-orphan"
    )


class FinancialFact(Base):
    """One reported financial figure with full provenance."""

    __tablename__ = "financial_facts"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "line_item",
            "period_start",
            "period_end",
            "accession",
            name="uq_fact",
        ),
        Index("ix_fact_metric_period", "company_id", "line_item", "period_end"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    filing_id: Mapped[str | None] = mapped_column(
        ForeignKey("filings.id", ondelete="SET NULL"), nullable=True
    )

    line_item: Mapped[str] = mapped_column(String(64), index=True)
    statement: Mapped[str] = mapped_column(String(32), default="")
    period_type: Mapped[str] = mapped_column(String(16))  # instant | duration
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date] = mapped_column(Date, index=True)

    value: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    unit: Mapped[str] = mapped_column(String(32), default="USD")
    value_kind: Mapped[str] = mapped_column(String(32), default=ValueKind.REPORTED_FACT.value)

    xbrl_tag: Mapped[str | None] = mapped_column(String(255), nullable=True)
    taxonomy: Mapped[str | None] = mapped_column(String(64), nullable=True)
    accession: Mapped[str | None] = mapped_column(String(32), nullable=True)
    form: Mapped[str | None] = mapped_column(String(32), nullable=True)
    filed: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(64), default="xbrl")
    validation_status: Mapped[str] = mapped_column(String(32), default="unverified")
    is_restated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    company: Mapped[Company] = relationship(back_populates="facts")
    filing: Mapped[Filing | None] = relationship(back_populates="facts")


class FinancialMetric(Base):
    """Derived ratio / growth metric (value_kind = derived_metric)."""

    __tablename__ = "financial_metrics"
    __table_args__ = (
        UniqueConstraint("company_id", "metric", "period_end", name="uq_metric"),
        Index("ix_metric_lookup", "company_id", "metric", "period_end"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    metric: Mapped[str] = mapped_column(String(64), index=True)
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)  # None = unknown
    unit: Mapped[str] = mapped_column(String(32), default="ratio")
    formula: Mapped[str] = mapped_column(Text, default="")
    inputs: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    value_kind: Mapped[str] = mapped_column(String(32), default=ValueKind.DERIVED_METRIC.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class RedFlag(Base):
    """An analytical warning signal — explicitly NOT a fraud conclusion."""

    __tablename__ = "red_flags"
    __table_args__ = (Index("ix_redflag_company", "company_id", "flagged_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(64))
    severity: Mapped[str] = mapped_column(String(16), default="medium")
    title: Mapped[str] = mapped_column(String(255))
    explanation: Mapped[str] = mapped_column(Text, default="")
    metric: Mapped[str | None] = mapped_column(String(64), nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    observed: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    source_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    flagged_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


# ---------------------------------------------------------------------------
# Deals
# ---------------------------------------------------------------------------
class Deal(Base):
    __tablename__ = "deals"
    __table_args__ = (Index("ix_deal_workspace_stage", "workspace_id", "stage"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    stage: Mapped[str] = mapped_column(String(32), default=DealStage.DISCOVERY.value)
    mode: Mapped[str] = mapped_column(String(32), default="hypothetical")
    # mode: "historical" (reconstruction) | "hypothetical" (user-created)

    acquirer_company_id: Mapped[str | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    target_company_id: Mapped[str | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    acquirer_ticker: Mapped[str] = mapped_column(String(16), default="")
    target_ticker: Mapped[str] = mapped_column(String(16), default="")
    announce_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    close_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")

    strategic_rationale: Mapped[str] = mapped_column(Text, default="")
    regulatory_risk: Mapped[str] = mapped_column(String(16), default="medium")
    integration_complexity: Mapped[str] = mapped_column(String(16), default="medium")

    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    workspace: Mapped[Workspace] = relationship(back_populates="deals")
    assumptions: Mapped[list[DealAssumption]] = relationship(
        back_populates="deal", cascade="all, delete-orphan"
    )
    models: Mapped[list[ModelRun]] = relationship(
        back_populates="deal", cascade="all, delete-orphan"
    )
    simulations: Mapped[list[Simulation]] = relationship(
        back_populates="deal", cascade="all, delete-orphan"
    )


class DealAssumption(Base):
    """Versioned analyst assumption. Never silently overwritten."""

    __tablename__ = "deal_assumptions"
    __table_args__ = (
        UniqueConstraint("deal_id", "key", "version", name="uq_assumption_version"),
        Index("ix_assumption_deal_key", "deal_id", "key"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(128))
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    rationale: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(Text, default="")
    is_disclosed: Mapped[bool] = mapped_column(Boolean, default=False)
    value_kind: Mapped[str] = mapped_column(String(32), default=ValueKind.ASSUMPTION.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    deal: Mapped[Deal] = relationship(back_populates="assumptions")


class ModelRun(Base):
    """A versioned output of a deterministic engine (valuation / merger / LBO)."""

    __tablename__ = "model_runs"
    __table_args__ = (Index("ix_modelrun_deal_kind", "deal_id", "model_kind", "created_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    model_kind: Mapped[str] = mapped_column(String(32))  # valuation|merger|lbo
    model_version: Mapped[str] = mapped_column(String(32), default="1")
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    invariants: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    deal: Mapped[Deal] = relationship(back_populates="models")


class DebtTranche(Base):
    __tablename__ = "debt_tranches"
    __table_args__ = (Index("ix_tranche_model", "model_run_id", "seniority"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    model_run_id: Mapped[str] = mapped_column(
        ForeignKey("model_runs.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(128))
    seniority: Mapped[int] = mapped_column(Integer, default=0)  # 0 = most senior
    tranche_type: Mapped[str] = mapped_column(String(32), default="term_loan")
    principal: Mapped[float] = mapped_column(Float, default=0.0)
    interest_rate: Mapped[float] = mapped_column(Float, default=0.0)
    pik_rate: Mapped[float] = mapped_column(Float, default=0.0)
    amort_pct: Mapped[float] = mapped_column(Float, default=0.0)  # mandatory %/yr
    commitment_fee: Mapped[float] = mapped_column(Float, default=0.0)
    maturity_years: Mapped[int] = mapped_column(Integer, default=7)
    is_revolver: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------------------
# Simulations
# ---------------------------------------------------------------------------
class Simulation(Base):
    __tablename__ = "simulations"
    __table_args__ = (Index("ix_sim_deal_created", "deal_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(16), default=SimulationStatus.PENDING.value)
    random_seed: Mapped[int] = mapped_column(Integer)
    n_simulations: Mapped[int] = mapped_column(Integer, default=10_000)
    model_kind: Mapped[str] = mapped_column(String(32), default="merger")
    model_version: Mapped[str] = mapped_column(String(32), default="1")
    distributions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    correlation_matrix: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    base_inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    deal: Mapped[Deal] = relationship(back_populates="simulations")
    samples: Mapped[list[SimulationSample]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )


class SimulationSample(Base):
    """Persisted sample rows for histogram / distribution rendering."""

    __tablename__ = "simulation_samples"
    __table_args__ = (Index("ix_sample_sim_metric", "simulation_id", "metric"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    simulation_id: Mapped[str] = mapped_column(
        ForeignKey("simulations.id", ondelete="CASCADE"), index=True
    )
    metric: Mapped[str] = mapped_column(String(64), index=True)
    values: Mapped[list[float]] = mapped_column(JSON)  # downsampled for transport

    simulation: Mapped[Simulation] = relationship(back_populates="samples")


class Scenario(Base):
    """A saved / duplicated / edited simulation scenario for comparison."""

    __tablename__ = "scenarios"
    __table_args__ = (UniqueConstraint("deal_id", "name", name="uq_scenario_name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    results: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("scenarios.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


# ---------------------------------------------------------------------------
# Post-merger integration
# ---------------------------------------------------------------------------
class IntegrationProject(Base):
    __tablename__ = "integration_projects"
    __table_args__ = (UniqueConstraint("deal_id", "name", name="uq_project_name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    department: Mapped[str] = mapped_column(String(64), default="finance")
    owner: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(32), default="not_started")
    completion_pct: Mapped[float] = mapped_column(Float, default=0.0)
    planned_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    budget: Mapped[float] = mapped_column(Float, default=0.0)
    actual_cost: Mapped[float] = mapped_column(Float, default=0.0)
    risks: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    milestones: Mapped[list[IntegrationMilestone]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class IntegrationMilestone(Base):
    __tablename__ = "integration_milestones"
    __table_args__ = (Index("ix_milestone_project_due", "project_id", "due_date"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("integration_projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    owner: Mapped[str] = mapped_column(String(255), default="")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="not_started")
    completion_pct: Mapped[float] = mapped_column(Float, default=0.0)
    budget: Mapped[float] = mapped_column(Float, default=0.0)
    actual_cost: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[str] = mapped_column(Text, default="")

    project: Mapped[IntegrationProject] = relationship(back_populates="milestones")


class SynergyRecord(Base):
    __tablename__ = "synergy_records"
    __table_args__ = (Index("ix_synergy_deal_type", "deal_id", "synergy_type"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    synergy_type: Mapped[str] = mapped_column(String(32), default="cost")  # cost|revenue|...
    department: Mapped[str] = mapped_column(String(64), default="")
    owner: Mapped[str] = mapped_column(String(255), default="")
    expected_value: Mapped[float] = mapped_column(Float, default=0.0)
    revised_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    realized_value: Mapped[float] = mapped_column(Float, default=0.0)
    implementation_cost: Mapped[float] = mapped_column(Float, default=0.0)
    realization_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    evidence: Mapped[str] = mapped_column(Text, default="")
    is_disclosed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class ActualResult(Base):
    """Imported / manually entered actual financial results."""

    __tablename__ = "actual_results"
    __table_args__ = (
        UniqueConstraint("deal_id", "metric", "period_end", name="uq_actual_metric_period"),
        Index("ix_actual_deal_metric", "deal_id", "metric", "period_end"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    metric: Mapped[str] = mapped_column(String(64), index=True)
    period_type: Mapped[str] = mapped_column(String(16), default="quarter")
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    source: Mapped[str] = mapped_column(String(32), default="manual")  # manual|csv|xlsx
    source_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


# ---------------------------------------------------------------------------
# Multi-deal comparison
# ---------------------------------------------------------------------------
class ScoringWeight(Base):
    """Configurable weight for one ranking category (workspace-scoped)."""

    __tablename__ = "scoring_weights"
    __table_args__ = (UniqueConstraint("workspace_id", "category", name="uq_weight_category"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(64))
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, default="")


class TargetRanking(Base):
    """A stored ranking run — reproducible from its weights + inputs."""

    __tablename__ = "target_rankings"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    missing_data_notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


# ---------------------------------------------------------------------------
# Reports & audit
# ---------------------------------------------------------------------------
class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (Index("ix_report_deal_kind", "deal_id", "kind"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    deal_id: Mapped[str | None] = mapped_column(
        ForeignKey("deals.id", ondelete="CASCADE"), nullable=True
    )
    workspace_id: Mapped[str | None] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(32))  # excel | pdf | comparison
    title: Mapped[str] = mapped_column(String(255), default="")
    file_path: Mapped[str] = mapped_column(Text, default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    model_version: Mapped[str] = mapped_column(String(32), default="1")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AuditLog(Base):
    """Append-only record of every mutation and model run."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
