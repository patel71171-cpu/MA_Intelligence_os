import { useMemo, useState } from 'react'
import { DealPicker, RequireDeal } from '../deals/DealPicker'
import { useDeals } from '../deals/DealContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import type { SampleRow, Simulation, StatSummary, TornadoResponse } from '../lib/types'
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
import { formatDateTime, formatNumber, formatPct } from '../lib/format'

const DISTS = ['normal', 'uniform', 'triangular', 'lognormal', 'pert']
const MODEL_KINDS = ['merger', 'lbo', 'valuation']

interface DistRow {
  variable: string
  dist: string
  params: string
}

function parseParams(raw: string): Record<string, number> {
  const out: Record<string, number> = {}
  for (const chunk of raw.split(',')) {
    const trimmed = chunk.trim()
    if (!trimmed) continue
    const idx = trimmed.indexOf('=')
    if (idx < 0) throw new Error(`Parameter "${trimmed}" must be written as name=value.`)
    const key = trimmed.slice(0, idx).trim()
    const value = Number(trimmed.slice(idx + 1).trim())
    if (!key) throw new Error('Parameter name cannot be empty.')
    if (!Number.isFinite(value)) throw new Error(`Parameter "${key}" is not a finite number.`)
    out[key] = value
  }
  return out
}

const STAT_ROWS: { key: keyof StatSummary; label: string; pct?: boolean }[] = [
  { key: 'count', label: 'Count' },
  { key: 'mean', label: 'Mean' },
  { key: 'std', label: 'Std dev' },
  { key: 'min', label: 'Min' },
  { key: 'p5', label: '5th pctile' },
  { key: 'p25', label: '25th pctile' },
  { key: 'median', label: 'Median' },
  { key: 'p75', label: '75th pctile' },
  { key: 'p95', label: '95th pctile' },
  { key: 'max', label: 'Max' },
  { key: 'prob_positive', label: 'P(positive)', pct: true },
  { key: 'var_95', label: 'VaR 95%' },
  { key: 'cvar_95', label: 'CVaR 95%' },
]

export function RiskPage() {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-edge-800 pb-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] font-bold tracking-[0.14em] text-amber-400">RISK &lt;GO&gt;</span>
            <h1 className="text-lg font-bold tracking-tight text-ink-50">Monte Carlo Risk &amp; Sensitivity</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[12px] text-ink-400">
            Seeded probabilistic simulation, tornado sensitivities, correlation heatmap, reverse stress &amp; saved scenarios.
          </p>
        </div>
      </div>

      <DealPicker />

      <RequireDeal>
        <RiskBody />
      </RequireDeal>
    </div>
  )
}

