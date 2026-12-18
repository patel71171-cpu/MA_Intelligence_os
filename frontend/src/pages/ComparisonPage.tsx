import { useEffect, useState } from 'react'
import { useWorkspace } from '../workspace/WorkspaceContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api, download } from '../lib/api'
import type { RankRow, RankingCategory, RankingResponse, StoredRanking } from '../lib/types'
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  NoticeBar,
  Panel,
  Row,
  Spinner,
  Table,
  Td,
  Th,
} from '../components/ui'
import { Chart, CHART_PALETTE } from '../components/Chart'
import { formatDateTime, formatNumber, formatPct } from '../lib/format'

interface WeightsResponse {
  workspace_id: string
  weights: Record<string, number>
  overrides: Record<string, number>
  weight_sum: number
}

interface MatrixResponse {
  workspace_id: string
  currencies: string[]
  currency_warning: string | null
  metric_definitions: { key: string; label: string; unit: string }[]
  deals: {
    deal_id: string
    name: string
    mode: string
    stage: string
    currency: string
    metrics: Record<string, number | null>
  }[]
}

export function ComparisonPage() {
  const { current: workspace } = useWorkspace()
  const [weights, setWeights] = useState<Record<string, number>>({})
  const [result, setResult] = useState<RankingResponse | null>(null)

  const categories = useAsync<RankingCategory>(() => api.get<RankingCategory>('/api/v1/comparison/categories'), [])

  const stored = useAsync<WeightsResponse>(
    () => api.get<WeightsResponse>(`/api/v1/comparison/weights/${workspace?.id ?? ''}`),
    [workspace?.id],
    Boolean(workspace),
  )

  const matrix = useAsync<MatrixResponse>(
    () => api.get<MatrixResponse>('/api/v1/comparison/matrix', { workspace_id: workspace?.id ?? '' }),
    [workspace?.id, result],
    Boolean(workspace),
  )

  useEffect(() => {
    if (stored.data) setWeights({ ...stored.data.weights })
  }, [stored.data])

  const history = useAsync<StoredRanking[]>(
    () => api.get<StoredRanking[]>(`/api/v1/comparison/rankings/${workspace?.id ?? ''}`),
    [workspace?.id, result],
    Boolean(workspace),
  )

  const saveWeights = useMutation(async () => {
    if (!workspace) throw new Error('No workspace selected.')
    const payload = Object.entries(weights).map(([category, weight]) => ({ category, weight }))
    await api.put<WeightsResponse>(`/api/v1/comparison/weights/${workspace.id}`, payload)
    await stored.reload()
  })

  const rank = useMutation(async () => {
    if (!workspace) throw new Error('No workspace selected.')
    const res = await api.post<RankingResponse>('/api/v1/comparison/rank', {
      workspace_id: workspace.id,
      weights,
    })
    setResult(res)
    return res
  })

  const sum = Object.values(weights).reduce((s, v) => s + v, 0)
  const rows = result?.rows ?? []

  if (categories.loading) return <Spinner label="Loading scoring categories" />
  if (categories.error) return <ErrorBanner message={categories.error} onRetry={categories.reload} />

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-edge-800 pb-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] font-bold tracking-[0.14em] text-amber-400">COMP &lt;GO&gt;</span>
            <h1 className="text-lg font-bold tracking-tight text-ink-50">Multi-Deal Comparison &amp; Ranking</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[12px] text-ink-400">
            Weighted multi-deal scoring across 18 institutional metrics with explicit missing-data handling.
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="secondary"
            disabled={!workspace}
            onClick={() => workspace && void download(`/api/v1/comparison/export?workspace_id=${workspace.id}`, 'multi_deal_comparison.csv')}
          >
            Export CSV
          </Button>
          <Button
            variant="secondary"
            disabled={saveWeights.pending}
            onClick={() => void saveWeights.run()}
          >
            {saveWeights.pending ? 'Saving…' : 'Save weights'}
          </Button>
          <Button variant="primary" disabled={rank.pending} onClick={() => void rank.run()}>
            {rank.pending ? 'Ranking…' : 'Rank deals'}
          </Button>
        </div>
      </div>

      {saveWeights.error && <ErrorBanner message={saveWeights.error} onRetry={() => void saveWeights.run()} />}
      {rank.error && <ErrorBanner message={rank.error} onRetry={() => void rank.run()} />}

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel
          title="Category weights"
          subtitle="Normalised at ranking time; the raw sum is shown for transparency"
          actions={
            <Badge tone={Math.abs(sum - 1) < 1e-9 ? 'positive' : 'warn'}>
              sum {formatNumber(sum, 3)}
            </Badge>
          }
        >
          <div className="space-y-2.5">
            {categories.data?.categories.map((cat) => (
              <div key={cat}>
                <div className="mb-1 flex items-baseline justify-between gap-2">
                  <span className="text-[12px] capitalize text-ink-200">{cat.replace(/_/g, ' ')}</span>
                  <span className="tnum text-[11.5px] text-ink-400">
                    {formatPct(weights[cat] ?? 0, { decimals: 1 })}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.01}
                  value={weights[cat] ?? 0}
                  onChange={(e) => setWeights({ ...weights, [cat]: Number(e.target.value) })}
                  className="w-full accent-accent-500"
                />
                <div className="mt-0.5 text-[10.5px] text-ink-500">
                  {categories.data?.metric_map[cat]?.join(', ') ?? ''}
                </div>
              </div>
            ))}
          </div>
          {categories.data && (
            <div className="mt-3 border-t border-ink-700 pt-2 text-[10.5px] text-ink-500">
              Defaults: {Object.entries(categories.data.default_weights).map(([k, v]) => `${k} ${v}`).join(', ')}
            </div>
          )}
        </Panel>

        <div className="space-y-4 lg:col-span-2">
          {result && (
            <>
              <Chart
                height={Math.max(240, rows.length * 54 + 90)}
                data={[
                  {
                    type: 'bar',
                    orientation: 'h',
                    name: 'Total score',
                    y: [...rows].reverse().map((r) => `#${r.rank || '—'} ${r.name}`),
                    x: [...rows].reverse().map((r) => r.total_score),
                    marker: { color: CHART_PALETTE[0] },
                    customdata: [...rows].reverse().map((r) => r.missing.length),
                    hovertemplate: '%{y}<br>score %{x:.3f}<br>missing metrics: %{customdata}<extra></extra>',
                  },
                ]}
                layout={{
                  xaxis: { title: { text: 'Weighted score (0–1)' }, rangemode: 'tozero' },
                  yaxis: { automargin: true },
                  showlegend: false,
                }}
                caption="Bars use the weights shown on the left; deals with no comparable metrics are left unranked."
              />

              {result.missing_data_notes.length > 0 && (
                <NoticeBar tone="warn">
                  <ul className="list-inside list-disc space-y-0.5">
                    {result.missing_data_notes.map((n, i) => (
                      <li key={i}>{n}</li>
                    ))}
                  </ul>
                </NoticeBar>
              )}
            </>
          )}

          <Panel title="Ranking" subtitle={result ? `weight sum ${formatNumber(result.weight_sum, 3)}` : 'Press Rank deals to compute'}>
            {!result ? (
              <EmptyState
                title="No ranking computed yet"
                hint="Adjust the category weights, then rank. The result is persisted as a reproducible ranking run."
              />
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Rank</Th>
                    <Th>Deal</Th>
                    <Th align="right">Score</Th>
                    {categories.data?.categories.map((c) => (
                      <Th key={c} align="right" title={c}>
                        {c.replace(/_/g, ' ')}
                      </Th>
                    ))}
                    <Th>Missing</Th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r: RankRow) => (
                    <Row key={r.deal_id}>
                      <Td>
                        {r.rank > 0 ? (
                          <Badge tone={r.rank === 1 ? 'positive' : r.rank === 2 ? 'teal' : 'neutral'}>
                            #{r.rank}
                          </Badge>
                        ) : (
                          <Badge tone="warn">unranked</Badge>
                        )}
                      </Td>
                      <Td className="text-ink-100">{r.name}</Td>
                      <Td align="right" className="tnum font-medium text-ink-50">
                        {formatNumber(r.total_score, 3)}
                      </Td>
                      {categories.data?.categories.map((c) => (
                        <Td key={c} align="right" className="tnum text-ink-300">
                          {r.category_scores[c] === null || r.category_scores[c] === undefined
                            ? '—'
                            : `${formatNumber(r.category_scores[c], 2)} (${formatNumber(
                                r.contributions[c] ?? 0,
                                3,
                              )})`}
                        </Td>
                      ))}
                      <Td className="max-w-[200px] truncate text-warn-400" title={r.missing.join(', ')}>
                        {r.missing.length === 0 ? '—' : `${r.missing.length} metric(s)`}
                      </Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
            )}
            {result && (
              <p className="mt-2 text-[11px] text-ink-500">
                Cells show <code>raw score (contribution)</code>. Contribution = weight × normalised score.
              </p>
            )}
          </Panel>
        </div>
      </div>

      <Panel title="Stored ranking runs" subtitle="Reproducible from their weights and inputs">
        {history.loading ? (
          <Spinner label="Loading ranking history" />
        ) : history.error ? (
          <ErrorBanner message={history.error} onRetry={history.reload} />
        ) : (history.data ?? []).length === 0 ? (
          <p className="text-[12px] text-ink-500">No ranking runs stored yet.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Run</Th>
                <Th>Created</Th>
                <Th>Weights</Th>
                <Th align="right">Deals</Th>
                <Th>Notes</Th>
              </tr>
            </thead>
            <tbody>
              {(history.data ?? []).map((h) => (
                <Row key={h.id}>
                  <Td className="tnum text-ink-300">{h.id.slice(0, 8)}…</Td>
                  <Td className="text-ink-400">{formatDateTime(h.created_at)}</Td>
                  <Td className="max-w-[320px] text-[10.5px] text-ink-400">
                    <div className="flex flex-wrap gap-x-2 gap-y-0.5">
                      {Object.entries(h.weights).map(([k, v]) => (
                        <span key={k} className="whitespace-nowrap">
                          <span className="text-ink-500">{k.replace(/_/g, ' ')}:</span>{' '}
                          <span className="font-mono text-ink-200">{typeof v === 'number' ? v.toFixed(2) : String(v)}</span>
                        </span>
                      ))}
                    </div>
                  </Td>
                  <Td align="right" className="tnum text-ink-200">
                    {h.results.length}
                  </Td>
                  <Td className="max-w-[260px] truncate text-ink-400" title={h.missing_data_notes.join(' | ')}>
                    {h.missing_data_notes.length === 0 ? '—' : `${h.missing_data_notes.length} note(s)`}
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        )}
      </Panel>

      <Panel title="Side-by-side comparison matrix" subtitle="18 institutional metrics across all workspace targets (missing values shown explicitly)">
        {matrix.loading ? (
          <Spinner label="Loading matrix" />
        ) : matrix.error ? (
          <ErrorBanner message={matrix.error} onRetry={matrix.reload} />
        ) : !matrix.data || matrix.data.deals.length === 0 ? (
          <EmptyState title="No deals to compare" hint="Create 2+ deals in the Deals page to compare metrics side by side." />
        ) : (
          <div className="space-y-3">
            {matrix.data.currency_warning && <NoticeBar tone="warn">{matrix.data.currency_warning}</NoticeBar>}
            <div className="overflow-x-auto">
              <Table>
                <thead>
                  <tr>
                    <Th>Metric</Th>
                    <Th>Unit</Th>
                    {matrix.data.deals.map((d) => (
                      <Th key={d.deal_id} align="right">
                        {d.name} ({d.currency})
                      </Th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {matrix.data.metric_definitions.map((m) => (
                    <Row key={m.key}>
                      <Td className="text-ink-200">{m.label}</Td>
                      <Td className="text-ink-500">{m.unit}</Td>
                      {matrix.data!.deals.map((d) => {
                        const val = d.metrics[m.key]
                        return (
                          <Td key={d.deal_id} align="right" className="tnum text-ink-100">
                            {val === null || val === undefined
                              ? '—'
                              : m.unit === 'percent'
                                ? formatPct(val)
                                : m.unit === 'multiple'
                                  ? `${formatNumber(val, 1)}x`
                                  : formatNumber(val, 2)}
                          </Td>
                        )
                      })}
                    </Row>
                  ))}
                </tbody>
              </Table>
            </div>
          </div>
        )}
      </Panel>

      <Field label="Weight preset" hint="Quick presets applied to the sliders above">
        <div className="flex flex-wrap gap-2">
          {(
            [
              ['Balanced', {}],
              ['Financial only', { strategic: 0, integration: 0, regulatory: 0 }],
              ['Qualitative only', { expected_irr: 0, probability_positive_npv: 0 }],
            ] as const
          ).map(([label, zero]) => (
            <Button
              key={label}
              size="sm"
              onClick={() => {
                const base = { ...(categories.data?.default_weights ?? {}) }
                for (const key of Object.keys(zero)) base[key] = 0
                setWeights(base)
              }}
            >
              {label}
            </Button>
          ))}
        </div>
      </Field>
    </div>
  )
}
