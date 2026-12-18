import { Link } from 'react-router-dom'
import { useAsync } from '../hooks/useAsync'
import { useDeals } from '../deals/DealContext'
import { api } from '../lib/api'
import type { BundleResponse, ModelRun, Report } from '../lib/types'
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Grid,
  KpiTile,
  NoticeBar,
  Panel,
  Row,
  Spinner,
  Table,
  Td,
  Th,
} from '../components/ui'
import { Chart, CHART_PALETTE } from '../components/Chart'
import { formatDateTime, formatMoney, formatPct, formatSignedPct, humanize } from '../lib/format'

interface AuditEntry {
  id: string
  action: string
  entity_type: string
  entity_id: string | null
  detail: Record<string, unknown> | null
  created_at: string
}

interface AuditResponse {
  entries: AuditEntry[]
  total: number
  note: string
}

export function OverviewPage() {
  const { deals, current, select, loading: dealsLoading, error: dealsError, reload } = useDeals()

  const bundle = useAsync<BundleResponse>(
    () => api.get<BundleResponse>(`/api/v1/deals/${current?.id ?? ''}/bundle`),
    [current?.id],
    Boolean(current),
  )
  const runs = useAsync<ModelRun[]>(
    () => api.get<ModelRun[]>(`/api/v1/deals/${current?.id ?? ''}/models`),
    [current?.id],
    Boolean(current),
  )
  const reports = useAsync<Report[]>(() => api.get<Report[]>('/api/v1/reports'), [])
  const audit = useAsync<AuditResponse>(() => api.get<AuditResponse>('/api/v1/audit', { limit: 8 }), [])

  const b = bundle.data?.bundle
  const currency = current?.currency || 'USD'

  if (dealsLoading && deals.length === 0) return <Spinner label="Loading terminal workspace" />
  if (dealsError) return <ErrorBanner message={dealsError} onRetry={reload} />

  const firstAD = b?.accretion[0]?.accretion_dilution_pct
  const suEntries = b ? Object.entries(b.sources_and_uses.sources) : []

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ink-700 pb-2.5">
        <div>
          <h1 className="font-mono text-[15px] font-bold uppercase tracking-wider text-accent-400">
            OVRV &lt;GO&gt; — Executive M&amp;A Terminal
          </h1>
          <p className="mt-0.5 text-[11.5px] text-ink-400">
            {deals.length} active deal{deals.length === 1 ? '' : 's'}
            {current ? ` · Focused: ${current.name} (${current.acquirer_ticker || '—'} → ${current.target_ticker || '—'})` : ''}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/research"><Button size="sm" variant="secondary">RSRCH</Button></Link>
          <Link to="/valuation"><Button size="sm" variant="secondary">VALN</Button></Link>
          <Link to="/merger"><Button size="sm" variant="secondary">MRGR</Button></Link>
          <Link to="/lbo"><Button size="sm" variant="secondary">LBO</Button></Link>
          <Link to="/risk"><Button size="sm" variant="secondary">RISK</Button></Link>
          <Link to="/comparison"><Button size="sm" variant="primary">COMP &lt;GO&gt;</Button></Link>
        </div>
      </div>

      {deals.length === 0 ? (
        <EmptyState
          title="No deals in workspace"
          hint="Create a deal (historical or hypothetical) to populate the terminal."
          action={<Link to="/deals"><Button variant="primary">DEAL &lt;GO&gt;</Button></Link>}
        />
      ) : (
        <>
          {current?.mode === 'hypothetical' && (
            <NoticeBar tone="warn">
              <strong>{current.name}</strong> is in hypothetical mode. Run Valuation, Merger Model, LBO, or Monte Carlo
              using your assumptions to generate live model outputs.
            </NoticeBar>
          )}

          {b && (
            <>
              <Grid cols={6}>
                <KpiTile
                  label="Offer / Share"
                  value={formatMoney(b.consideration.total_per_share, currency)}
                  sub={`Cash ${formatMoney(b.consideration.cash_per_share, currency)} · Stk ${formatMoney(b.consideration.stock_per_share_value, currency)}`}
                />
                <KpiTile
                  label="Implied Premium"
                  value={formatPct(b.consideration.implied_premium_pct)}
                  sub="vs unaffected price"
                  tone="warn"
                />
                <KpiTile
                  label="Equity Purchase"
                  value={formatMoney(b.consideration.equity_purchase_price, currency, { compact: true })}
                  sub={`Goodwill ${formatMoney(b.ppa.goodwill as number, currency, { compact: true })}`}
                />
                <KpiTile
                  label="Yr-1 EPS A / (D)"
                  value={formatSignedPct(firstAD)}
                  sub={b.accretion[0]?.year ?? '—'}
                  tone={(firstAD ?? 0) >= 0 ? 'positive' : 'negative'}
                />
                <KpiTile
                  label="Breakeven Syn"
                  value={formatMoney(b.sensitivity.breakeven_synergies, currency, { compact: true })}
                  sub="Annual run-rate Yr-1"
                />
                <KpiTile
                  label="Invariants"
                  value={bundle.data?.invariants?.passed ? 'PASS' : 'FAIL'}
                  sub={bundle.data?.invariants?.summary ?? ''}
                  tone={bundle.data?.invariants?.passed ? 'positive' : 'negative'}
                />
              </Grid>

              <div className="grid gap-3 lg:grid-cols-2">
                <Panel title="EPS Accretion / (Dilution) Trajectory" subtitle="Standalone vs Pro Forma synergy paths">
                  <Chart
                    height={280}
                    showStats
                    valueFormat={(v) => `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`}
                    data={b.synergy_cases.map((c, i) => ({
                      type: 'scatter',
                      mode: 'lines+markers',
                      name: c.name,
                      x: b.periods.slice(-c.accretion_by_year.length),
                      y: c.accretion_by_year.map((v) => (v === null ? null : v * 100)),
                      line: { color: CHART_PALETTE[i % CHART_PALETTE.length], width: 2.5, shape: 'spline', smoothing: 0.3 },
                      marker: { size: 6, color: CHART_PALETTE[i % CHART_PALETTE.length] },
                      hovertemplate: '%{x}<br>%{y:+.2f}%<extra>%{fullData.name}</extra>',
                    }))}
                    layout={{
                      yaxis: { title: { text: 'Accretion / (Dilution)' }, ticksuffix: '%', zeroline: true, zerolinecolor: 'rgba(148,163,184,0.35)', zerolinewidth: 1 },
                      xaxis: { title: { text: 'Period' } },
                      hovermode: 'x unified',
                    }}
                    caption="Positive = accretive; negative = dilutive. Values are model outputs from the deterministic engine."
                  />
                </Panel>

                <Panel
                  title="Sources of Funds"
                  subtitle={`Total ${formatMoney(b.sources_and_uses.total_sources, currency, { compact: true })} · ${b.sources_and_uses.balances ? 'S=U BALANCED' : 'IMBALANCE'}`}
                >
                  <Chart
                    height={230}
                    data={[
                      {
                        type: 'bar',
                        x: suEntries.map(([k]) => humanize(k)),
                        y: suEntries.map(([, v]) => v),
                        marker: { color: CHART_PALETTE.slice(0, suEntries.length) },
                      },
                    ]}
                    layout={{
                      yaxis: { title: { text: currency } },
                      showlegend: false,
                    }}
                  />
                </Panel>
              </div>
            </>
          )}

          {current && !b && bundle.loading && <Spinner label="Loading engine bundle" />}
          {current && bundle.error && <ErrorBanner message={bundle.error} onRetry={bundle.reload} />}

          <div className="grid gap-3 lg:grid-cols-3">
            <Panel title="Deal Pipeline" subtitle="Click any row to switch active terminal focus" dense>
              <Table>
                <thead>
                  <tr>
                    <Th>Deal</Th>
                    <Th>Pair</Th>
                    <Th>Mode</Th>
                    <Th>Stage</Th>
                  </tr>
                </thead>
                <tbody>
                  {deals.map((d) => (
                    <Row key={d.id} onClick={() => select(d.id)}>
                      <Td className={d.id === current?.id ? 'font-semibold text-accent-400' : 'text-ink-100'}>
                        {d.name}
                      </Td>
                      <Td className="tnum text-ink-300">{d.acquirer_ticker || '—'}→{d.target_ticker || '—'}</Td>
                      <Td><Badge tone={d.mode === 'historical' ? 'teal' : 'warn'}>{d.mode}</Badge></Td>
                      <Td className="text-ink-400">{d.stage}</Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
            </Panel>

            <Panel title="Latest Model Runs" subtitle="Deterministic engine executions">
              {runs.loading ? (
                <Spinner label="Loading model runs" />
              ) : runs.error ? (
                <ErrorBanner message={runs.error} onRetry={runs.reload} />
              ) : runs.data && runs.data.length > 0 ? (
                <ul className="space-y-1.5">
                  {runs.data.slice(0, 6).map((r) => (
                    <li key={r.id} className="flex items-center justify-between gap-2 border-b border-ink-700/50 pb-1 text-[11.5px]">
                      <span className="font-mono text-ink-200">{r.model_kind.toUpperCase()}</span>
                      <span className="flex items-center gap-2">
                        <Badge tone={r.passed === false ? 'negative' : r.passed ? 'positive' : 'neutral'}>
                          {r.passed === null ? 'n/a' : r.passed ? 'PASS' : 'FAIL'}
                        </Badge>
                        <span className="tnum text-[10.5px] text-ink-500">{formatDateTime(r.created_at)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[11.5px] text-ink-500">No model runs for this deal yet.</p>
              )}
              <div className="mt-3 flex items-center justify-between border-t border-ink-700 pt-2 text-[11px] text-ink-400">
                <span>Reports: {reports.data?.length ?? 0}</span>
                <Link to="/reports" className="font-mono text-accent-400 hover:underline">REPT &lt;GO&gt;</Link>
              </div>
            </Panel>

            <Panel
              title="Audit Log"
              subtitle="Append-only ledger"
              actions={<Link to="/audit" className="font-mono text-[10.5px] text-accent-400 hover:underline">ALL</Link>}
            >
              {audit.loading ? (
                <Spinner label="Loading audit trail" />
              ) : audit.error ? (
                <ErrorBanner message={audit.error} onRetry={audit.reload} />
              ) : audit.data && audit.data.entries.length > 0 ? (
                <ul className="space-y-1.5">
                  {audit.data.entries.slice(0, 6).map((e) => (
                    <li key={e.id} className="flex items-center justify-between gap-2 border-b border-ink-700/50 pb-1 text-[11px]">
                      <Badge tone="blue">{e.action}</Badge>
                      <span className="truncate text-ink-400">{e.entity_type}</span>
                      <span className="tnum text-[10px] text-ink-500">{formatDateTime(e.created_at)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[11.5px] text-ink-500">No recorded activity yet.</p>
              )}
            </Panel>
          </div>
        </>
      )}
    </div>
  )
}
