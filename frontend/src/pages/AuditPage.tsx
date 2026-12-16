import { useState } from 'react'
import { useAsync } from '../hooks/useAsync'
import { useDeals } from '../deals/DealContext'
import { api } from '../lib/api'
import type { ModelRun } from '../lib/types'
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  Panel,
  Row,
  Select,
  Spinner,
  Table,
  Td,
  Th,
} from '../components/ui'
import { formatDateTime, formatNumber, humanize } from '../lib/format'

interface AuditEntry {
  id: string
  action: string
  entity_type: string
  entity_id: string | null
  detail: Record<string, unknown> | null
  created_at: string
  user_id: string | null
}

interface AuditResponse {
  entries: AuditEntry[]
  total: number
  note: string
}

interface RunWithDeal {
  run: ModelRun
  dealName: string
}

const KNOWN_ACTIONS = [
  'deal.create',
  'deal.update',
  'deal.clone',
  'assumptions.update',
  'report.generate',
]

export function AuditPage() {
  const { deals } = useDeals()
  const [action, setAction] = useState('')
  const [limit, setLimit] = useState('100')

  const audit = useAsync<AuditResponse>(
    () => api.get<AuditResponse>('/api/v1/audit', { limit: Number(limit) || 100, action: action || undefined }),
    [action, limit],
  )

  // Model runs are the other half of the audit story: what was computed, with
  // which inputs, and whether the engine's invariants held.
  const runs = useAsync<RunWithDeal[]>(
    async () => {
      const results = await Promise.all(
        deals.map(async (d) => {
          try {
            const list = await api.get<ModelRun[]>(`/api/v1/deals/${d.id}/models`)
            return list.map((run) => ({ run, dealName: d.name }))
          } catch {
            // A deal the API refuses must not blank the whole page; its runs
            // are simply absent and the entry count reflects that.
            return [] as RunWithDeal[]
          }
        }),
      )
      return results.flat()
    },
    [deals],
    deals.length > 0,
  )

  const sortedRuns = [...(runs.data ?? [])].sort(
    (a, b) => new Date(b.run.created_at).getTime() - new Date(a.run.created_at).getTime(),
  )

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-50">Audit</h1>
          <p className="mt-1 max-w-3xl text-[12.5px] text-ink-400">
            Append-only mutation log plus every model run with its inputs, outputs and invariant results. Nothing on
            this page can be edited or deleted through the API.
          </p>
        </div>
        <div className="flex items-end gap-2">
          <Field label="Action">
            <Select value={action} onChange={(e) => setAction(e.target.value)} className="py-1">
              <option value="">All actions</option>
              {KNOWN_ACTIONS.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Limit">
            <Input
              value={limit}
              onChange={(e) => setLimit(e.target.value.replace(/\D/g, ''))}
              className="w-20 py-1"
            />
          </Field>
          <Button size="sm" onClick={audit.reload}>
            Refresh
          </Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Mutation log"
          subtitle={audit.data?.note ?? 'Scoped to your workspaces'}
          actions={<Badge tone="blue">{audit.data?.total ?? 0}</Badge>}
        >
          {audit.loading ? (
            <Spinner label="Loading audit log" />
          ) : audit.error ? (
            <ErrorBanner message={audit.error} onRetry={audit.reload} />
          ) : (audit.data?.entries ?? []).length === 0 ? (
            <EmptyState title="No audit entries" hint="Create a deal, edit assumptions or generate a report and the entry appears here." />
          ) : (
            <div className="max-h-[520px] overflow-y-auto">
              <Table>
                <thead>
                  <tr>
                    <Th>Action</Th>
                    <Th>Entity</Th>
                    <Th>Detail</Th>
                    <Th align="right">When</Th>
                  </tr>
                </thead>
                <tbody>
                  {(audit.data?.entries ?? []).map((e) => (
                    <Row key={e.id}>
                      <Td>
                        <Badge tone="blue">{e.action}</Badge>
                      </Td>
                      <Td className="text-ink-400">
                        {e.entity_type}
                        {e.entity_id ? <span className="ml-1 text-ink-600">{e.entity_id.slice(0, 8)}…</span> : null}
                      </Td>
                      <Td
                        className="max-w-[220px] truncate font-mono text-[10.5px] text-ink-500"
                        title={e.detail ? JSON.stringify(e.detail) : undefined}
                      >
                        {e.detail ? JSON.stringify(e.detail) : '—'}
                      </Td>
                      <Td align="right" className="whitespace-nowrap text-ink-500">
                        {formatDateTime(e.created_at)}
                      </Td>
                    </Row>
                  ))}
                </tbody>
              </Table>
            </div>
          )}
        </Panel>

        <Panel
          title="Model runs"
          subtitle="Deterministic engine executions with invariant status"
          actions={<Badge tone="purple">{sortedRuns.length}</Badge>}
        >
          {runs.loading ? (
            <Spinner label="Loading model runs" />
          ) : runs.error ? (
            <ErrorBanner message={runs.error} onRetry={runs.reload} />
          ) : sortedRuns.length === 0 ? (
            <EmptyState
              title="No model runs"
              hint="Run a DCF, LBO or merger model and it is recorded here with its inputs and invariant results."
            />
          ) : (
            <div className="max-h-[520px] overflow-y-auto">
              <Table>
                <thead>
                  <tr>
                    <Th>Kind</Th>
                    <Th>Deal</Th>
                    <Th>Status</Th>
                    <Th>Invariants</Th>
                    <Th align="right">Created</Th>
                  </tr>
                </thead>
                <tbody>
                  {sortedRuns.map(({ run, dealName }) => {
                    const inv = run.invariants as Record<string, unknown> | null
                    const checks = inv
                      ? Object.entries(inv).filter(([, v]) => typeof v === 'boolean')
                      : []
                    const failing = checks.filter(([, v]) => v === false)
                    return (
                      <Row key={run.id}>
                        <Td className="text-ink-100">{humanize(run.model_kind)}</Td>
                        <Td className="max-w-[140px] truncate text-ink-300" title={dealName}>
                          {dealName}
                        </Td>
                        <Td>
                          <Badge tone={run.passed === false ? 'negative' : run.passed ? 'positive' : 'neutral'}>
                            {run.passed === null ? 'not checked' : run.passed ? 'passed' : 'failed'}
                          </Badge>
                        </Td>
                        <Td className="text-ink-400">
                          {checks.length === 0 ? (
                            '—'
                          ) : failing.length === 0 ? (
                            <span className="text-pos-400">
                              {checks.length}/{checks.length} ok
                            </span>
                          ) : (
                            <span className="text-neg-400" title={failing.map(([k]) => k).join(', ')}>
                              {checks.length - failing.length}/{checks.length} ok
                            </span>
                          )}
                        </Td>
                        <Td align="right" className="whitespace-nowrap text-ink-500">
                          {formatDateTime(run.created_at)}
                        </Td>
                      </Row>
                    )
                  })}
                </tbody>
              </Table>
            </div>
          )}
        </Panel>
      </div>

      <Panel title="Run inputs" subtitle="Exact payloads recorded with each model run">
        {sortedRuns.length === 0 ? (
          <p className="text-[12px] text-ink-500">No runs to inspect.</p>
        ) : (
          <div className="space-y-2">
            {sortedRuns.slice(0, 10).map(({ run, dealName }) => (
              <details key={run.id} className="rounded border border-ink-700 bg-ink-900 px-3 py-2">
                <summary className="cursor-pointer text-[12px] text-ink-200">
                  <span className="font-medium">{humanize(run.model_kind)}</span>
                  <span className="text-ink-500"> · {dealName} · </span>
                  <span className="tnum text-ink-500">{formatDateTime(run.created_at)}</span>
                  <span className="ml-2 text-ink-600">
                    ({formatNumber(Object.keys(run.inputs).length, 0)} inputs,{' '}
                    {formatNumber(Object.keys(run.outputs).length, 0)} outputs)
                  </span>
                </summary>
                <div className="mt-2 grid gap-3 md:grid-cols-2">
                  <div>
                    <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-ink-500">Inputs</div>
                    <pre className="max-h-52 overflow-auto rounded bg-ink-950 p-2 font-mono text-[10.5px] leading-relaxed text-ink-300">
                      {JSON.stringify(run.inputs, null, 2)}
                    </pre>
                  </div>
                  <div>
                    <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-ink-500">Outputs</div>
                    <pre className="max-h-52 overflow-auto rounded bg-ink-950 p-2 font-mono text-[10.5px] leading-relaxed text-ink-300">
                      {JSON.stringify(run.outputs, null, 2)}
                    </pre>
                  </div>
                </div>
              </details>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}
