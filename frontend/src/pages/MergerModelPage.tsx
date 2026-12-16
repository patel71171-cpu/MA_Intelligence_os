import { useState } from 'react'
import { DealPicker, RequireDeal } from '../deals/DealPicker'
import { useDeals } from '../deals/DealContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import type { BundleResponse, BundleSummary, GridData } from '../lib/types'
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  Grid,
  Input,
  KpiTile,
  Panel,
  Row,
  Spinner,
  Table,
  Td,
  Th,
} from '../components/ui'
import { Chart, CHART_PALETTE } from '../components/Chart'
import { formatMoney, formatNumber, formatPct, formatSignedPct, humanize } from '../lib/format'

type Tab = 'consideration' | 'sources' | 'ppa' | 'accretion' | 'statements' | 'sensitivity' | 'fairness'

const TABS: { id: Tab; label: string }[] = [
  { id: 'consideration', label: 'Consideration' },
  { id: 'sources', label: 'Sources & Uses' },
  { id: 'ppa', label: 'Purchase price allocation' },
  { id: 'accretion', label: 'Accretion / dilution' },
  { id: 'statements', label: 'Pro Forma IS / BS / CF' },
  { id: 'sensitivity', label: 'Sensitivity' },
  { id: 'fairness', label: 'Fairness & precedents' },
]

function MoneyRows({ data, currency = 'USD' }: { data: Record<string, number | boolean | null>; currency?: string }) {
  const entries = Object.entries(data)
  return (
    <Table>
      <thead>
        <tr>
          <Th>Line item</Th>
          <Th align="right">Amount</Th>
          <Th align="right">Share</Th>
        </tr>
      </thead>
      <tbody>
        {entries.map(([k, v]) => {
          if (typeof v === 'boolean') {
            return (
              <Row key={k}>
                <Td className="text-ink-200">{k.replace(/_/g, ' ')}</Td>
                <Td align="right" colSpan={2} className={v ? 'text-pos-400' : 'text-neg-400'}>
                  {v ? 'balances' : 'does not balance'}
                </Td>
              </Row>
            )
          }
          const total = entries
            .filter(([, x]) => typeof x === 'number')
            .reduce((s, [, x]) => s + (x as number), 0)
          const share = typeof v === 'number' && total !== 0 ? v / total : null
          return (
            <Row key={k}>
              <Td className="text-ink-200">{k.replace(/_/g, ' ')}</Td>
              <Td align="right" className="text-ink-100">
                {formatMoney(v as number, currency)}
              </Td>
              <Td align="right" className="text-ink-400">
                {share === null ? '—' : formatPct(share)}
              </Td>
            </Row>
          )
        })}
      </tbody>
    </Table>
  )
}

function StatementTable({
  title,
  periods,
  rows,
  currency,
}: {
  title: string
  periods: string[]
  rows: Record<string, (number | null)[]>
  currency: string
}) {
  const entries = Object.entries(rows)
  if (entries.length === 0) return null
  return (
    <Panel title={title}>
      <Table>
        <thead>
          <tr>
            <Th>Line item</Th>
            {periods.map((p) => (
              <Th key={p} align="right">
                {p}
              </Th>
            ))}
          </tr>
        </thead>
        <tbody>
          {entries.map(([k, vals]) => (
            <Row key={k}>
              <Td className="text-ink-200">{humanize(k)}</Td>
              {periods.map((p, idx) => (
                <Td key={p} align="right" className="tnum text-ink-100">
                  {k.includes('eps') ? formatMoney(vals[idx], currency) : formatMoney(vals[idx], currency, { compact: true })}
                </Td>
              ))}
            </Row>
          ))}
        </tbody>
      </Table>
    </Panel>
  )
}

function GridChart({ grid, currency }: { grid: GridData; currency: string }) {
  const traces = grid.row_values.map((rv, i) => ({
    type: 'scatter' as const,
    mode: 'lines' as const,
    name: `${grid.row_label} ${formatNumber(rv, 0)}`,
    x: grid.col_values,
    y: grid.values[i],
    line: { color: CHART_PALETTE[i % CHART_PALETTE.length], width: 2 },
  }))

  return (
    <Chart
      height={320}
      data={traces}
      layout={{
        xaxis: { title: { text: grid.col_label } },
        yaxis: { title: { text: currency } },
        hovermode: 'x unified',
      }}
      caption={`${grid.row_label} (lines) against ${grid.col_label} (x-axis).`}
    />
  )
}

