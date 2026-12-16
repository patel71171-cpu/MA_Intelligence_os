import { useMemo, useState } from 'react'
import { DealPicker, RequireDeal } from '../deals/DealPicker'
import { useDeals } from '../deals/DealContext'
import { useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import type { LboResponse, LboResult, Tranche } from '../lib/types'
import {
  Badge,
  Button,
  ErrorBanner,
  Field,
  Grid,
  Input,
  KpiTile,
  NoticeBar,
  Panel,
  Row,
  Select,
  Table,
  Td,
  Th,
} from '../components/ui'
import { Chart, CHART_PALETTE } from '../components/Chart'
import { formatMoney, formatPct, formatX } from '../lib/format'

interface Form {
  entry_ev: number
  entry_ebitda: number
  transaction_fees_pct: number
  financing_fees_pct: number
  existing_debt_repaid: number
  cash_on_target_balance_sheet: number
  n_years: number
  base_revenue: number
  tax_rate: number
  exit_year: number
  exit_multiple: number
}

const DEFAULT_FORM: Form = {
  entry_ev: 8_000_000_000,
  entry_ebitda: 1_600_000_000,
  transaction_fees_pct: 0.02,
  financing_fees_pct: 0.015,
  existing_debt_repaid: 500_000_000,
  cash_on_target_balance_sheet: 200_000_000,
  n_years: 5,
  base_revenue: 4_000_000_000,
  tax_rate: 0.25,
  exit_year: 5,
  exit_multiple: 11,
}

interface OperatingYear {
  growth: number
  margin: number
  da: number
  capex: number
  nwc: number
}

function defaultYears(n: number): OperatingYear[] {
  return Array.from({ length: n }, () => ({
    growth: 0.05,
    margin: 0.28,
    da: 0.05,
    capex: 0.04,
    nwc: 0.02,
  }))
}

const DEFAULT_TRANCHES: Tranche[] = [
  {
    name: 'Revolver',
    principal: 0,
    interest_rate: 0.06,
    seniority: 0,
    tranche_type: 'revolver',
    pik_rate: 0,
    amort_pct: 0,
    cash_sweep_pct: 0,
    commitment_fee: 0.005,
    commitment: 600_000_000,
    maturity_years: 6,
    is_revolver: true,
  },
  {
    name: 'Term Loan A',
    principal: 3_000_000_000,
    interest_rate: 0.065,
    seniority: 1,
    tranche_type: 'term_loan',
    pik_rate: 0,
    amort_pct: 0.05,
    cash_sweep_pct: 0.5,
    commitment_fee: 0,
    commitment: 0,
    maturity_years: 7,
    is_revolver: false,
  },
  {
    name: 'Term Loan B',
    principal: 4_000_000_000,
    interest_rate: 0.08,
    seniority: 2,
    tranche_type: 'term_loan',
    pik_rate: 0,
    amort_pct: 0,
    cash_sweep_pct: 0.75,
    commitment_fee: 0,
    commitment: 0,
    maturity_years: 8,
    is_revolver: false,
  },
]

function n(v: string): number {
  const x = Number(v)
  return Number.isFinite(x) ? x : 0
}

const TRANCH_HEADERS = ['Name', 'Principal', 'Coupon', 'Amort %', 'Sweep %', 'Pik', 'Commitment', 'Revolver']

export function LboPage() {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-edge-800 pb-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] font-bold tracking-[0.14em] text-amber-400">LBO &lt;GO&gt;</span>
            <h1 className="text-lg font-bold tracking-tight text-ink-50">Private Equity LBO Simulator</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[12px] text-ink-400">
            Entry, financing structure, fixed-point debt schedule and sponsor returns with Entry × Exit sensitivity.
          </p>
        </div>
      </div>

      <DealPicker />

      <RequireDeal>
        <LboBody />
      </RequireDeal>
    </div>
  )
}

