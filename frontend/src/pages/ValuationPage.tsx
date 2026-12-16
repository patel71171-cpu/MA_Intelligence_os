import { useState } from 'react'
import { DealPicker, RequireDeal } from '../deals/DealPicker'
import { useDeals } from '../deals/DealContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import type { ModelRun } from '../lib/types'
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  Grid,
  Input,
  KpiTile,
  NoticeBar,
  Panel,
  Row,
  Select,
  Spinner,
  Table,
  Td,
  Th,
} from '../components/ui'
import { Chart, CHART_PALETTE } from '../components/Chart'
import { formatMoney, formatNumber, formatPct } from '../lib/format'

interface DcfOutputs {
  wacc: number | null
  pv_explicit_fcff: number | null
  terminal_value_gordon: number | null
  terminal_value_exit: number | null
  enterprise_value_gordon: number | null
  enterprise_value_exit: number | null
  equity_value_gordon: number | null
  equity_value_exit: number | null
  implied_price_gordon: number | null
  implied_price_exit: number | null
  net_debt: number | null
  shares_diluted: number | null
  fcff_by_year: (number | null)[]
  discount_factors: (number | null)[]
}

interface DcfResponse {
  method: string
  outputs: DcfOutputs
  model_run: ModelRun
}

interface FootballFieldRange {
  method: string
  low: number | null
  high: number | null
  basis: string
  is_assumption: boolean
  disclosed_low?: number | null
  disclosed_high?: number | null
  overlap_pct?: number | null
}

interface FootballField {
  deal_id: string
  currency: string
  offer_price: number | null
  ranges: FootballFieldRange[]
  unavailable: string[]
}

interface PrecedentRow {
  date: string
  acquirer: string
  target: string
  ev: number | null
  ev_revenue: number | null
  ev_ebitda: number | null
  source: string
}

interface PrecedentsResponse {
  transactions: PrecedentRow[]
  stats: Record<string, Record<string, number>>
  note: string
}

interface DcfForm {
  risk_free_rate: number
  beta: number
  equity_risk_premium: number
  pretax_cost_of_debt: number
  tax_rate: number
  market_cap: number
  total_debt: number
  terminal_growth: number
  exit_ev_ebitda: number
  n_years: number
  mid_year_convention: boolean
}

const DEFAULT_FORM: DcfForm = {
  risk_free_rate: 0.043,
  beta: 1.15,
  equity_risk_premium: 0.055,
  pretax_cost_of_debt: 0.055,
  tax_rate: 0.24,
  market_cap: 70_000_000_000,
  total_debt: 12_000_000_000,
  terminal_growth: 0.025,
  exit_ev_ebitda: 28,
  n_years: 5,
  mid_year_convention: true,
}

function num(v: string): number {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

export function ValuationPage() {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-edge-800 pb-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] font-bold tracking-[0.14em] text-amber-400">VALN &lt;GO&gt;</span>
            <h1 className="text-lg font-bold tracking-tight text-ink-50">Valuation &amp; Fairness Range</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[12px] text-ink-400">
            Discounted cash flow (WACC &amp; terminal), valuation football field, trading comps, precedents &amp; reverse DCF.
          </p>
        </div>
      </div>

      <DealPicker />

      <RequireDeal>
        <ValuationBody />
      </RequireDeal>
    </div>
  )
}

