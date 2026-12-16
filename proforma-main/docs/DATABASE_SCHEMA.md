# Database Schema

Managed via SQLAlchemy 2 (`backend/app/models.py`) and Alembic (`backend/migrations/`).

## Core Tables (24 Normalized Tables)
- **Identity & Tenancy**: `users`, `organizations`, `org_members`, `workspaces`
- **Reference & Provenance**: `companies`, `filings`, `financial_facts`, `financial_metrics`, `red_flags`
- **Deals & Models**: `deals`, `deal_assumptions` (versioned by `(deal_id, key, version)`), `model_runs` (`valuation | comps | reverse_dcf | merger | lbo`), `debt_tranches`
- **Quantitative Risk**: `simulations` (seed, n_sims, distributions, correlation_matrix, model_version), `simulation_samples`, `scenarios`
- **Post-Merger Integration**: `integration_projects`, `integration_milestones`, `synergy_records`, `actual_results`
- **Multi-Deal Portfolio**: `scoring_weights`, `target_rankings`
- **Governance & Output**: `reports`, `audit_logs` (append-only)

Every persisted financial figure carries `value_kind` (`reported_fact | derived_metric | assumption | model_output | ai_commentary`), `currency`, and `unit`.