function RiskBody() {
  const { current } = useDeals()
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const sims = useAsync<Simulation[]>(
    () => api.get<Simulation[]>('/api/v1/risk/simulations', { deal_id: current?.id ?? '' }),
    [current?.id],
    Boolean(current),
  )

  const activeId = selectedId ?? sims.data?.[0]?.id ?? null

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <CreateSimulation
          onCreated={async (id) => {
            setSelectedId(id)
            await sims.reload()
          }}
        />
        <Panel
          title="Simulations"
          subtitle="Configurations stored against this deal"
          className="lg:col-span-2"
          actions={<Badge tone="blue">{sims.data?.length ?? 0}</Badge>}
        >
          {sims.loading ? (
            <Spinner label="Loading simulations" />
          ) : sims.error ? (
            <ErrorBanner message={sims.error} onRetry={sims.reload} />
          ) : (sims.data ?? []).length === 0 ? (
            <EmptyState
              title="No simulations yet"
              hint="Create a configuration on the left, then run it. Distributions describe your uncertainty; the seed makes the draw reproducible."
            />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Model</Th>
                  <Th align="right">Draws</Th>
                  <Th align="right">Seed</Th>
                  <Th>Status</Th>
                  <Th align="right">Created</Th>
                </tr>
              </thead>
              <tbody>
                {(sims.data ?? []).map((s) => (
                  <Row key={s.id} onClick={() => setSelectedId(s.id)}>
                    <Td className={s.id === activeId ? 'font-medium text-ink-50' : 'text-ink-200'}>
                      <span
                        className={`mr-2 inline-block h-1.5 w-1.5 rounded-full ${
                          s.id === activeId ? 'bg-accent-400' : 'bg-ink-600'
                        }`}
                      />
                      {s.name}
                    </Td>
                    <Td className="text-ink-400">{s.model_kind}</Td>
                    <Td align="right" className="tnum text-ink-200">
                      {formatNumber(s.n_simulations, 0)}
                    </Td>
                    <Td align="right" className="tnum text-ink-400">
                      {s.random_seed}
                    </Td>
                    <Td>
                      <Badge
                        tone={
                          s.status === 'completed'
                            ? 'positive'
                            : s.status === 'failed'
                              ? 'negative'
                              : 'warn'
                        }
                      >
                        {s.status}
                      </Badge>
                    </Td>
                    <Td align="right" className="text-ink-500">
                      {formatDateTime(s.created_at)}
                    </Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}
        </Panel>
      </div>

      {activeId && (
        <SimulationDetail
          simulationId={activeId}
          onDeleted={async () => {
            setSelectedId(null)
            await sims.reload()
          }}
        />
      )}
      <RiskAdvancedTools dealId={current!.id} />
    </div>
  )
}

function CreateSimulation({ onCreated }: { onCreated: (id: string) => void }) {
  const { current } = useDeals()
  const [name, setName] = useState('')
  const [modelKind, setModelKind] = useState('merger')
  const [seed, setSeed] = useState('20260808')
  const [draws, setDraws] = useState('10000')
  const [rows, setRows] = useState<DistRow[]>([
    { variable: 'synergy_run_rate', dist: 'triangular', params: 'low=0.8, mode=1.0, high=1.2' },
  ])
  const [baseInputs, setBaseInputs] = useState('{}')
  const [localError, setLocalError] = useState<string | null>(null)

  const create = useMutation(async () => {
    const distributions = rows
      .filter((r) => r.variable.trim())
      .map((r) => ({
        variable: r.variable.trim(),
        dist: r.dist,
        params: parseParams(r.params),
      }))
    if (distributions.length === 0) throw new Error('Add at least one distribution row.')

    let parsedBase: Record<string, unknown>
    try {
      parsedBase = JSON.parse(baseInputs) as Record<string, unknown>
    } catch (err) {
      throw new Error(`base_inputs is not valid JSON: ${err instanceof Error ? err.message : String(err)}`)
    }
    if (parsedBase === null || typeof parsedBase !== 'object' || Array.isArray(parsedBase)) {
      throw new Error('base_inputs must be a JSON object, e.g. {"synergy_run_rate": 1250000000}.')
    }

    const n = Number(draws)
    const s = Number(seed)
    if (!Number.isInteger(n) || n < 100 || n > 100_000) throw new Error('Draws must be an integer 100–100,000.')
    if (!Number.isInteger(s)) throw new Error('Seed must be an integer.')

    return await api.post<Simulation>('/api/v1/risk/simulations', {
      deal_id: current!.id,
      name: name.trim() || undefined,
      model_kind: modelKind,
      random_seed: s,
      n_simulations: n,
      distributions,
      base_inputs: parsedBase,
    })
  })

  return (
    <Panel
      title="New configuration"
      subtitle="Deterministic given model, seed and inputs"
      actions={
        <Button
          size="sm"
          variant="primary"
          disabled={create.pending}
          onClick={async () => {
            setLocalError(null)
            const sim = await create.run()
            if (sim) {
              setName('')
              onCreated(sim.id)
            }
          }}
        >
          {create.pending ? 'Creating…' : 'Create'}
        </Button>
      }
    >
      <div className="grid gap-3">
        <Field label="Name">
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Synergy stress" />
        </Field>
        <div className="grid grid-cols-3 gap-2">
          <Field label="Model">
            <Select value={modelKind} onChange={(e) => setModelKind(e.target.value)}>
              {MODEL_KINDS.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </Select>
          </Field>
          <Field label="Seed">
            <Input value={seed} onChange={(e) => setSeed(e.target.value)} />
          </Field>
          <Field label="Draws">
            <Input value={draws} onChange={(e) => setDraws(e.target.value)} />
          </Field>
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wide text-ink-400">Distributions</span>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setRows([...rows, { variable: '', dist: 'normal', params: '' }])}
            >
              + row
            </Button>
          </div>
          <div className="space-y-1.5">
            {rows.map((r, i) => (
              <div key={i} className="grid grid-cols-[1fr_96px_1fr_24px] gap-1.5">
                <Input
                  value={r.variable}
                  placeholder="variable"
                  onChange={(e) => {
                    const next = [...rows]
                    next[i] = { ...r, variable: e.target.value }
                    setRows(next)
                  }}
                />
                <Select
                  value={r.dist}
                  onChange={(e) => {
                    const next = [...rows]
                    next[i] = { ...r, dist: e.target.value }
                    setRows(next)
                  }}
                >
                  {DISTS.map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </Select>
                <Input
                  value={r.params}
                  placeholder="mu=0, sigma=0.1"
                  onChange={(e) => {
                    const next = [...rows]
                    next[i] = { ...r, params: e.target.value }
                    setRows(next)
                  }}
                />
                <button
                  type="button"
                  title="Remove row"
                  className="rounded border border-ink-600 text-ink-400 hover:border-neg-500 hover:text-neg-400"
                  onClick={() => setRows(rows.filter((_, j) => j !== i))}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
          <p className="mt-1 text-[10.5px] text-ink-500">
            Parameters are comma-separated <code>name=value</code> pairs (e.g. <code>low=0.8, mode=1, high=1.2</code>
            ). Invalid pairs fail validation instead of being dropped.
          </p>
        </div>

        <Field
          label="Base inputs"
          hint="JSON object of model constants the simulation conditions on."
        >
          <textarea
            rows={3}
            value={baseInputs}
            onChange={(e) => setBaseInputs(e.target.value)}
            className="w-full rounded border border-ink-600 bg-ink-900 px-2.5 py-1.5 font-mono text-[11.5px] text-ink-100 focus:border-accent-500 focus:outline-none"
          />
        </Field>

        {(localError || create.error) && <ErrorBanner message={localError ?? create.error ?? ''} />}
      </div>
    </Panel>
  )
}

function SimulationDetail({ simulationId, onDeleted }: { simulationId: string; onDeleted: () => Promise<void> }) {
  const [metric, setMetric] = useState<string | null>(null)

  const sim = useAsync<Simulation>(
    () => api.get<Simulation>(`/api/v1/risk/simulations/${simulationId}`),
    [simulationId],
  )
  const samples = useAsync<SampleRow[]>(
    () => api.get<SampleRow[]>(`/api/v1/risk/simulations/${simulationId}/samples`),
    [simulationId, sim.data?.status],
    sim.data?.status === 'completed',
  )
  const tornado = useAsync<TornadoResponse>(
    () => api.get<TornadoResponse>(`/api/v1/risk/simulations/${simulationId}/tornado`),
    [simulationId, sim.data?.status],
    sim.data?.status === 'completed',
  )
  const heatmap = useAsync<{
    variables: string[]
    configured_matrix: number[][]
    realized_matrix: number[][]
  }>(
    () => api.get(`/api/v1/risk/simulations/${simulationId}/heatmap`),
    [simulationId, sim.data?.status],
    sim.data?.status === 'completed',
  )
  const run = useMutation(async () => {
    await api.post<Simulation>(`/api/v1/risk/simulations/${simulationId}/run`)
    await sim.reload()
    await samples.reload()
    await tornado.reload()
    await heatmap.reload()
  })
  const del = useMutation(async () => {
    await api.del(`/api/v1/risk/simulations/${simulationId}`)
    await onDeleted()
  })

  const metrics = (sim.data?.outputs?.metrics ?? {}) as Record<string, StatSummary>
  const metricNames = useMemo(() => Object.keys(metrics), [metrics])
  const activeMetric = metric ?? metricNames[0] ?? null

  const sampleValues = useMemo(() => {
    if (!activeMetric) return []
    return samples.data?.find((s) => s.metric === activeMetric)?.values ?? []
  }, [samples.data, activeMetric])

  if (sim.loading) return <Spinner label="Loading simulation" />
  if (sim.error) return <ErrorBanner message={sim.error} onRetry={sim.reload} />
  if (!sim.data) return null

  const s = sim.data
  const stats = activeMetric ? metrics[activeMetric] : undefined

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-ink-700 bg-ink-850 px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-[13px] font-medium text-ink-100">{s.name}</span>
          <Badge tone={s.status === 'completed' ? 'positive' : s.status === 'failed' ? 'negative' : 'warn'}>
            {s.status}
          </Badge>
          <span className="tnum text-[11.5px] text-ink-400">
            {s.model_kind} · seed {s.random_seed} · {formatNumber(s.n_simulations, 0)} draws
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[10.5px] text-ink-500">{s.model_version}</span>
          <Button
            size="sm"
            variant="danger"
            disabled={del.pending}
            onClick={() => void del.run()}
          >
            {del.pending ? 'Deleting…' : 'Delete'}
          </Button>
          <Button
            size="sm"
            variant="primary"
            disabled={run.pending || s.status === 'running'}
            onClick={() => void run.run()}
          >
            {run.pending ? 'Running…' : s.status === 'completed' ? 'Re-run' : 'Run'}
          </Button>
        </div>
      </div>

      {run.error && <ErrorBanner message={run.error} />}
      {s.error && <ErrorBanner message={`Simulation failed: ${s.error}`} onRetry={() => void run.run()} />}

      {s.status !== 'completed' ? (
        <NoticeBar>
          This configuration has not been run yet. Press <strong>Run</strong> to draw samples; nothing is displayed
          before the engine returns results.
        </NoticeBar>
      ) : (
        <>
          <Grid cols={4}>
            {metricNames.slice(0, 4).map((m) => (
              <KpiTile
                key={m}
                label={m.replace(/_/g, ' ')}
                value={formatNumber(metrics[m].median)}
                sub={`mean ${formatNumber(metrics[m].mean)} · P(+) ${formatPct(metrics[m].prob_positive)}`}
              />
            ))}
          </Grid>

          <div className="grid gap-4 lg:grid-cols-3">
            <Panel
              title="Distribution"
              subtitle={activeMetric ? `Sampled values for ${activeMetric}` : 'No metric available'}
              className="lg:col-span-2"
              actions={
                metricNames.length > 1 && (
                  <Select value={activeMetric ?? ''} onChange={(e) => setMetric(e.target.value)} className="py-1">
                    {metricNames.map((m) => (
                      <option key={m}>{m}</option>
                    ))}
                  </Select>
                )
              }
            >
              {sampleValues.length === 0 ? (
                <p className="py-6 text-center text-[12px] text-ink-500">No samples stored for this metric.</p>
              ) : (
                <Chart
                  height={300}
                  data={[
                    {
                      type: 'histogram',
                      x: sampleValues,
                      nbinsx: 40,
                      marker: { color: CHART_PALETTE[0], line: { color: '#0b1120', width: 1 } },
                      name: activeMetric ?? '',
                    },
                  ]}
                  layout={{
                    bargap: 0.05,
                    xaxis: { title: { text: activeMetric ?? '' } },
                    yaxis: { title: { text: 'Frequency' } },
                    showlegend: false,
                  }}
                  caption={`${formatNumber(sampleValues.length, 0)} stored sample rows. Histogram binning is a display choice; the underlying samples are unmodified.`}
                />
              )}
            </Panel>

            <Panel title="Summary statistics" subtitle="Computed by the engine">
              {!stats ? (
                <p className="text-[12px] text-ink-500">No statistics for this metric.</p>
              ) : (
                <Table>
                  <tbody>
                    {STAT_ROWS.filter((r) => stats[r.key] !== undefined).map((r) => (
                      <Row key={r.key}>
                        <Td className="text-ink-400">{r.label}</Td>
                        <Td align="right" className="text-ink-100">
                          {r.pct
                            ? formatPct(stats[r.key] as number)
                            : formatNumber(stats[r.key] as number)}
                        </Td>
                      </Row>
                    ))}
                  </tbody>
                </Table>
              )}
            </Panel>
          </div>

          <Panel
            title="Tornado sensitivity"
            subtitle="One-at-a-time swing in the metric when each input moves to its low / high"
          >
            {tornado.loading ? (
              <Spinner label="Computing sensitivity" />
            ) : tornado.error ? (
              <ErrorBanner message={tornado.error} onRetry={tornado.reload} />
            ) : (tornado.data?.bars ?? []).length === 0 ? (
              <p className="text-[12px] text-ink-500">No sensitivity bars produced.</p>
            ) : (
              <Chart
                height={Math.max(220, (tornado.data?.bars.length ?? 0) * 46 + 90)}
                data={[
                  {
                    type: 'bar',
                    orientation: 'h',
                    name: 'Swing',
                    y: [...(tornado.data?.bars ?? [])].reverse().map((b) => b.variable),
                    x: [...(tornado.data?.bars ?? [])].reverse().map((b) => b.swing),
                    marker: { color: CHART_PALETTE[0] },
                    customdata: [...(tornado.data?.bars ?? [])].reverse().map((b) => [
                      b.metric_at_low,
                      b.metric_at_high,
                      b.base,
                    ]),
                    hovertemplate:
                      '%{y}<br>low input → %{customdata[0]}<br>high input → %{customdata[1]}' +
                      '<br>base %{customdata[2]}<br>swing %{x}<extra></extra>',
                  },
                ]}
                layout={{
                  xaxis: { title: { text: `Swing in ${tornado.data?.metric ?? 'metric'}` } },
                  yaxis: { automargin: true },
                  showlegend: false,
                }}
                caption="Bars are ranked by swing; larger bars dominate the outcome under the configured distributions."
              />
            )}
          </Panel>

          <NoticeBar>
            Probabilities here are conditional on the distributions and base inputs you supplied. They are not
            guarantees, and re-running with the same seed reproduces the identical result.
          </NoticeBar>

          {sampleValues.length > 0 && (
            <div className="grid gap-4 lg:grid-cols-2">
              <Panel title="Cumulative probability (CDF)" subtitle={`Empirical P(X ≤ x) for ${activeMetric}`}>
                <Chart
                  height={260}
                  data={[
                    {
                      type: 'scatter',
                      mode: 'lines',
                      name: 'CDF',
                      x: [...sampleValues].sort((a, b) => a - b),
                      y: sampleValues.map((_, idx) => (idx + 1) / sampleValues.length),
                      line: { color: CHART_PALETTE[2], width: 2 },
                    },
                  ]}
                  layout={{
                    xaxis: { title: { text: activeMetric ?? '' } },
                    yaxis: { title: { text: 'Cumulative probability' }, range: [0, 1] },
                    showlegend: false,
                  }}
                />
              </Panel>

              <Panel title="Correlation heatmap" subtitle="Realized sample correlations across uncertain drivers">
                {heatmap.loading ? (
                  <Spinner label="Computing correlation matrix" />
                ) : heatmap.data && heatmap.data.variables.length > 0 ? (
                  <Chart
                    height={260}
                    data={[
                      {
                        type: 'heatmap',
                        z: heatmap.data.realized_matrix,
                        x: heatmap.data.variables,
                        y: heatmap.data.variables,
                        colorscale: 'RdBu',
                        zmin: -1,
                        zmax: 1,
                      },
                    ]}
                    layout={{ margin: { l: 100, r: 20, t: 20, b: 60 } }}
                  />
                ) : (
                  <p className="text-[12px] text-ink-500">No correlation matrix available.</p>
                )}
              </Panel>
            </div>
          )}
        </>
      )}
    </div>
  )
}

interface ScenarioItem {
  id: string
  name: string
  description: string
  config: Record<string, unknown>
  results: Record<string, unknown>
  created_at: string
}

function RiskAdvancedTools({ dealId }: { dealId: string }) {
  const [stressForm, setStressForm] = useState({
    model_kind: 'merger',
    variable: 'synergies',
    target_metric: 'accretion_dilution',
    threshold: 0,
    low: 0,
    high: 3_000_000_000,
    base_inputs: JSON.stringify({
      acquirer_net_income: 1_500_000_000,
      target_net_income: 500_000_000,
      acquirer_shares: 150_000_000,
      new_shares_issued: 30_000_000,
      tax_rate: 0.24,
      incremental_interest: 700_000_000,
    }),
  })
  const [stressRes, setStressRes] = useState<{
    bracketed: boolean
    breakeven_value: number | null
    metric_at_low: number
    metric_at_high: number
  } | null>(null)

  const stressMut = useMutation(async () => {
    const res = await api.post<NonNullable<typeof stressRes>>('/api/v1/risk/reverse-stress', {
      deal_id: dealId,
      model_kind: stressForm.model_kind,
      variable: stressForm.variable,
      target_metric: stressForm.target_metric,
      threshold: Number(stressForm.threshold),
      low: Number(stressForm.low),
      high: Number(stressForm.high),
      base_inputs: JSON.parse(stressForm.base_inputs),
    })
    setStressRes(res)
    return res
  })

  const scenarios = useAsync<ScenarioItem[]>(
    () => api.get<ScenarioItem[]>('/api/v1/risk/scenarios', { deal_id: dealId }),
    [dealId],
  )
  const [scenName, setScenName] = useState('')
  const [scenDesc, setScenDesc] = useState('')
  const createScen = useMutation(async () => {
    await api.post('/api/v1/risk/scenarios', {
      deal_id: dealId,
      name: scenName.trim(),
      description: scenDesc.trim(),
      config: { model_kind: stressForm.model_kind, variable: stressForm.variable },
      results: stressRes ?? {},
    })
    setScenName('')
    setScenDesc('')
    await scenarios.reload()
  })

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel
        title="Reverse stress testing"
        subtitle="Solve for the input value where a target risk metric hits a threshold (e.g. A/D = 0)"
        actions={
          <Button size="sm" variant="primary" disabled={stressMut.pending} onClick={() => void stressMut.run()}>
            {stressMut.pending ? 'Solving…' : 'Solve breakeven'}
          </Button>
        }
      >
        <div className="grid grid-cols-3 gap-2">
          <Field label="Variable">
            <Input value={stressForm.variable} onChange={(e) => setStressForm({ ...stressForm, variable: e.target.value })} />
          </Field>
          <Field label="Target metric">
            <Input value={stressForm.target_metric} onChange={(e) => setStressForm({ ...stressForm, target_metric: e.target.value })} />
          </Field>
          <Field label="Threshold">
            <Input type="number" step="0.01" value={stressForm.threshold} onChange={(e) => setStressForm({ ...stressForm, threshold: Number(e.target.value) })} />
          </Field>
        </div>
        {stressMut.error && <div className="mt-2"><ErrorBanner message={stressMut.error} /></div>}
        {stressRes && (
          <div className="mt-3 grid grid-cols-3 gap-2">
            <KpiTile
              label="Breakeven value"
              value={stressRes.bracketed ? formatNumber(stressRes.breakeven_value) : 'Unbracketed'}
            />
            <KpiTile label="Metric @ low" value={formatNumber(stressRes.metric_at_low, 4)} />
            <KpiTile label="Metric @ high" value={formatNumber(stressRes.metric_at_high, 4)} />
          </div>
        )}
      </Panel>

      <Panel title="Scenario management" subtitle="Save, duplicate and compare risk configurations">
        <div className="mb-3 flex gap-2">
          <Input value={scenName} onChange={(e) => setScenName(e.target.value)} placeholder="Scenario name" />
          <Input value={scenDesc} onChange={(e) => setScenDesc(e.target.value)} placeholder="Notes" />
          <Button
            size="sm"
            variant="primary"
            disabled={createScen.pending || !scenName.trim()}
            onClick={() => void createScen.run()}
          >
            Save
          </Button>
        </div>
        {createScen.error && <div className="mb-2"><ErrorBanner message={createScen.error} /></div>}
        {(scenarios.data ?? []).length === 0 ? (
          <p className="text-[12px] text-ink-500">No saved scenarios yet.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Name</Th>
                <Th>Notes</Th>
                <Th align="right">Actions</Th>
              </tr>
            </thead>
            <tbody>
              {(scenarios.data ?? []).map((sc) => (
                <Row key={sc.id}>
                  <Td className="text-ink-100">{sc.name}</Td>
                  <Td className="text-ink-400">{sc.description || '—'}</Td>
                  <Td align="right">
                    <div className="flex justify-end gap-1.5">
                      <Button
                        size="sm"
                        onClick={async () => {
                          await api.post(`/api/v1/risk/scenarios/${sc.id}/duplicate`)
                          await scenarios.reload()
                        }}
                      >
                        Duplicate
                      </Button>
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={async () => {
                          await api.del(`/api/v1/risk/scenarios/${sc.id}`)
                          await scenarios.reload()
                        }}
                      >
                        Delete
                      </Button>
                    </div>
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        )}
      </Panel>
    </div>
  )
}