function ValuationBody() {
  const { current } = useDeals()
  const [form, setForm] = useState<DcfForm>(DEFAULT_FORM)
  const [result, setResult] = useState<DcfResponse | null>(null)

  const dcf = useMutation(async () => {
    const body = {
      method: 'dcf',
      ...form,
      mid_year_convention: form.mid_year_convention,
    }
    return await api.post<DcfResponse>('/api/v1/valuation/dcf', body, { deal_id: current!.id })
  })

  const field = useAsync<FootballField>(
    () => api.post<FootballField>('/api/v1/valuation/football-field', undefined, { deal_id: current!.id }),
    [current?.id],
    Boolean(current),
  )

  const precedents = useAsync<PrecedentsResponse>(
    () => api.get<PrecedentsResponse>('/api/v1/valuation/precedents'),
    [],
  )

  const [compsForm, setCompsForm] = useState({
    target_revenue_ltm: 2_300_000_000,
    target_ebitda_ltm: 900_000_000,
    target_net_income_ltm: 550_000_000,
    target_net_debt: 500_000_000,
    target_shares_diluted: 87_000_000,
    peers: [
      { ticker: 'CDNS', name: 'Cadence Design', share_price: 295, shares_diluted: 272_000_000, total_debt: 650_000_000, cash: 1_000_000_000, revenue_ltm: 4_100_000_000, ebitda_ltm: 1_500_000_000, net_income_ltm: 1_050_000_000 },
      { ticker: 'PTC', name: 'PTC Inc', share_price: 175, shares_diluted: 120_000_000, total_debt: 2_000_000_000, cash: 300_000_000, revenue_ltm: 2_200_000_000, ebitda_ltm: 800_000_000, net_income_ltm: 380_000_000 },
      { ticker: 'ADSK', name: 'Autodesk', share_price: 245, shares_diluted: 215_000_000, total_debt: 2_300_000_000, cash: 2_100_000_000, revenue_ltm: 5_500_000_000, ebitda_ltm: 1_900_000_000, net_income_ltm: 950_000_000 },
    ],
  })
  const [compsResult, setCompsResult] = useState<{
    outputs: {
      peers: { ticker: string; name: string; enterprise_value: number; ev_revenue_ltm: number | null; ev_ebitda_ltm: number | null; pe_ltm: number | null }[]
      implied_prices: Record<string, number>
    }
  } | null>(null)
  const compsMut = useMutation(async () => {
    const res = await api.post<{ outputs: { peers: { ticker: string; name: string; enterprise_value: number; ev_revenue_ltm: number | null; ev_ebitda_ltm: number | null; pe_ltm: number | null }[]; implied_prices: Record<string, number> } }>('/api/v1/valuation/comps', compsForm, { deal_id: current!.id })
    setCompsResult(res)
    await field.reload()
    return res
  })

  const [revDcfForm, setRevDcfForm] = useState({
    target_share_price: 390,
    base_revenue: 2_270_000_000,
    ebit_margin: 0.35,
    tax_rate: 0.24,
    da_pct_revenue: 0.04,
    capex_pct_revenue: 0.03,
    nwc_pct_revenue: 0.02,
    wacc: 0.095,
    terminal_growth: 0.03,
    n_years: 5,
    net_debt: -600_000_000,
    shares_diluted: 87_000_000,
    annual_synergies_pretax: 250_000_000,
    integration_cost_pv: 300_000_000,
  })
  const [revDcfResult, setRevDcfResult] = useState<{
    outputs: {
      bracketed: boolean
      implied_revenue_growth: number | null
      standalone_ev_at_implied: number
      pv_net_synergies: number
      synergy_adjusted_ev: number
      synergy_adjusted_price: number
    }
  } | null>(null)
  const revDcfMut = useMutation(async () => {
    const res = await api.post<{ outputs: { bracketed: boolean; implied_revenue_growth: number | null; standalone_ev_at_implied: number; pv_net_synergies: number; synergy_adjusted_ev: number; synergy_adjusted_price: number } }>('/api/v1/valuation/reverse-dcf', revDcfForm, { deal_id: current!.id })
    setRevDcfResult(res)
    await field.reload()
    return res
  })

  const isHistorical = current?.mode === 'historical'

  return (
    <div className="space-y-4">
      <Grid cols={4}>
        <KpiTile
          label="Offer Price / Share"
          value={formatMoney(field.data?.offer_price ?? null, field.data?.currency ?? 'USD', { decimals: 2 })}
          sub={field.data ? `${field.data.ranges.length} valuation bands` : 'Benchmark offer'}
          tone="warn"
        />
        <KpiTile
          label="DCF Implied Price"
          value={formatMoney(result?.outputs.implied_price_gordon ?? null, 'USD', { decimals: 2 })}
          sub={result ? `Exit: ${formatMoney(result.outputs.implied_price_exit, 'USD', { decimals: 2 })}` : 'Run DCF to compute'}
          tone="positive"
        />
        <KpiTile
          label="WACC"
          value={formatPct(result?.outputs.wacc ?? null, { decimals: 2 })}
          sub={`Term growth: ${formatPct(form.terminal_growth, { decimals: 1 })} · Exit ${form.exit_ev_ebitda}x`}
          tone="neutral"
        />
        <KpiTile
          label="DCF Enterprise Value"
          value={formatMoney(result?.outputs.enterprise_value_gordon ?? null, 'USD', { compact: true })}
          sub={result ? `Exit EV: ${formatMoney(result.outputs.enterprise_value_exit, 'USD', { compact: true })}` : `${precedents.data?.transactions.length ?? 0} precedents loaded`}
          tone="neutral"
        />
      </Grid>

      {!isHistorical && (
        <NoticeBar tone="warn">
          <strong>{current?.name}</strong> is hypothetical, so the football field is unavailable: it is built from
          the committed SEC fixture for the benchmark deals. The DCF below runs against the fixture's target
          statements, and the precedent table is independent of the deal.
        </NoticeBar>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel
          title="DCF assumptions"
          subtitle="FCFF model; both Gordon growth and exit-multiple terminals are computed"
          className="lg:col-span-1"
          actions={
            <Button
              size="sm"
              variant="primary"
              disabled={dcf.pending}
              onClick={async () => {
                const res = await dcf.run()
                if (res) setResult(res)
              }}
            >
              {dcf.pending ? 'Running…' : 'Run DCF'}
            </Button>
          }
        >
          <div className="grid grid-cols-2 gap-3">
            <Field label="Risk-free rate" hint="annual">
              <Input
                type="number"
                step="0.001"
                value={form.risk_free_rate}
                onChange={(e) => setForm({ ...form, risk_free_rate: num(e.target.value) })}
              />
            </Field>
            <Field label="Beta">
              <Input
                type="number"
                step="0.01"
                value={form.beta}
                onChange={(e) => setForm({ ...form, beta: num(e.target.value) })}
              />
            </Field>
            <Field label="Equity risk premium" hint="annual">
              <Input
                type="number"
                step="0.001"
                value={form.equity_risk_premium}
                onChange={(e) => setForm({ ...form, equity_risk_premium: num(e.target.value) })}
              />
            </Field>
            <Field label="Pre-tax cost of debt" hint="annual">
              <Input
                type="number"
                step="0.001"
                value={form.pretax_cost_of_debt}
                onChange={(e) => setForm({ ...form, pretax_cost_of_debt: num(e.target.value) })}
              />
            </Field>
            <Field label="Tax rate">
              <Input
                type="number"
                step="0.01"
                value={form.tax_rate}
                onChange={(e) => setForm({ ...form, tax_rate: num(e.target.value) })}
              />
            </Field>
            <Field label="Market cap" hint="USD">
              <Input
                type="number"
                step="1e6"
                value={form.market_cap}
                onChange={(e) => setForm({ ...form, market_cap: num(e.target.value) })}
              />
            </Field>
            <Field label="Total debt" hint="USD">
              <Input
                type="number"
                step="1e6"
                value={form.total_debt}
                onChange={(e) => setForm({ ...form, total_debt: num(e.target.value) })}
              />
            </Field>
            <Field label="Terminal growth">
              <Input
                type="number"
                step="0.001"
                value={form.terminal_growth}
                onChange={(e) => setForm({ ...form, terminal_growth: num(e.target.value) })}
              />
            </Field>
            <Field label="Exit EV/EBITDA">
              <Input
                type="number"
                step="0.5"
                value={form.exit_ev_ebitda}
                onChange={(e) => setForm({ ...form, exit_ev_ebitda: num(e.target.value) })}
              />
            </Field>
            <Field label="Forecast years">
              <Select
                value={form.n_years}
                onChange={(e) => setForm({ ...form, n_years: Number(e.target.value) })}
              >
                {[3, 4, 5, 6, 7, 8, 9, 10].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </Select>
            </Field>
            <label className="col-span-2 flex items-center gap-2 text-[11.5px] text-ink-300">
              <input
                type="checkbox"
                checked={form.mid_year_convention}
                onChange={(e) => setForm({ ...form, mid_year_convention: e.target.checked })}
                className="accent-accent-500"
              />
              Mid-year discounting convention
            </label>
          </div>
          {dcf.error && <div className="mt-3"><ErrorBanner message={dcf.error} /></div>}
        </Panel>

        <Panel
          title="DCF result"
          subtitle="Persisted as a versioned model run"
          className="lg:col-span-2"
          actions={result && <Badge tone="purple">run {result.model_run.model_kind}</Badge>}
        >
          {!result ? (
            <p className="py-6 text-center text-[12px] text-ink-500">
              Set your assumptions and run the DCF. Nothing is shown before the engine returns.
            </p>
          ) : (
            <>
              <Grid cols={4}>
                <KpiTile label="WACC" value={formatPct(result.outputs.wacc)} sub="discount rate" />
                <KpiTile
                  label="EV — Gordon"
                  value={formatMoney(result.outputs.enterprise_value_gordon, 'USD', { compact: true })}
                  sub={`g ${formatPct(form.terminal_growth)}`}
                />
                <KpiTile
                  label="EV — exit multiple"
                  value={formatMoney(result.outputs.enterprise_value_exit, 'USD', { compact: true })}
                  sub={`${form.exit_ev_ebitda}x EBITDA`}
                />
                <KpiTile
                  label="Implied price"
                  value={formatMoney(result.outputs.implied_price_gordon, 'USD')}
                  sub={`exit: ${formatMoney(result.outputs.implied_price_exit, 'USD')}`}
                />
              </Grid>
              <div className="mt-3">
                <Chart
                  height={260}
                  data={[
                    {
                      type: 'bar',
                      name: 'FCFF',
                      x: result.outputs.fcff_by_year.map((_, i) => `Yr ${i + 1}`),
                      y: result.outputs.fcff_by_year,
                      marker: { color: CHART_PALETTE[0] },
                    },
                    {
                      type: 'bar',
                      name: 'Discount factor (scaled)',
                      x: result.outputs.discount_factors.map((_, i) => `Yr ${i + 1}`),
                      y: result.outputs.discount_factors,
                      marker: { color: CHART_PALETTE[7] },
                      yaxis: 'y2',
                    },
                  ]}
                  layout={{
                    barmode: 'group',
                    yaxis2: { overlaying: 'y', side: 'right', showgrid: false, visible: false },
                    legend: { orientation: 'h', y: 1.14 },
                  }}
                  caption="Free cash flow to the firm by forecast year, with the discount factor applied on the secondary axis."
                />
              </div>
              <div className="mt-2 flex flex-wrap gap-4 text-[11px] text-ink-500">
                <span>PV of explicit FCFF: {formatMoney(result.outputs.pv_explicit_fcff, 'USD', { compact: true })}</span>
                <span>Net debt: {formatMoney(result.outputs.net_debt, 'USD', { compact: true })}</span>
                <span>Diluted shares: {formatNumber(result.outputs.shares_diluted)}</span>
                <span>Equity (Gordon): {formatMoney(result.outputs.equity_value_gordon, 'USD', { compact: true })}</span>
              </div>
            </>
          )}
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Football field"
          subtitle="Reproduced advisor ranges against the offer price"
        >
          {field.loading ? (
            <Spinner label="Loading valuation ranges" />
          ) : field.error ? (
            <ErrorBanner message={field.error} onRetry={field.reload} />
          ) : !field.data || field.data.ranges.length === 0 ? (
            <EmptyState
              title="No ranges available"
              hint="Ranges are produced only where the underlying engine returned them; absent methods are reported as unavailable rather than zero-filled."
            />
          ) : (
            <>
              <Chart
                height={Math.max(220, field.data.ranges.length * 46 + 90)}
                data={[
                  {
                    type: 'bar',
                    orientation: 'h',
                    name: 'Range low → high',
                    base: field.data.ranges.map((r) => r.low ?? 0),
                    x: field.data.ranges.map((r) => ((r.high ?? 0) - (r.low ?? 0))),
                    y: field.data.ranges.map((r) => r.method),
                    marker: { color: CHART_PALETTE[0], opacity: 0.85 },
                    customdata: field.data.ranges.map((r) => [
                      r.basis,
                      r.overlap_pct ?? null,
                      r.disclosed_low ?? null,
                      r.disclosed_high ?? null,
                    ]),
                    hovertemplate:
                      '%{y}<br>low %{base:.2f} → high %{x:.2f}<br>basis: %{customdata[0]}' +
                      '<br>overlap: %{customdata[1]}%<extra></extra>',
                  },
                  {
                    type: 'scatter',
                    mode: 'lines',
                    name: 'Offer price',
                    x: [0, 0],
                    y: ['Offer', 'Offer'],
                    line: { color: '#f59e0b', width: 2, dash: 'dot' },
                    showlegend: true,
                  },
                ]}
                layout={{
                  barmode: 'overlay',
                  xaxis: { title: { text: field.data.currency }, zeroline: false },
                  yaxis: { automargin: true, categoryorder: 'array', categoryarray: field.data.ranges.map((r) => r.method).reverse() },
                }}
                caption={`Offer price: ${
                  field.data.offer_price === null ? '—' : formatMoney(field.data.offer_price, 'USD')
                }. Ranges marked as reproduced from disclosed advisor analyses.`}
              />
              {field.data.unavailable.length > 0 && (
                <div className="mt-2 rounded border border-ink-700 bg-ink-900 px-3 py-2 text-[11px] text-ink-500">
                  <span className="font-medium text-ink-400">Unavailable: </span>
                  {field.data.unavailable.join('; ')}
                </div>
              )}
            </>
          )}
        </Panel>

        <Panel title="Precedent transactions" subtitle="Curated software M&A set with citations">
          {precedents.loading ? (
            <Spinner label="Loading precedents" />
          ) : precedents.error ? (
            <ErrorBanner message={precedents.error} onRetry={precedents.reload} />
          ) : (
            <>
              <div className="max-h-[300px] overflow-y-auto">
                <Table>
                  <thead>
                    <tr>
                      <Th>Date</Th>
                      <Th>Acquirer</Th>
                      <Th>Target</Th>
                      <Th align="right">EV ($m)</Th>
                      <Th align="right">EV/Rev</Th>
                      <Th align="right">EV/EBITDA</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {(precedents.data?.transactions ?? []).map((p, i) => (
                      <Row key={`${p.acquirer}-${p.target}-${i}`}>
                        <Td className="text-ink-400">{p.date}</Td>
                        <Td className="text-ink-100">{p.acquirer}</Td>
                        <Td className="text-ink-200">{p.target}</Td>
                        <Td align="right" className="text-ink-200">
                          {formatNumber(p.ev, 0)}
                        </Td>
                        <Td align="right" className="text-ink-200">
                          {p.ev_revenue === null ? '—' : `${formatNumber(p.ev_revenue, 1)}x`}
                        </Td>
                        <Td align="right" className="text-ink-200">
                          {p.ev_ebitda === null ? '—' : `${formatNumber(p.ev_ebitda, 1)}x`}
                        </Td>
                      </Row>
                    ))}
                  </tbody>
                </Table>
              </div>

              {precedents.data && Object.keys(precedents.data.stats).length > 0 && (
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  {Object.entries(precedents.data.stats).map(([metric, stats]) => (
                    <div key={metric} className="rounded border border-ink-700 bg-ink-900 p-3">
                      <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-wider text-ink-400">
                        {metric.replace(/_/g, ' ')}
                      </div>
                      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11.5px]">
                        {Object.entries(stats).map(([k, v]) => (
                          <span key={k} className="text-ink-400">
                            {k}:{' '}
                            <span className="tnum text-ink-100">
                              {typeof v === 'number' ? formatNumber(v, 2) : String(v)}
                            </span>
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              <p className="mt-2 text-[11px] text-ink-500">{precedents.data?.note}</p>
            </>
          )}
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Comparable company analysis"
          subtitle="Trading multiples across peer set → implied target share price"
          actions={
            <Button size="sm" variant="primary" disabled={compsMut.pending} onClick={() => void compsMut.run()}>
              {compsMut.pending ? 'Computing…' : 'Run Comps'}
            </Button>
          }
        >
          <div className="grid grid-cols-3 gap-2 mb-3">
            <Field label="Target Rev (LTM)">
              <Input type="number" step="1e6" value={compsForm.target_revenue_ltm} onChange={(e) => setCompsForm({ ...compsForm, target_revenue_ltm: num(e.target.value) })} />
            </Field>
            <Field label="Target EBITDA (LTM)">
              <Input type="number" step="1e6" value={compsForm.target_ebitda_ltm} onChange={(e) => setCompsForm({ ...compsForm, target_ebitda_ltm: num(e.target.value) })} />
            </Field>
            <Field label="Target Shares">
              <Input type="number" step="1e6" value={compsForm.target_shares_diluted} onChange={(e) => setCompsForm({ ...compsForm, target_shares_diluted: num(e.target.value) })} />
            </Field>
          </div>
          {compsMut.error && <ErrorBanner message={compsMut.error} />}
          {compsResult && (
            <div className="space-y-3">
              <Table>
                <thead>
                  <tr>
                    <Th>Peer</Th>
                    <Th align="right">EV</Th>
                    <Th align="right">EV/Rev</Th>
                    <Th align="right">EV/EBITDA</Th>
                    <Th align="right">P/E</Th>
                  </tr>
                </thead>
                <tbody>
                  {compsResult.outputs.peers.map((p) => (
                    <Row key={p.ticker}>
                      <Td className="text-ink-100">{p.ticker}</Td>
                      <Td align="right">{formatMoney(p.enterprise_value, 'USD', { compact: true })}</Td>
                      <Td align="right">{p.ev_revenue_ltm ? `${formatNumber(p.ev_revenue_ltm, 1)}x` : '—'}</Td>
                      <Td align="right">{p.ev_ebitda_ltm ? `${formatNumber(p.ev_ebitda_ltm, 1)}x` : '—'}</Td>
                      <Td align="right">{p.pe_ltm ? `${formatNumber(p.pe_ltm, 1)}x` : '—'}</Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
              <div className="grid grid-cols-3 gap-2">
                <KpiTile label="Implied (EV/Rev med)" value={formatMoney(compsResult.outputs.implied_prices.ev_revenue_median, 'USD')} />
                <KpiTile label="Implied (EV/EBITDA med)" value={formatMoney(compsResult.outputs.implied_prices.ev_ebitda_median, 'USD')} />
                <KpiTile label="Implied (P/E med)" value={formatMoney(compsResult.outputs.implied_prices.pe_median, 'USD')} />
              </div>
            </div>
          )}
        </Panel>

        <Panel
          title="Reverse DCF & synergy-adjusted value"
          subtitle="Implied revenue growth priced into offer + PV of net synergies"
          actions={
            <Button size="sm" variant="primary" disabled={revDcfMut.pending} onClick={() => void revDcfMut.run()}>
              {revDcfMut.pending ? 'Solving…' : 'Solve Reverse DCF'}
            </Button>
          }
        >
          <div className="grid grid-cols-3 gap-2 mb-3">
            <Field label="Target / Offer price">
              <Input type="number" value={revDcfForm.target_share_price} onChange={(e) => setRevDcfForm({ ...revDcfForm, target_share_price: num(e.target.value) })} />
            </Field>
            <Field label="WACC">
              <Input type="number" step="0.005" value={revDcfForm.wacc} onChange={(e) => setRevDcfForm({ ...revDcfForm, wacc: num(e.target.value) })} />
            </Field>
            <Field label="Annual synergies">
              <Input type="number" step="1e6" value={revDcfForm.annual_synergies_pretax} onChange={(e) => setRevDcfForm({ ...revDcfForm, annual_synergies_pretax: num(e.target.value) })} />
            </Field>
          </div>
          {revDcfMut.error && <ErrorBanner message={revDcfMut.error} />}
          {revDcfResult && (
            <Grid cols={3}>
              <KpiTile
                label="Implied rev growth"
                value={revDcfResult.outputs.bracketed ? formatPct(revDcfResult.outputs.implied_revenue_growth) : 'Unbracketed'}
                sub="CAGR to justify price"
              />
              <KpiTile
                label="PV of net synergies"
                value={formatMoney(revDcfResult.outputs.pv_net_synergies, 'USD', { compact: true })}
                sub="After-tax perpetuity less cost"
              />
              <KpiTile
                label="Synergy-adj. price"
                value={formatMoney(revDcfResult.outputs.synergy_adjusted_price, 'USD')}
                sub={`EV ${formatMoney(revDcfResult.outputs.synergy_adjusted_ev, 'USD', { compact: true })}`}
              />
            </Grid>
          )}
        </Panel>
      </div>
    </div>
  )
}