export function MergerModelPage() {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-edge-800 pb-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] font-bold tracking-[0.14em] text-amber-400">MRGR &lt;GO&gt;</span>
            <h1 className="text-lg font-bold tracking-tight text-ink-50">Merger Model &amp; Pro Forma Engine</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[12px] text-ink-400">
            Editable deal consideration, financing mix, purchase accounting, pro forma IS/BS/CF and accretion/dilution.
          </p>
        </div>
      </div>

      <DealPicker />

      <RequireDeal>
        <MergerBody />
      </RequireDeal>
    </div>
  )
}

function MergerBody() {
  const { current } = useDeals()
  const [tab, setTab] = useState<Tab>('consideration')
  const [editing, setEditing] = useState(false)
  const [overrideBundle, setOverrideBundle] = useState<BundleSummary | null>(null)
  const [form, setForm] = useState({
    cash_per_share: '100',
    exchange_ratio: '0.25',
    reference_acquirer_price: '160',
    premium_reference_price: '110',
    target_shares: '100000000',
    new_debt: '6000000000',
    new_debt_rate: '0.055',
    cash_on_hand_used: '2000000000',
    synergy_run_rate: '250000000',
    intangible_step_up: '2000000000',
    marginal_tax_rate: '0.24',
  })

  const bundleRes = useAsync<BundleResponse>(
    () => api.get<BundleResponse>(`/api/v1/deals/${current?.id ?? ''}/bundle`),
    [current?.id],
    Boolean(current),
  )

  const runCustom = useMutation(async () => {
    const payload: Record<string, unknown> = {
      cash_per_share: Number(form.cash_per_share),
      exchange_ratio: Number(form.exchange_ratio),
      reference_acquirer_price: Number(form.reference_acquirer_price),
      premium_reference_price: Number(form.premium_reference_price),
      target_shares: Number(form.target_shares),
      new_debt: Number(form.new_debt),
      new_debt_rate: Number(form.new_debt_rate),
      cash_on_hand_used: Number(form.cash_on_hand_used),
      synergy_run_rate: Number(form.synergy_run_rate),
      intangible_step_up: Number(form.intangible_step_up),
      marginal_tax_rate: Number(form.marginal_tax_rate),
    }
    const res = await api.post<{ result: BundleSummary }>(`/api/v1/deals/${current!.id}/merger/run`, payload)
    setOverrideBundle(res.result)
    setEditing(false)
    return res
  })

  const b: BundleSummary | null = overrideBundle ?? bundleRes.data?.bundle ?? null
  const inv = bundleRes.data?.invariants ?? null
  const currency = current?.currency || 'USD'

  if (bundleRes.loading && !b) return <Spinner label="Loading engine bundle" />
  if (bundleRes.error && !b) return <ErrorBanner message={bundleRes.error} onRetry={bundleRes.reload} />

  const editPanel = (
    <Panel
      title="Edit deal structure & financing"
      subtitle="Recalculates consideration, Sources & Uses, PPA, Pro Forma IS/BS/CF and accretion/dilution"
      actions={
        <div className="flex gap-2">
          <Button size="sm" variant="ghost" onClick={() => setEditing((v) => !v)}>
            {editing ? 'Hide editor' : 'Edit structure'}
          </Button>
          {overrideBundle && (
            <Button size="sm" variant="secondary" onClick={() => setOverrideBundle(null)}>
              Reset to baseline
            </Button>
          )}
        </div>
      }
    >
      {editing && (
        <div className="space-y-3">
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="Cash / share">
              <Input type="number" value={form.cash_per_share} onChange={(e) => setForm({ ...form, cash_per_share: e.target.value })} />
            </Field>
            <Field label="Exchange ratio">
              <Input type="number" step="0.01" value={form.exchange_ratio} onChange={(e) => setForm({ ...form, exchange_ratio: e.target.value })} />
            </Field>
            <Field label="Acquirer share price">
              <Input type="number" value={form.reference_acquirer_price} onChange={(e) => setForm({ ...form, reference_acquirer_price: e.target.value })} />
            </Field>
            <Field label="Target unaffected price">
              <Input type="number" value={form.premium_reference_price} onChange={(e) => setForm({ ...form, premium_reference_price: e.target.value })} />
            </Field>
            <Field label="Target diluted shares">
              <Input type="number" value={form.target_shares} onChange={(e) => setForm({ ...form, target_shares: e.target.value })} />
            </Field>
            <Field label="New debt">
              <Input type="number" step="1e6" value={form.new_debt} onChange={(e) => setForm({ ...form, new_debt: e.target.value })} />
            </Field>
            <Field label="New debt rate">
              <Input type="number" step="0.001" value={form.new_debt_rate} onChange={(e) => setForm({ ...form, new_debt_rate: e.target.value })} />
            </Field>
            <Field label="Cash used">
              <Input type="number" step="1e6" value={form.cash_on_hand_used} onChange={(e) => setForm({ ...form, cash_on_hand_used: e.target.value })} />
            </Field>
            <Field label="Synergy run-rate">
              <Input type="number" step="1e6" value={form.synergy_run_rate} onChange={(e) => setForm({ ...form, synergy_run_rate: e.target.value })} />
            </Field>
            <Field label="Intangible step-up">
              <Input type="number" step="1e6" value={form.intangible_step_up} onChange={(e) => setForm({ ...form, intangible_step_up: e.target.value })} />
            </Field>
            <Field label="Marginal tax rate">
              <Input type="number" step="0.01" value={form.marginal_tax_rate} onChange={(e) => setForm({ ...form, marginal_tax_rate: e.target.value })} />
            </Field>
            <div className="flex items-end">
              <Button variant="primary" disabled={runCustom.pending} onClick={() => void runCustom.run()}>
                {runCustom.pending ? 'Recalculating…' : 'Recalculate model'}
              </Button>
            </div>
          </div>
          {runCustom.error && <ErrorBanner message={runCustom.error} />}
        </div>
      )}
    </Panel>
  )

  if (!b) {
    return (
      <div className="space-y-4">
        {editPanel}
        <EmptyState
          title="No merger model run yet"
          hint="Click 'Edit structure' above and press Recalculate model to build a full pro forma merger model for this hypothetical deal."
          action={
            <Button variant="primary" onClick={() => setEditing(true)}>
              Configure &amp; Run Merger Model
            </Button>
          }
        />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {editPanel}

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-ink-700 bg-ink-850 px-4 py-3">
        <span className="tnum text-[13px] font-medium text-ink-100">
          {b.acquirer.ticker} <span className="text-ink-500">→</span> {b.target.ticker}
        </span>
        <span className="text-[12px] text-ink-400">
          {b.acquirer.name} acquiring {b.target.name}
        </span>
        <Badge tone="neutral">{overrideBundle ? 'User-edited run' : bundleRes.data?.source}</Badge>
        <Badge tone="purple">engine {b.model_version}</Badge>
        {inv && (
          <Badge tone={inv.passed ? 'positive' : 'negative'}>
            {inv.results.length}/{inv.results.length} invariants
          </Badge>
        )}
      </div>

      <Grid cols={4}>
        <KpiTile
          label="Offer per share"
          value={formatMoney(b.consideration.total_per_share, currency)}
          sub={`cash ${formatMoney(b.consideration.cash_per_share, currency)} + stock ${formatMoney(b.consideration.stock_per_share_value, currency)}`}
        />
        <KpiTile
          label="Implied premium"
          value={formatPct(b.consideration.implied_premium_pct)}
          sub="over target unaffected price"
          tone="warn"
        />
        <KpiTile
          label="Goodwill"
          value={formatMoney(b.ppa.goodwill as number | null, currency, { compact: true })}
          sub={b.ppa.ties ? 'PPA ties' : 'PPA does not tie'}
          tone={b.ppa.ties ? 'positive' : 'negative'}
        />
        <KpiTile
          label="Breakeven synergies"
          value={formatMoney(b.sensitivity.breakeven_synergies, currency, { compact: true })}
          sub={
            b.sensitivity.breakeven_year_idx === null
              ? 'not reached in horizon'
              : `year index ${b.sensitivity.breakeven_year_idx}`
          }
        />
      </Grid>

      <div className="flex flex-wrap gap-1 border-b border-ink-700">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-3 py-2 text-[12.5px] transition-colors ${
              tab === t.id
                ? 'border-accent-500 font-medium text-ink-50'
                : 'border-transparent text-ink-400 hover:text-ink-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'consideration' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Consideration" subtitle="Per-share and aggregate deal value">
            <MoneyRows data={b.consideration} currency={currency} />
          </Panel>
          <Panel title="Accretion / dilution" subtitle="Pro forma EPS against acquirer standalone">
            {b.accretion.length === 0 ? (
              <p className="text-[12px] text-ink-500">No bridge periods available.</p>
            ) : (
              <>
                <Table>
                  <thead>
                    <tr>
                      <Th>Period</Th>
                      <Th align="right">Standalone EPS</Th>
                      <Th align="right">Pro forma EPS</Th>
                      <Th align="right">A / (D)</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {b.accretion.map((r) => (
                      <Row key={r.year}>
                        <Td className="text-ink-300">{r.year}</Td>
                        <Td align="right" className="text-ink-200">
                          {formatMoney(r.acquirer_standalone_eps, currency)}
                        </Td>
                        <Td align="right" className="text-ink-100">
                          {formatMoney(r.pro_forma_eps, currency)}
                        </Td>
                        <Td
                          align="right"
                          className={(r.accretion_dilution_pct ?? 0) >= 0 ? 'text-pos-400' : 'text-neg-400'}
                        >
                          {formatSignedPct(r.accretion_dilution_pct)}
                        </Td>
                      </Row>
                    ))}
                  </tbody>
                </Table>
                <div className="mt-3">
                  <Chart
                    height={240}
                    data={[
                      {
                        type: 'bar',
                        name: 'Accretion / (dilution) %',
                        x: b.accretion.map((r) => r.year),
                        y: b.accretion.map((r) => r.accretion_dilution_pct),
                        marker: {
                          color: b.accretion.map((r) =>
                            (r.accretion_dilution_pct ?? 0) >= 0 ? '#10b981' : '#f43f5e',
                          ),
                        },
                      },
                    ]}
                    layout={{
                      yaxis: { title: { text: '%' }, zeroline: true, zerolinecolor: '#475569' },
                      showlegend: false,
                    }}
                  />
                </div>
              </>
            )}
          </Panel>
        </div>
      )}

      {tab === 'sources' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel
            title="Sources"
            subtitle={`total ${formatMoney(b.sources_and_uses.total_sources, currency, { compact: true })}`}
          >
            <MoneyRows data={b.sources_and_uses.sources} currency={currency} />
          </Panel>
          <Panel
            title="Uses"
            subtitle={`total ${formatMoney(b.sources_and_uses.total_uses, currency, { compact: true })}`}
            actions={
              <Badge tone={b.sources_and_uses.balances ? 'positive' : 'negative'}>
                {b.sources_and_uses.balances ? 'balances' : 'imbalance'}
              </Badge>
            }
          >
            <MoneyRows data={b.sources_and_uses.uses} currency={currency} />
          </Panel>
        </div>
      )}

      {tab === 'ppa' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel
            title="Purchase price allocation"
            subtitle="ASC 805 / IFRS 3 walk from equity price to goodwill"
            actions={<Badge tone={b.ppa.ties ? 'positive' : 'negative'}>{b.ppa.ties ? 'ties' : 'does not tie'}</Badge>}
          >
            <MoneyRows data={b.ppa} currency={currency} />
          </Panel>
          <Panel title="Synergy cases" subtitle="Run-rate synergies and their effect on accretion">
            {(b.synergy_cases ?? []).length === 0 ? (
              <p className="text-[12px] text-ink-500">Single scenario modelled in edited run.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Case</Th>
                    <Th align="right">Run-rate</Th>
                    <Th align="right">Yr-1 A/(D)</Th>
                    <Th align="right">Final A/(D)</Th>
                    <Th>Source</Th>
                  </tr>
                </thead>
                <tbody>
                  {b.synergy_cases.map((c) => (
                    <Row key={c.name}>
                      <Td className="text-ink-100">{c.name}</Td>
                      <Td align="right" className="text-ink-200">
                        {formatMoney(c.run_rate_annual, currency, { compact: true })}
                      </Td>
                      <Td
                        align="right"
                        className={(c.accretion_by_year[0] ?? 0) >= 0 ? 'text-pos-400' : 'text-neg-400'}
                      >
                        {formatSignedPct(c.accretion_by_year[0])}
                      </Td>
                      <Td
                        align="right"
                        className={
                          (c.accretion_by_year[c.accretion_by_year.length - 1] ?? 0) >= 0
                            ? 'text-pos-400'
                            : 'text-neg-400'
                        }
                      >
                        {formatSignedPct(c.accretion_by_year[c.accretion_by_year.length - 1])}
                      </Td>
                      <Td>
                        <Badge tone={c.is_disclosed ? 'blue' : 'warn'}>
                          {c.is_disclosed ? 'disclosed' : 'modeled'}
                        </Badge>
                      </Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
            )}
          </Panel>
        </div>
      )}

      {tab === 'accretion' && (
        <Panel title="Periods" subtitle="EPS bridge periods">
          <Table>
            <thead>
              <tr>
                <Th>Period</Th>
                <Th align="right">Standalone EPS</Th>
                <Th align="right">Pro forma EPS</Th>
                <Th align="right">Pro forma net income</Th>
                <Th align="right">A / (D)</Th>
              </tr>
            </thead>
            <tbody>
              {b.accretion.map((r) => (
                <Row key={r.year}>
                  <Td className="text-ink-300">{r.year}</Td>
                  <Td align="right" className="text-ink-200">
                    {formatMoney(r.acquirer_standalone_eps, currency)}
                  </Td>
                  <Td align="right" className="text-ink-100">
                    {formatMoney(r.pro_forma_eps, currency)}
                  </Td>
                  <Td align="right" className="text-ink-200">
                    {formatMoney(r.pro_forma_net_income, currency, { compact: true })}
                  </Td>
                  <Td
                    align="right"
                    className={(r.accretion_dilution_pct ?? 0) >= 0 ? 'text-pos-400' : 'text-neg-400'}
                  >
                    {formatSignedPct(r.accretion_dilution_pct)}
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        </Panel>
      )}

      {tab === 'statements' && (
        <div className="space-y-4">
          <StatementTable
            title="Pro Forma Income Statement"
            periods={b.pf_periods ?? []}
            rows={b.pro_forma_is ?? {}}
            currency={currency}
          />
          <StatementTable
            title="Pro Forma Balance Sheet"
            periods={b.pf_periods ?? []}
            rows={b.pro_forma_bs ?? {}}
            currency={currency}
          />
          <StatementTable
            title="Pro Forma Cash Flow Summary"
            periods={b.pf_periods ?? []}
            rows={b.pro_forma_cf ?? {}}
            currency={currency}
          />
        </div>
      )}

      {tab === 'sensitivity' && (
        <div className="grid gap-4 lg:grid-cols-2">
          {b.sensitivity.premium_x_synergies && (
            <Panel title="Premium × synergies" subtitle="Year-1 accretion / (dilution)">
              <GridChart grid={b.sensitivity.premium_x_synergies} currency="A / (D)" />
            </Panel>
          )}
          {b.sensitivity.consideration_mix && (
            <Panel title="Consideration mix" subtitle="Cash fraction sensitivity">
              <GridChart grid={b.sensitivity.consideration_mix} currency="A / (D)" />
            </Panel>
          )}
        </div>
      )}

      {tab === 'fairness' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel
            title="Fairness reproduction"
            subtitle={
              b.fairness
                ? `mean overlap ${formatPct(b.fairness.mean_overlap)}`
                : 'Available on historical benchmark deals'
            }
          >
            {!b.fairness ? (
              <p className="text-[12px] text-ink-500">No fairness opinion reproductions for this run.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Advisor</Th>
                    <Th>Method</Th>
                    <Th align="right">Disclosed</Th>
                    <Th align="right">Our engine</Th>
                    <Th align="right">Overlap</Th>
                  </tr>
                </thead>
                <tbody>
                  {b.fairness.reproductions.map((r) => (
                    <Row key={`${r.advisor}-${r.method}`}>
                      <Td className="text-ink-200">{r.advisor}</Td>
                      <Td className="text-ink-300">{r.method}</Td>
                      <Td align="right" className="text-ink-300">
                        {formatMoney(r.disclosed_low, currency)}–{formatMoney(r.disclosed_high, currency)}
                      </Td>
                      <Td align="right" className="text-ink-100">
                        {formatMoney(r.our_low, currency)}–{formatMoney(r.our_high, currency)}
                      </Td>
                      <Td align="right" className="text-teal-400">
                        {formatPct(r.overlap_pct)}
                      </Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
            )}
          </Panel>
          <Panel title="Precedent transactions" subtitle="Curated software M&A set">
            {(b.precedents ?? []).length === 0 ? (
              <p className="text-[12px] text-ink-500">No precedents attached to this run.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Date</Th>
                    <Th>Target</Th>
                    <Th align="right">EV</Th>
                    <Th align="right">EV/Rev</Th>
                    <Th align="right">EV/EBITDA</Th>
                  </tr>
                </thead>
                <tbody>
                  {b.precedents.map((p) => (
                    <Row key={`${p.date}-${p.target}`}>
                      <Td className="text-ink-400">{p.date}</Td>
                      <Td className="text-ink-100">{p.target}</Td>
                      <Td align="right">{formatMoney(p.ev, currency, { compact: true })}</Td>
                      <Td align="right">{formatNumber(p.ev_revenue)}x</Td>
                      <Td align="right">{formatNumber(p.ev_ebitda)}x</Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
            )}
          </Panel>
        </div>
      )}
    </div>
  )
}
