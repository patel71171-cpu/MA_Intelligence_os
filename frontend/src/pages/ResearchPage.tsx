import { useMemo, useState } from 'react'
import { useWorkspace } from '../workspace/WorkspaceContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import type { Company, Fact, Metric, RedFlag } from '../lib/types'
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
  ProvenanceChip,
  Row,
  Select,
  SeverityBadge,
  Spinner,
  Stack,
  Table,
  Td,
  Th,
} from '../components/ui'
import { Chart, CHART_PALETTE } from '../components/Chart'
import { formatDate, formatNumber, formatPct, humanize } from '../lib/format'

interface FilingItem {
  id: string
  form: string
  accession: string
  filed: string
  period_end: string | null
  source_url: string
  title: string
}

interface StatementsGrid {
  company_id: string
  ticker: string
  currency: string
  periods: string[]
  statements: {
    income_statement: Record<string, Record<string, number>>
    balance_sheet: Record<string, Record<string, number>>
    cash_flow: Record<string, Record<string, number>>
  }
}

type ResearchTab = 'statements' | 'facts' | 'metrics' | 'filings'

export function ResearchPage() {
  const { current: workspace, loading: wsLoading } = useWorkspace()
  const [companyId, setCompanyId] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [lineItem, setLineItem] = useState('')
  const [tab, setTab] = useState<ResearchTab>('statements')
  const [creating, setCreating] = useState(false)
  const [newTicker, setNewTicker] = useState('')
  const [newName, setNewName] = useState('')
  const [newCik, setNewCik] = useState('')
  const [newCountry, setNewCountry] = useState('US')
  const [newProvider, setNewProvider] = useState('sec_edgar')
  const [ingestMsg, setIngestMsg] = useState<string | null>(null)

  const companies = useAsync<Company[]>(
    () => api.get<Company[]>(`/api/v1/workspaces/${workspace?.id ?? ''}/companies`, { q: query || undefined }),
    [workspace?.id, query],
    Boolean(workspace),
  )

  const selected = companies.data?.find((c) => c.id === companyId) ?? null

  const statements = useAsync<StatementsGrid>(
    () => api.get<StatementsGrid>(`/api/v1/companies/${companyId}/statements`),
    [companyId],
    Boolean(companyId),
  )
  const facts = useAsync<Fact[]>(
    () =>
      api.get<Fact[]>(`/api/v1/companies/${companyId}/facts`, {
        line_item: lineItem || undefined,
        limit: 500,
      }),
    [companyId, lineItem],
    Boolean(companyId),
  )
  const metrics = useAsync<Metric[]>(
    () => api.get<Metric[]>(`/api/v1/companies/${companyId}/metrics`),
    [companyId],
    Boolean(companyId),
  )
  const filings = useAsync<FilingItem[]>(
    () => api.get<FilingItem[]>(`/api/v1/companies/${companyId}/filings`),
    [companyId],
    Boolean(companyId),
  )
  const flags = useAsync<RedFlag[]>(
    () => api.get<RedFlag[]>(`/api/v1/companies/${companyId}/redflags`),
    [companyId],
    Boolean(companyId),
  )

  const ingest = useMutation(async () => {
    setIngestMsg(null)
    const res = await api.post<{
      filings_ingested: number
      facts_ingested: number
      metrics_computed: number
    }>(`/api/v1/companies/${companyId}/ingest`)
    setIngestMsg(
      `Ingested ${res.facts_ingested} XBRL facts, ${res.filings_ingested} filings, and computed ${res.metrics_computed} derived metrics.`,
    )
    await Promise.all([statements.reload(), facts.reload(), metrics.reload(), filings.reload()])
    return res
  })

  const analyze = useMutation(async () => {
    await api.post<RedFlag[]>(`/api/v1/companies/${companyId}/redflags/analyze`)
    await flags.reload()
  })

  const createCompany = useMutation(async () => {
    const created = await api.post<Company>(`/api/v1/workspaces/${workspace!.id}/companies`, {
      ticker: newTicker.trim().toUpperCase(),
      name: newName.trim(),
      cik: newCik.trim() || null,
      country: newCountry,
      provider: newProvider,
    })
    await companies.reload()
    setCompanyId(created.id)
  })

  const lineItems = useMemo(() => {
    const set = new Set<string>()
    for (const f of facts.data ?? []) set.add(f.line_item)
    return [...set].sort()
  }, [facts.data])

  const series = useMemo(() => {
    const byItem = new Map<string, { x: string[]; y: number[] }>()
    for (const f of facts.data ?? []) {
      const entry = byItem.get(f.line_item) ?? { x: [], y: [] }
      entry.x.push(formatDate(f.period_end))
      entry.y.push(f.value)
      byItem.set(f.line_item, entry)
    }
    return [...byItem.entries()].slice(0, 6)
  }, [facts.data])

  const snapshot = useMemo(() => {
    const st = statements.data?.statements
    const ps = statements.data?.periods ?? []
    const lastP = ps[ps.length - 1]
    if (!st || !lastP) return null
    const rev = st.income_statement?.revenue?.[lastP] ?? null
    const ebit = st.income_statement?.operating_income?.[lastP] ?? null
    const ni = st.income_statement?.net_income?.[lastP] ?? null
    const cash = st.balance_sheet?.cash_and_equivalents?.[lastP] ?? null
    const debt = st.balance_sheet?.long_term_debt?.[lastP] ?? null
    const cfo = st.cash_flow?.cash_from_operations?.[lastP] ?? null
    return { period: lastP, rev, ebit, ni, cash, debt, cfo }
  }, [statements.data])

  if (wsLoading) return <Spinner label="Loading workspace" />

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-50">Research</h1>
          <p className="mt-1 text-[12.5px] text-ink-400">
            SEC EDGAR ingestion, 3-statement historicals, 14+ derived financial ratios, filings and analytical red flags.
          </p>
        </div>
        <Button variant="secondary" onClick={() => setCreating((v) => !v)}>
          {creating ? 'Cancel' : '+ Add company'}
        </Button>
      </div>

      {!workspace ? (
        <EmptyState title="No workspace selected" hint="Create or select a workspace in the top bar." />
      ) : (
        <>
          {creating && (
            <Panel title="Add company" subtitle="Select SEC EDGAR for US companies or a jurisdiction adapter">
              <div className="grid gap-3 md:grid-cols-6">
                <Field label="Ticker" required>
                  <Input value={newTicker} onChange={(e) => setNewTicker(e.target.value)} placeholder="SNPS" />
                </Field>
                <Field label="Name" required>
                  <Input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Synopsys Inc" />
                </Field>
                <Field label="CIK" hint="Optional">
                  <Input value={newCik} onChange={(e) => setNewCik(e.target.value)} placeholder="0000883241" />
                </Field>
                <Field label="Country">
                  <Select value={newCountry} onChange={(e) => setNewCountry(e.target.value)}>
                    <option value="US">US</option>
                    <option value="IN">IN (India)</option>
                    <option value="GB">GB</option>
                    <option value="EU">EU</option>
                  </Select>
                </Field>
                <Field label="Provider">
                  <Select value={newProvider} onChange={(e) => setNewProvider(e.target.value)}>
                    <option value="sec_edgar">SEC EDGAR</option>
                    <option value="fixture">Cached reference (offline)</option>
                    <option value="india_mca_sebi">India MCA/SEBI (Stub)</option>
                    <option value="generic">Generic (Stub)</option>
                  </Select>
                </Field>
                <div className="flex items-end">
                  <Button
                    variant="primary"
                    disabled={createCompany.pending}
                    onClick={async () => {
                      if (!newTicker.trim() || !newName.trim()) return
                      const ok = await createCompany.run()
                      if (ok !== null || !createCompany.error) {
                        setCreating(false)
                        setNewTicker('')
                        setNewName('')
                        setNewCik('')
                      }
                    }}
                  >
                    {createCompany.pending ? 'Adding…' : 'Add'}
                  </Button>
                </div>
              </div>
              {createCompany.error && <div className="mt-3"><ErrorBanner message={createCompany.error} /></div>}
            </Panel>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-ink-700 bg-ink-850 px-4 py-3">
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-ink-400">
                Company
                <select
                  value={companyId ?? ''}
                  onChange={(e) => {
                    setCompanyId(e.target.value || null)
                    setIngestMsg(null)
                  }}
                  className="max-w-64 rounded border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-[12.5px] normal-case tracking-normal text-ink-100 focus:border-accent-500 focus:outline-none"
                >
                  <option value="">Select…</option>
                  {(companies.data ?? []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.ticker} — {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter by ticker or name"
                className="max-w-52"
              />
              {selected && (
                <div className="flex flex-wrap gap-2 text-[11.5px] text-ink-400">
                  <Badge tone="blue">{selected.ticker}</Badge>
                  <span>{selected.name}</span>
                  <span className="text-ink-500">{selected.country}</span>
                  <Badge tone="neutral">{selected.provider}</Badge>
                </div>
              )}
            </div>
            {companyId && (
              <Button variant="primary" size="sm" disabled={ingest.pending} onClick={() => void ingest.run()}>
                {ingest.pending ? 'Ingesting…' : 'Ingest SEC / Provider Data'}
              </Button>
            )}
          </div>

          {ingest.error && <ErrorBanner message={ingest.error} />}
          {ingestMsg && <NoticeBar>{ingestMsg}</NoticeBar>}
          {companies.loading && <Spinner label="Loading companies" />}
          {companies.error && <ErrorBanner message={companies.error} onRetry={companies.reload} />}
          {companies.data && companies.data.length === 0 && (
            <EmptyState
              title="No companies in this workspace"
              hint="Add a company (e.g. SNPS, ANSS, CSCO, SPLK) and click Ingest SEC / Provider Data."
            />
          )}

          {companyId && (
            <>
              {snapshot && (
                <Grid cols={6}>
                  <KpiTile label="Revenue (Latest)" value={formatNumber(snapshot.rev, 0)} sub={`FY ${snapshot.period}`} />
                  <KpiTile label="Operating Inc (EBIT)" value={formatNumber(snapshot.ebit, 0)} sub="As reported" />
                  <KpiTile
                    label="Net Income"
                    value={formatNumber(snapshot.ni, 0)}
                    sub="GAAP bottom line"
                    tone={(snapshot.ni ?? 0) >= 0 ? 'positive' : 'negative'}
                  />
                  <KpiTile label="Cash & Equiv" value={formatNumber(snapshot.cash, 0)} sub="Balance sheet" />
                  <KpiTile label="Long-Term Debt" value={formatNumber(snapshot.debt, 0)} sub="Balance sheet" />
                  <KpiTile
                    label="Red Flags"
                    value={String(flags.data?.length ?? 0)}
                    sub="Analytical signals"
                    tone={(flags.data?.length ?? 0) > 0 ? 'warn' : 'positive'}
                  />
                </Grid>
              )}

              <div className="flex flex-wrap gap-1 border-b border-ink-700">
                {(
                  [
                    ['statements', '3-Statement Financials'],
                    ['metrics', 'Derived Ratios'],
                    ['facts', 'Raw XBRL Facts'],
                    ['filings', 'Filings'],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    onClick={() => setTab(id)}
                    className={`-mb-px border-b-2 px-3 py-2 text-[12.5px] transition-colors ${
                      tab === id
                        ? 'border-accent-500 font-medium text-ink-50'
                        : 'border-transparent text-ink-400 hover:text-ink-200'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <div className="grid gap-4 lg:grid-cols-3">
                <div className="space-y-4 lg:col-span-2">
                  {tab === 'statements' && (
                    <Panel
                      title="Historical Financial Statements"
                      subtitle="Income Statement, Balance Sheet and Cash Flow assembled from verified XBRL facts"
                    >
                      {statements.loading ? (
                        <Spinner label="Building statements" />
                      ) : statements.error ? (
                        <ErrorBanner message={statements.error} onRetry={statements.reload} />
                      ) : !statements.data || statements.data.periods.length === 0 ? (
                        <EmptyState
                          title="No statements available"
                          hint="Click 'Ingest SEC / Provider Data' above to populate XBRL facts and assemble statements."
                        />
                      ) : (
                        <div className="space-y-5">
                          {(
                            [
                              ['income_statement', 'Income Statement'],
                              ['balance_sheet', 'Balance Sheet'],
                              ['cash_flow', 'Cash Flow Statement'],
                            ] as const
                          ).map(([key, title]) => {
                            const rows = Object.entries(statements.data!.statements[key] ?? {})
                            if (rows.length === 0) return null
                            const periods = statements.data!.periods.slice(-6)
                            return (
                              <div key={key}>
                                <h3 className="mb-1.5 text-[11.5px] font-semibold uppercase tracking-wider text-accent-300">
                                  {title}
                                </h3>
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
                                    {rows.map(([li, map]) => (
                                      <Row key={li}>
                                        <Td className="text-ink-200">{humanize(li)}</Td>
                                        {periods.map((p) => (
                                          <Td key={p} align="right" className="tnum text-ink-100">
                                            {map[p] === undefined ? '—' : formatNumber(map[p], 0)}
                                          </Td>
                                        ))}
                                      </Row>
                                    ))}
                                  </tbody>
                                </Table>
                              </div>
                            )
                          })}
                        </div>
                      )}
                    </Panel>
                  )}

                  {tab === 'facts' && (
                    <Panel
                      title="Filed facts"
                      subtitle="XBRL-sourced values with accession, form and validation status"
                      actions={
                        <Select
                          value={lineItem}
                          onChange={(e) => setLineItem(e.target.value)}
                          className="max-w-56 py-1"
                        >
                          <option value="">All line items</option>
                          {lineItems.map((li) => (
                            <option key={li}>{li}</option>
                          ))}
                        </Select>
                      }
                    >
                      {facts.loading ? (
                        <Spinner label="Loading facts" />
                      ) : facts.error ? (
                        <ErrorBanner message={facts.error} onRetry={facts.reload} />
                      ) : (facts.data ?? []).length === 0 ? (
                        <p className="text-[12px] text-ink-500">
                          No facts stored for this company. Click Ingest SEC / Provider Data above.
                        </p>
                      ) : (
                        <div className="max-h-[420px] overflow-y-auto">
                          <Table>
                            <thead>
                              <tr>
                                <Th>Line item</Th>
                                <Th>Period</Th>
                                <Th align="right">Value</Th>
                                <Th>Unit</Th>
                                <Th>Source</Th>
                                <Th>Kind</Th>
                              </tr>
                            </thead>
                            <tbody>
                              {(facts.data ?? []).map((f, i) => (
                                <Row key={`${f.line_item}-${f.period_end}-${i}`}>
                                  <Td className="text-ink-100">{f.line_item}</Td>
                                  <Td className="text-ink-400">
                                    {formatDate(f.period_end)}
                                    {f.period_start ? ` → ${formatDate(f.period_start)}` : ''}
                                  </Td>
                                  <Td align="right" className="text-ink-100">
                                    {formatNumber(f.value)}
                                  </Td>
                                  <Td className="text-ink-500">{f.unit}</Td>
                                  <Td className="text-ink-400" title={f.source_url ?? undefined}>
                                    {f.accession ? `${f.form ?? ''} ${f.accession}` : f.form ?? '—'}
                                  </Td>
                                  <Td>
                                    <ProvenanceChip kind={f.value_kind as Fact['value_kind']} />
                                  </Td>
                                </Row>
                              ))}
                            </tbody>
                          </Table>
                        </div>
                      )}
                    </Panel>
                  )}

                  {tab === 'metrics' && (
                    <Panel title="Derived metrics & ratios" subtitle="Computed deterministically from filed facts; formula shown per row">
                      {metrics.loading ? (
                        <Spinner label="Loading metrics" />
                      ) : metrics.error ? (
                        <ErrorBanner message={metrics.error} onRetry={metrics.reload} />
                      ) : (metrics.data ?? []).length === 0 ? (
                        <p className="text-[12px] text-ink-500">No derived metrics computed yet. Ingest SEC data first.</p>
                      ) : (
                        <div className="max-h-[420px] overflow-y-auto">
                          <Table>
                            <thead>
                              <tr>
                                <Th>Metric</Th>
                                <Th>Period</Th>
                                <Th align="right">Value</Th>
                                <Th>Formula</Th>
                                <Th>Kind</Th>
                              </tr>
                            </thead>
                            <tbody>
                              {(metrics.data ?? []).map((m, i) => (
                                <Row key={`${m.metric}-${m.period_end}-${i}`}>
                                  <Td className="text-ink-100">{humanize(m.metric)}</Td>
                                  <Td className="text-ink-400">{formatDate(m.period_end)}</Td>
                                  <Td align="right" className="text-ink-100">
                                    {m.unit === 'ratio' ? formatPct(m.value) : formatNumber(m.value)}
                                  </Td>
                                  <Td className="font-mono text-[10.5px] text-ink-500" title={m.formula}>
                                    {m.formula}
                                  </Td>
                                  <Td>
                                    <ProvenanceChip kind={m.value_kind as Metric['value_kind']} />
                                  </Td>
                                </Row>
                              ))}
                            </tbody>
                          </Table>
                        </div>
                      )}
                    </Panel>
                  )}

                  {tab === 'filings' && (
                    <Panel title="Regulatory filings" subtitle="SEC EDGAR submissions with accession and source links">
                      {filings.loading ? (
                        <Spinner label="Loading filings" />
                      ) : (filings.data ?? []).length === 0 ? (
                        <p className="text-[12px] text-ink-500">No filings stored yet. Ingest SEC data first.</p>
                      ) : (
                        <Table>
                          <thead>
                            <tr>
                              <Th>Form</Th>
                              <Th>Filed</Th>
                              <Th>Accession</Th>
                              <Th>Source</Th>
                            </tr>
                          </thead>
                          <tbody>
                            {(filings.data ?? []).map((fil) => (
                              <Row key={fil.id}>
                                <Td><Badge tone="blue">{fil.form}</Badge></Td>
                                <Td className="text-ink-300">{formatDate(fil.filed)}</Td>
                                <Td className="font-mono text-[11px] text-ink-400">{fil.accession}</Td>
                                <Td>
                                  {fil.source_url ? (
                                    <a
                                      href={fil.source_url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="text-[11.5px] text-accent-300 hover:underline"
                                    >
                                      EDGAR link
                                    </a>
                                  ) : (
                                    '—'
                                  )}
                                </Td>
                              </Row>
                            ))}
                          </tbody>
                        </Table>
                      )}
                    </Panel>
                  )}
                </div>

                <div className="space-y-4">
                  <Panel
                    title="Red flags"
                    subtitle="Analytical warning signals — never a conclusion of fraud"
                    actions={
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={analyze.pending}
                        onClick={() => void analyze.run()}
                      >
                        {analyze.pending ? 'Analyzing…' : 'Run analysis'}
                      </Button>
                    }
                  >
                    {analyze.error && <div className="mb-2"><ErrorBanner message={analyze.error} /></div>}
                    {flags.loading ? (
                      <Spinner label="Loading red flags" />
                    ) : flags.error ? (
                      <ErrorBanner message={flags.error} onRetry={flags.reload} />
                    ) : (flags.data ?? []).length === 0 ? (
                      <p className="text-[12px] text-ink-500">
                        No red flags detected — or analysis has not been run yet.
                      </p>
                    ) : (
                      <Stack gap={3}>
                        {(flags.data ?? []).map((r) => (
                          <div key={r.id} className="rounded border border-ink-700 bg-ink-900 p-2.5">
                            <div className="flex items-start justify-between gap-2">
                              <div className="text-[12.5px] font-medium text-ink-100">{r.title}</div>
                              <SeverityBadge severity={r.severity} />
                            </div>
                            <p className="mt-1 text-[11.5px] leading-relaxed text-ink-400">{r.explanation}</p>
                            <div className="mt-1.5 flex flex-wrap gap-2 text-[10.5px] text-ink-500">
                              <Badge tone="neutral">{r.code}</Badge>
                              {r.metric && <span>metric: {r.metric}</span>}
                              {r.period_end && <span>as of {formatDate(r.period_end)}</span>}
                            </div>
                          </div>
                        ))}
                      </Stack>
                    )}
                  </Panel>

                  <Panel title="Fact history" subtitle="Up to six line items, plotted as filed">
                    {series.length === 0 ? (
                      <p className="text-[12px] text-ink-500">No series to plot.</p>
                    ) : (
                      <Chart
                        height={320}
                        showStats
                        data={series.map(([name, pts], i) => ({
                          type: 'scatter',
                          mode: 'lines+markers',
                          name: name.replace(/_/g, ' '),
                          x: pts.x,
                          y: pts.y,
                          line: { color: CHART_PALETTE[i % CHART_PALETTE.length], width: 2.5, shape: 'spline', smoothing: 0.35 },
                          marker: { size: 5, color: CHART_PALETTE[i % CHART_PALETTE.length] },
                          fill: i === 0 ? 'tozeroy' : 'none',
                          fillcolor: i === 0 ? 'rgba(255,158,11,0.08)' : undefined,
                          hovertemplate: '%{x}<br>%{y:,.0f}<extra>%{fullData.name}</extra>',
                        }))}
                        layout={{
                          xaxis: { title: { text: 'Period end' }, type: 'category', tickangle: -30 },
                          yaxis: { title: { text: 'Reported value' }, tickformat: ',.2s', separatethousands: true },
                          hovermode: 'x unified',
                          legend: { orientation: 'h', y: 1.02, x: 0, xanchor: 'left', yanchor: 'bottom' },
                        }}
                        caption="Values plotted exactly as filed (XBRL). Use the stats strip above for last/min/max/change."
                      />
                    )}
                  </Panel>
                </div>
              </div>

              <NoticeBar>
                Facts are shown exactly as stored, including their validation status. Non-US stub providers return an
                explicit NotImplementedError rather than fabricated figures.
              </NoticeBar>
            </>
          )}
        </>
      )}
    </div>
  )
}