function LboBody() {
  const { current } = useDeals()
  const [form, setForm] = useState<Form>(DEFAULT_FORM)
  const [years, setYears] = useState<OperatingYear[]>(() => defaultYears(DEFAULT_FORM.n_years))
  const [tranches, setTranches] = useState<Tranche[]>(DEFAULT_TRANCHES)
  const [result, setResult] = useState<LboResponse | null>(null)
  const [sens, setSens] = useState<{
    entry_multiples: number[]
    exit_multiples: number[]
    irr_grid: (number | null)[][]
    moic_grid: (number | null)[][]
    holding_period_sensitivity: { exit_year: number; irr: number | null; moic: number | null }[]
  } | null>(null)

  const run = useMutation(async () => {
    const body = {
      ...form,
      tranches,
      revenue_growth: years.map((y) => y.growth),
      ebitda_margin: years.map((y) => y.margin),
      da_pct_revenue: years.map((y) => y.da),
      capex_pct_revenue: years.map((y) => y.capex),
      nwc_pct_revenue: years.map((y) => y.nwc),
    }
    const res = await api.post<LboResponse>('/api/v1/lbo/run', body, { deal_id: current!.id })
    setResult(res)
    return res
  })

  const runSens = useMutation(async () => {
    const body = {
      ...form,
      tranches,
      revenue_growth: years.map((y) => y.growth),
      ebitda_margin: years.map((y) => y.margin),
      da_pct_revenue: years.map((y) => y.da),
      capex_pct_revenue: years.map((y) => y.capex),
      nwc_pct_revenue: years.map((y) => y.nwc),
    }
    const res = await api.post<NonNullable<typeof sens>>('/api/v1/lbo/sensitivities', body, { deal_id: current!.id })
    setSens(res)
    return res
  })

  const r: LboResult | null = result?.result ?? null

  const debtTrace = useMemo(() => {
    if (!r) return []
    return [
      {
        type: 'bar' as const,
        name: 'Total debt (closing)',
        x: r.years,
        y: r.total_debt_closing,
        marker: { color: CHART_PALETTE[0] },
      },
      {
        type: 'scatter' as const,
        mode: 'lines' as const,
        name: 'Leverage (x)',
        x: r.years,
        y: r.leverage_ratio,
        yaxis: 'y2',
        line: { color: CHART_PALETTE[3], width: 2, dash: 'dot' },
      },
    ]
  }, [r])

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <Panel title="Entry & exit" subtitle="All amounts in the deal currency">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Entry EV">
              <Input
                type="number"
                step="1e6"
                value={form.entry_ev}
                onChange={(e) => setForm({ ...form, entry_ev: n(e.target.value) })}
              />
            </Field>
            <Field label="Entry EBITDA">
              <Input
                type="number"
                step="1e6"
                value={form.entry_ebitda}
                onChange={(e) => setForm({ ...form, entry_ebitda: n(e.target.value) })}
              />
            </Field>
            <Field label="Transaction fees %">
              <Input
                type="number"
                step="0.001"
                value={form.transaction_fees_pct}
                onChange={(e) => setForm({ ...form, transaction_fees_pct: n(e.target.value) })}
              />
            </Field>
            <Field label="Financing fees %">
              <Input
                type="number"
                step="0.001"
                value={form.financing_fees_pct}
                onChange={(e) => setForm({ ...form, financing_fees_pct: n(e.target.value) })}
              />
            </Field>
            <Field label="Existing debt repaid">
              <Input
                type="number"
                step="1e6"
                value={form.existing_debt_repaid}
                onChange={(e) => setForm({ ...form, existing_debt_repaid: n(e.target.value) })}
              />
            </Field>
            <Field label="Cash on target BS">
              <Input
                type="number"
                step="1e6"
                value={form.cash_on_target_balance_sheet}
                onChange={(e) => setForm({ ...form, cash_on_target_balance_sheet: n(e.target.value) })}
              />
            </Field>
            <Field label="Exit year">
              <Select
                value={form.exit_year}
                onChange={(e) => setForm({ ...form, exit_year: Number(e.target.value) })}
              >
                {Array.from({ length: form.n_years }, (_, i) => i + 1).map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Exit multiple">
              <Input
                type="number"
                step="0.1"
                value={form.exit_multiple}
                onChange={(e) => setForm({ ...form, exit_multiple: n(e.target.value) })}
              />
            </Field>
            <Field label="Tax rate">
              <Input
                type="number"
                step="0.01"
                value={form.tax_rate}
                onChange={(e) => setForm({ ...form, tax_rate: n(e.target.value) })}
              />
            </Field>
            <Field label="LTM revenue">
              <Input
                type="number"
                step="1e6"
                value={form.base_revenue}
                onChange={(e) => setForm({ ...form, base_revenue: n(e.target.value) })}
              />
            </Field>
            <Field label="Years" hint="forecast horizon">
              <Select
                value={form.n_years}
                onChange={(e) => {
                  const v = Number(e.target.value)
                  setForm({ ...form, n_years: v })
                  const next = defaultYears(v)
                  for (let i = 0; i < Math.min(years.length, v); i++) next[i] = years[i]
                  setYears(next)
                  if (form.exit_year > v) setForm({ ...form, n_years: v, exit_year: v })
                }}
              >
                {[3, 4, 5, 6, 7, 8, 9, 10].map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        </Panel>

        <Panel
          title="Financing tranches"
          subtitle="Revolver capacity nets off already-drawn principal"
          className="lg:col-span-2"
          actions={
            <Button
              size="sm"
              variant="ghost"
              onClick={() =>
                setTranches([
                  ...tranches,
                  {
                    name: `Tranche ${tranches.length + 1}`,
                    principal: 0,
                    interest_rate: 0.09,
                    seniority: tranches.length,
                    tranche_type: 'mezzanine',
                    pik_rate: 0.05,
                    amort_pct: 0,
                    cash_sweep_pct: 0,
                    commitment_fee: 0,
                    commitment: 0,
                    maturity_years: 8,
                    is_revolver: false,
                  },
                ])
              }
            >
              + tranche
            </Button>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[11.5px]">
              <thead>
                <tr>
                  {TRANCH_HEADERS.map((h) => (
                    <th
                      key={h}
                      className="whitespace-nowrap border-b border-ink-700 px-1.5 py-1.5 text-left text-[10px] font-semibold uppercase tracking-wider text-ink-400"
                    >
                      {h}
                    </th>
                  ))}
                  <th className="border-b border-ink-700 px-1.5" />
                </tr>
              </thead>
              <tbody>
                {tranches.map((t, i) => {
                  const set = (patch: Partial<Tranche>) => {
                    const next = [...tranches]
                    next[i] = { ...t, ...patch }
                    setTranches(next)
                  }
                  return (
                    <tr key={i} className="hover:bg-ink-800/40">
                      <td className="border-b border-ink-700/60 px-1 py-1">
                        <Input value={t.name} onChange={(e) => set({ name: e.target.value })} className="py-1" />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1">
                        <Input
                          type="number"
                          step="1e6"
                          value={t.principal}
                          onChange={(e) => set({ principal: n(e.target.value) })}
                          className="py-1"
                        />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1">
                        <Input
                          type="number"
                          step="0.001"
                          value={t.interest_rate}
                          onChange={(e) => set({ interest_rate: n(e.target.value) })}
                          className="py-1"
                        />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1">
                        <Input
                          type="number"
                          step="0.01"
                          value={t.amort_pct}
                          onChange={(e) => set({ amort_pct: n(e.target.value) })}
                          className="py-1"
                        />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1">
                        <Input
                          type="number"
                          step="0.05"
                          value={t.cash_sweep_pct}
                          onChange={(e) => set({ cash_sweep_pct: n(e.target.value) })}
                          className="py-1"
                        />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1">
                        <Input
                          type="number"
                          step="0.01"
                          value={t.pik_rate}
                          onChange={(e) => set({ pik_rate: n(e.target.value) })}
                          className="py-1"
                        />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1">
                        <Input
                          type="number"
                          step="1e6"
                          value={t.commitment}
                          onChange={(e) => set({ commitment: n(e.target.value) })}
                          className="py-1"
                        />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1 text-center">
                        <input
                          type="checkbox"
                          checked={t.is_revolver}
                          onChange={(e) => set({ is_revolver: e.target.checked })}
                          className="accent-accent-500"
                        />
                      </td>
                      <td className="border-b border-ink-700/60 px-1 py-1 text-center">
                        <button
                          type="button"
                          title="Remove tranche"
                          className="text-ink-500 hover:text-neg-400"
                          onClick={() => setTranches(tranches.filter((_, j) => j !== i))}
                          disabled={tranches.length <= 1}
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="primary" disabled={run.pending} onClick={() => void run.run()}>
              {run.pending ? 'Running…' : result ? 'Re-run LBO' : 'Run LBO'}
            </Button>
            <Button variant="secondary" disabled={runSens.pending} onClick={() => void runSens.run()}>
              {runSens.pending ? 'Computing grid…' : 'Run Sensitivity Matrix'}
            </Button>
            {result && (
              <Badge tone={result.passed ? 'positive' : 'negative'}>
                {result.passed ? 'all invariants pass' : 'invariant failure'}
              </Badge>
            )}
          </div>
          {runSens.error && <div className="mt-3"><ErrorBanner message={runSens.error} /></div>}
          {run.error && <div className="mt-3"><ErrorBanner message={run.error} /></div>}
        </Panel>
      </div>

      <Panel
        title="Operating assumptions by year"
        subtitle="Editable forecast; percentages are of revenue"
        actions={<Badge tone="warn">assumption</Badge>}
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-[11.5px]">
            <thead>
              <tr>
                <th className="border-b border-ink-700 px-2 py-1.5 text-left text-[10px] font-semibold uppercase tracking-wider text-ink-400">
                  Driver
                </th>
                {years.map((_, i) => (
                  <th
                    key={i}
                    className="border-b border-ink-700 px-2 py-1.5 text-right text-[10px] font-semibold uppercase tracking-wider text-ink-400"
                  >
                    Year {i + 1}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(
                [
                  ['growth', 'Revenue growth'],
                  ['margin', 'EBITDA margin'],
                  ['da', 'D&A % revenue'],
                  ['capex', 'Capex % revenue'],
                  ['nwc', 'ΔNWC % revenue'],
                ] as const
              ).map(([key, label]) => (
                <tr key={key} className="hover:bg-ink-800/40">
                  <td className="border-b border-ink-700/60 px-2 py-1 text-ink-300">{label}</td>
                  {years.map((y, i) => (
                    <td key={i} className="border-b border-ink-700/60 px-1 py-1">
                      <Input
                        type="number"
                        step="0.01"
                        value={y[key]}
                        onChange={(e) => {
                          const next = [...years]
                          next[i] = { ...y, [key]: n(e.target.value) }
                          setYears(next)
                        }}
                        className="py-1 text-right"
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {!r && !run.pending && (
        <NoticeBar>
          Nothing has been computed yet. The engine is deterministic — the same inputs always produce the same
          schedule, IRR and MOIC.
        </NoticeBar>
      )}

      {r && (
        <>
          <Grid cols={4}>
            <KpiTile
              label="Sponsor equity"
              value={formatMoney(r.sponsor_equity, 'USD', { compact: true })}
              sub={`debt funded ${formatMoney(r.debt_funded, 'USD', { compact: true })}`}
            />
            <KpiTile
              label="Gross IRR"
              value={r.irr === null ? '—' : formatPct(r.irr)}
              sub="at exit"
              tone={(r.irr ?? 0) >= 0.2 ? 'positive' : (r.irr ?? 0) < 0 ? 'negative' : 'neutral'}
            />
            <KpiTile label="MOIC" value={formatX(r.moic, 2)} sub="exit equity / entry equity" />
            <KpiTile
              label="Entry multiple"
              value={formatX(r.entry_multiple)}
              sub={`exit ${formatX(r.exit_multiple)} on ${formatMoney(r.exit_ebitda, 'USD', { compact: true })}`}
            />
          </Grid>

          <div className="grid gap-4 lg:grid-cols-3">
            <Panel title="Debt paydown & leverage" className="lg:col-span-2">
              <Chart
                height={300}
                data={debtTrace}
                layout={{
                  barmode: 'overlay',
                  xaxis: { title: { text: 'Year' } },
                  yaxis: { title: { text: 'Total debt' } },
                  yaxis2: { overlaying: 'y', side: 'right', title: { text: 'x EBITDA' }, showgrid: false },
                  hovermode: 'x unified',
                }}
                caption="Closing total debt includes PIK accrual; leverage is measured on forward EBITDA."
              />
            </Panel>

            <Panel title="Value creation attribution" subtitle="Bridge from entry to exit equity">
              <Table>
                <tbody>
                  {(
                    [
                      ['Debt paydown', r.debt_paydown],
                      ['EBITDA growth', r.ebitda_growth_contribution],
                      ['Multiple expansion', r.multiple_expansion_contribution],
                    ] as const
                  ).map(([label, value]) => (
                    <Row key={label}>
                      <Td className="text-ink-300">{label}</Td>
                      <Td align="right" className="text-ink-100">
                        {formatMoney(value, 'USD', { compact: true })}
                      </Td>
                    </Row>
                  ))}
                  <Row>
                    <Td className="text-ink-300">Exit equity value</Td>
                    <Td align="right" className="font-medium text-ink-50">
                      {formatMoney(r.exit_equity_value, 'USD', { compact: true })}
                    </Td>
                  </Row>
                  <Row>
                    <Td className="text-ink-300">Remaining debt</Td>
                    <Td align="right" className="text-ink-200">
                      {formatMoney(r.remaining_debt, 'USD', { compact: true })}
                    </Td>
                  </Row>
                </tbody>
              </Table>
              <div className="mt-3">
                <Chart
                  height={220}
                  data={[
                    {
                      type: 'bar',
                      name: 'Contribution',
                      x: ['Debt paydown', 'EBITDA growth', 'Multiple expansion'],
                      y: [r.debt_paydown, r.ebitda_growth_contribution, r.multiple_expansion_contribution],
                      marker: { color: [CHART_PALETTE[0], CHART_PALETTE[1], CHART_PALETTE[3]] },
                    },
                  ]}
                  layout={{ showlegend: false, yaxis: { title: { text: 'USD' } } }}
                />
              </div>
            </Panel>
          </div>

          <Panel
            title="Invariants"
            subtitle="Identities the engine checks before reporting returns"
            actions={
              <Badge tone={result?.passed ? 'positive' : 'negative'}>
                {result?.passed ? 'passed' : 'failed'}
              </Badge>
            }
          >
            <Table>
              <thead>
                <tr>
                  <Th>Check</Th>
                  <Th>Status</Th>
                  <Th>Meaning</Th>
                </tr>
              </thead>
              <tbody>
                <Row>
                  <Td className="text-ink-100">sources_equal_uses</Td>
                  <Td>
                    <Badge
                      tone={result?.invariants?.sources_equal_uses ? 'positive' : 'negative'}
                    >
                      {result?.invariants?.sources_equal_uses ? 'pass' : 'fail'}
                    </Badge>
                  </Td>
                  <Td className="text-ink-400">Financing raised equals total uses of funds</Td>
                </Row>
                <Row>
                  <Td className="text-ink-100">debt_reconciles</Td>
                  <Td>
                    <Badge tone={result?.invariants?.debt_reconciles ? 'positive' : 'negative'}>
                      {result?.invariants?.debt_reconciles ? 'pass' : 'fail'}
                    </Badge>
                  </Td>
                  <Td className="text-ink-400">
                    Opening + draws − repayments − PIK = closing, per tranche
                  </Td>
                </Row>
                <Row>
                  <Td className="text-ink-100">interest_converged</Td>
                  <Td>
                    <Badge tone={result?.invariants?.interest_converged ? 'positive' : 'negative'}>
                      {result?.invariants?.interest_converged ? 'pass' : 'fail'}
                    </Badge>
                  </Td>
                  <Td className="text-ink-400">
                    Fixed-point iteration converged in{' '}
                    <span className="tnum">{String(result?.invariants?.iterations ?? '—')}</span> iteration(s)
                  </Td>
                </Row>
              </tbody>
            </Table>
          </Panel>

          <Panel title="Debt schedule" subtitle="Per year, per tranche">
            <div className="max-h-[420px] overflow-y-auto">
              <Table>
                <thead>
                  <tr>
                    <Th>Yr</Th>
                    <Th>Tranche</Th>
                    <Th align="right">Opening</Th>
                    <Th align="right">Draw</Th>
                    <Th align="right">Mandatory</Th>
                    <Th align="right">Optional</Th>
                    <Th align="right">Cash int.</Th>
                    <Th align="right">PIK int.</Th>
                    <Th align="right">Closing</Th>
                  </tr>
                </thead>
                <tbody>
                  {r.schedule.map((row, i) => (
                    <Row key={`${row.year}-${row.tranche}-${i}`}>
                      <Td className="tnum text-ink-400">{row.year}</Td>
                      <Td className="text-ink-200">{row.tranche}</Td>
                      <Td align="right" className="text-ink-300">
                        {formatMoney(row.opening, 'USD', { compact: true })}
                      </Td>
                      <Td align="right" className="text-ink-300">
                        {formatMoney(row.draw, 'USD', { compact: true })}
                      </Td>
                      <Td align="right" className="text-ink-300">
                        {formatMoney(row.mandatory_repay, 'USD', { compact: true })}
                      </Td>
                      <Td align="right" className="text-ink-300">
                        {formatMoney(row.optional_repay, 'USD', { compact: true })}
                      </Td>
                      <Td align="right" className="text-ink-300">
                        {formatMoney(row.interest_cash, 'USD', { compact: true })}
                      </Td>
                      <Td
                        align="right"
                        className={row.interest_pik > 0 ? 'text-warn-400' : 'text-ink-500'}
                      >
                        {formatMoney(row.interest_pik, 'USD', { compact: true })}
                      </Td>
                      <Td align="right" className="font-medium text-ink-100">
                        {formatMoney(row.closing, 'USD', { compact: true })}
                      </Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
            </div>
          </Panel>

          <NoticeBar tone="warn">
            Defaults shown above are illustrative starting assumptions for the interface, not market data. Change
            them to match your own underwriting; every figure in the result is recomputed from them.
          </NoticeBar>
        </>
      )}

      {sens && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Entry × Exit multiple — IRR" subtitle="Sponsor IRR across entry and exit EV/EBITDA multiples">
            <Table>
              <thead>
                <tr>
                  <Th>Entry \ Exit</Th>
                  {sens.exit_multiples.map((xm) => (
                    <Th key={xm} align="right">{xm.toFixed(1)}x</Th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sens.entry_multiples.map((em, rIdx) => (
                  <Row key={em}>
                    <Td className="font-medium text-ink-200">{em.toFixed(1)}x</Td>
                    {sens.irr_grid[rIdx].map((val, cIdx) => (
                      <Td key={cIdx} align="right" className={(val ?? 0) >= 0.2 ? 'text-pos-400' : 'text-ink-200'}>
                        {val === null ? '—' : formatPct(val)}
                      </Td>
                    ))}
                  </Row>
                ))}
              </tbody>
            </Table>
          </Panel>

          <Panel title="Holding period sensitivity" subtitle="IRR and MOIC by exit year">
            <Table>
              <thead>
                <tr>
                  <Th>Exit year</Th>
                  <Th align="right">IRR</Th>
                  <Th align="right">MOIC</Th>
                </tr>
              </thead>
              <tbody>
                {sens.holding_period_sensitivity.map((h) => (
                  <Row key={h.exit_year}>
                    <Td className="text-ink-200">Year {h.exit_year}</Td>
                    <Td align="right" className="text-ink-100">{formatPct(h.irr)}</Td>
                    <Td align="right" className="text-ink-100">{formatX(h.moic)}</Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          </Panel>
        </div>
      )}
    </div>
  )
}
