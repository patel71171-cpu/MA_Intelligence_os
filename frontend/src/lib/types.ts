/**
 * Types mirroring the FastAPI response schemas (backend/app/schemas.py).
 *
 * These are the wire contract. `null` always means "genuinely unknown" —
 * the UI must render that explicitly rather than substituting 0.
 */

export interface Health {
  status: string
  app: string
  environment: string
  offline_mode: boolean
  ai_provider: string
  financial_engine: string
  disclaimer: string
}

export interface User {
  id: string
  email: string
  full_name: string
  is_active: boolean
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface Workspace {
  id: string
  name: string
  description: string
  currency: string
  created_at: string
}

export interface Company {
  id: string
  ticker: string
  name: string
  cik: string | null
  country: string
  industry: string
  sector: string
  currency: string
  provider: string
}

export interface Deal {
  id: string
  workspace_id: string
  name: string
  stage: string
  mode: string
  acquirer_ticker: string
  target_ticker: string
  announce_date: string | null
  close_date: string | null
  currency: string
  strategic_rationale: string
  regulatory_risk: string
  integration_complexity: string
  created_at: string
  updated_at: string
}

export interface Assumption {
  id: string
  key: string
  value: number | null
  text_value: string | null
  unit: string
  version: number
  rationale: string
  source: string
  is_disclosed: boolean
  value_kind: string
  created_at: string
}

export interface ModelRun {
  id: string
  deal_id: string
  model_kind: string
  model_version: string
  inputs: Record<string, unknown>
  outputs: Record<string, unknown>
  invariants: Record<string, unknown> | null
  passed: boolean | null
  created_at: string
}

/** Provenance class of a stored figure. Drives the chip colour in the UI. */
export type ValueKind =
  | 'reported_fact'
  | 'derived_metric'
  | 'assumption'
  | 'model_output'
  | 'ai_commentary'

export interface Fact {
  line_item: string
  statement: string
  period_type: string
  period_start: string | null
  period_end: string
  value: number
  currency: string
  unit: string
  value_kind: ValueKind
  accession: string | null
  form: string | null
  filed: string | null
  source_url: string | null
  xbrl_tag: string | null
  validation_status: string
}

export interface Metric {
  metric: string
  period_end: string
  value: number | null
  unit: string
  formula: string
  value_kind: ValueKind
}

export interface RedFlag {
  id: string
  code: string
  severity: string
  title: string
  explanation: string
  metric: string | null
  period_end: string | null
  observed: Record<string, number | null> | null
  source_ref: string | null
  flagged_at: string
}

/** Engine bundle summary (backend/app/engine_bridge.EngineBundleSummary). */
export interface BundleSummary {
  acquirer: { ticker: string; name: string; cik: string | null }
  target: { ticker: string; name: string; cik: string | null }
  consideration: Record<string, number | null>
  sources_and_uses: {
    sources: Record<string, number | null>
    uses: Record<string, number | null>
    total_sources: number | null
    total_uses: number | null
    balances: boolean
  }
  ppa: Record<string, number | boolean | null>
  accretion: {
    year: string
    acquirer_standalone_eps: number | null
    pro_forma_eps: number | null
    pro_forma_net_income: number | null
    accretion_dilution_pct: number | null
  }[]
  synergy_cases: {
    name: string
    run_rate_annual: number | null
    phase_in: (number | null)[]
    is_disclosed: boolean
    accretion_by_year: (number | null)[]
  }[]
  sensitivity: {
    breakeven_synergies: number | null
    breakeven_year_idx: number | null
    premium_x_synergies?: GridData
    consideration_mix?: GridData
  }
  standalone_dcf: Record<string, unknown> | null
  precedents: {
    date: string
    acquirer: string
    target: string
    ev: number | null
    ev_revenue: number | null
    ev_ebitda: number | null
    source: string
  }[]
  fairness: {
    mean_overlap: number | null
    reproductions: {
      advisor: string
      method: string
      disclosed_low: number | null
      disclosed_high: number | null
      our_low: number | null
      our_high: number | null
      overlap_pct: number | null
      deviation_note: string
    }[]
  } | null
  periods: string[]
  pf_periods?: string[]
  pro_forma_is?: Record<string, (number | null)[]>
  pro_forma_bs?: Record<string, (number | null)[]>
  pro_forma_cf?: Record<string, (number | null)[]>
  model_version: string
}

export interface GridData {
  year_idx: number[]
  row_label: string
  col_label: string
  row_values: (number | null)[]
  col_values: (number | null)[]
  values: (number | null)[][]
}

export interface InvariantResult {
  name: string
  ok: boolean
  max_abs_residual: number | null
  tolerance: number | null
}

export interface InvariantReport {
  passed: boolean
  summary: string
  results: InvariantResult[]
}

export interface BundleResponse {
  deal_id: string
  mode: string
  source: string
  bundle: BundleSummary | null
  invariants: InvariantReport | null
  assumptions?: Record<string, unknown>
  latest_model?: ModelRun | null
}

// --- LBO -----------------------------------------------------------------

export interface Tranche {
  name: string
  principal: number
  interest_rate: number
  seniority: number
  tranche_type: string
  pik_rate: number
  amort_pct: number
  cash_sweep_pct: number
  commitment_fee: number
  commitment: number
  maturity_years: number
  is_revolver: boolean
}

export interface LboRequest {
  entry_ev: number
  entry_ebitda: number
  transaction_fees_pct: number
  financing_fees_pct: number
  existing_debt_repaid: number
  cash_on_target_balance_sheet: number
  tranches: Tranche[]
  n_years: number
  base_revenue: number
  revenue_growth: number[]
  ebitda_margin: number[]
  da_pct_revenue: number[]
  capex_pct_revenue: number[]
  nwc_pct_revenue: number[]
  tax_rate: number
  exit_year: number
  exit_multiple: number
}

export interface DebtScheduleRow {
  year: number
  tranche: string
  opening: number
  draw: number
  mandatory_repay: number
  optional_repay: number
  interest_cash: number
  interest_pik: number
  closing: number
  pik_accrual: number
}

export interface LboResult {
  entry_ev: number
  entry_ebitda: number
  entry_multiple: number
  transaction_fees: number
  financing_fees: number
  total_uses: number
  debt_funded: number
  sponsor_equity: number
  sources: Record<string, number>
  uses: Record<string, number>
  years: number[]
  revenue: number[]
  ebitda: number[]
  ebit: number[]
  capex: number[]
  nwc_change: number[]
  taxes: number[]
  unlevered_fcf: number[]
  schedule: DebtScheduleRow[]
  total_debt_opening: number[]
  total_debt_closing: number[]
  total_interest: number[]
  leverage_ratio: (number | null)[]
  interest_coverage: (number | null)[]
  exit_year: number
  exit_ebitda: number
  exit_multiple: number
  exit_ev: number
  remaining_debt: number
  exit_equity_value: number
  irr: number | null
  moic: number | null
  debt_paydown: number
  ebitda_growth_contribution: number
  multiple_expansion_contribution: number
  converged: boolean
  iterations: number
}

export interface LboResponse {
  result: LboResult
  invariants: Record<string, unknown> | null
  passed: boolean
  model_run: ModelRun
}

// --- Simulation ----------------------------------------------------------

export interface StatSummary {
  count: number
  mean?: number
  std?: number
  min?: number
  max?: number
  p5?: number
  p25?: number
  median?: number
  p75?: number
  p95?: number
  prob_positive?: number
  prob_negative?: number
  var_95?: number
  cvar_95?: number
}

export interface Simulation {
  id: string
  deal_id: string
  name: string
  status: string
  random_seed: number
  n_simulations: number
  model_kind: string
  model_version: string
  distributions: Record<string, unknown>
  outputs: {
    seed?: number
    n_simulations?: number
    model_kind?: string
    variables?: string[]
    metrics?: Record<string, StatSummary>
  }
  error: string | null
  created_at: string
  completed_at: string | null
}

export interface SampleRow {
  metric: string
  values: number[]
}

export interface TornadoBar {
  variable: string
  low_value: number
  high_value: number
  metric_at_low: number
  metric_at_high: number
  base: number
  swing: number
}

export interface TornadoResponse {
  simulation_id: string
  metric: string
  bars: TornadoBar[]
}

// --- Integration ---------------------------------------------------------

export interface IntegrationProject {
  id: string
  deal_id: string
  name: string
  department: string
  owner: string
  status: string
  completion_pct: number
  planned_start: string | null
  planned_end: string | null
  actual_end: string | null
  budget: number
  actual_cost: number
  risks: string
}

export interface Milestone {
  id: string
  project_id: string
  title: string
  owner: string
  due_date: string | null
  completed_date: string | null
  status: string
  completion_pct: number
  budget: number
  actual_cost: number
  notes: string
}

export interface Rollup {
  project_id: string
  name: string
  department: string
  status: string
  milestones_total: number
  milestones_complete: number
  milestones_overdue: number
  completion_pct: number
  budget: number
  actual_cost: number
  budget_variance: number
  budget_utilization: number | null
  schedule_health: string
  planned_end: string | null
  days_to_planned_end: number | null
}

export interface Synergy {
  id: string
  deal_id: string
  name: string
  synergy_type: string
  department: string
  owner: string
  expected_value: number
  revised_value: number | null
  realized_value: number
  implementation_cost: number
  realization_date: string | null
  evidence: string
  is_disclosed: boolean
}

export interface RealizationItem {
  id: string
  name: string
  synergy_type: string
  expected_value: number
  revised_value: number | null
  effective_value: number
  realized_value: number
  implementation_cost: number
  net_realized: number
  variance: number
  variance_pct: number | null
  is_disclosed: boolean
  evidence: string
}

export interface RealizationResponse {
  deal_id: string
  items: RealizationItem[]
  by_type: Record<string, Record<string, number>>
  totals: Record<string, number | null>
  note: string
}

export interface ActualResult {
  id: string
  deal_id: string
  metric: string
  period_type: string
  period_end: string
  value: number
  currency: string
  source: string
  source_ref: string | null
}

// --- Comparison / ranking ------------------------------------------------

export interface RankingCategory {
  categories: string[]
  default_weights: Record<string, number>
  metric_map: Record<string, string[]>
}

export interface RankRow {
  deal_id: string
  name: string
  total_score: number
  category_scores: Record<string, number | null>
  contributions: Record<string, number | null>
  missing: string[]
  rank: number
}

export interface RankingResponse {
  workspace_id: string
  weights: Record<string, number>
  weight_sum: number
  rows: RankRow[]
  missing_data_notes: string[]
  metric_availability: Record<string, string[]>
}

export interface StoredRanking {
  id: string
  workspace_id: string
  weights: Record<string, number>
  results: RankRow[]
  missing_data_notes: string[]
  created_at: string
}

// --- Reports -------------------------------------------------------------

export interface Report {
  id: string
  deal_id: string | null
  workspace_id: string | null
  kind: string
  title: string
  file_path: string
  size_bytes: number
  model_version: string
  created_at: string
}
