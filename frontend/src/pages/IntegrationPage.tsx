import { useState } from 'react'
import { DealPicker, RequireDeal } from '../deals/DealPicker'
import { useDeals } from '../deals/DealContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api, getAccessToken } from '../lib/api'
import type {
  ActualResult,
  IntegrationProject,
  Milestone,
  RealizationResponse,
  Rollup,
  Synergy,
} from '../lib/types'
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
import { formatDate, formatMoney, formatPct, humanize } from '../lib/format'

type Tab = 'projects' | 'synergies' | 'actuals' | 'attribution'
const TABS: { id: Tab; label: string }[] = [
  { id: 'projects', label: 'Projects & milestones' },
  { id: 'synergies', label: 'Synergy realization' },
  { id: 'actuals', label: 'Actuals vs plan' },
  { id: 'attribution', label: 'Value attribution' },
]

const HEALTH_TONES: Record<string, 'positive' | 'warn' | 'negative'> = {
  on_track: 'positive',
  at_risk: 'warn',
  off_track: 'negative',
}

export function IntegrationPage() {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-edge-800 pb-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] font-bold tracking-[0.14em] text-amber-400">PMI &lt;GO&gt;</span>
            <h1 className="text-lg font-bold tracking-tight text-ink-50">Post-Merger Integration &amp; Value Creation</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[12px] text-ink-400">
            Workstreams, milestones, budget burn, synergy realization, actuals import &amp; value attribution bridge.
          </p>
        </div>
      </div>

      <DealPicker />

      <RequireDeal>
        <IntegrationBody />
      </RequireDeal>
    </div>
  )
}

function IntegrationBody() {
  const { current } = useDeals()
  const [tab, setTab] = useState<Tab>('projects')

  return (
    <>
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

      {tab === 'projects' && <ProjectsTab dealId={current!.id} />}
      {tab === 'synergies' && <SynergiesTab dealId={current!.id} />}
      {tab === 'actuals' && <ActualsTab dealId={current!.id} />}
      {tab === 'attribution' && <AttributionTab dealId={current!.id} />}
    </>
  )
}

/* ------------------------------------------------------------------ projects */

function ProjectsTab({ dealId }: { dealId: string }) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({
    name: '',
    department: 'finance',
    owner: '',
    planned_start: '',
    planned_end: '',
    budget: '0',
    risks: '',
  })

  const projects = useAsync<IntegrationProject[]>(
    () => api.get<IntegrationProject[]>('/api/v1/integration/projects', { deal_id: dealId }),
    [dealId],
  )

  const activeId = selectedId ?? projects.data?.[0]?.id ?? null

  const create = useMutation(async () => {
    const created = await api.post<IntegrationProject>('/api/v1/integration/projects', {
      deal_id: dealId,
      name: form.name.trim(),
      department: form.department,
      owner: form.owner.trim(),
      planned_start: form.planned_start || null,
      planned_end: form.planned_end || null,
      budget: Number(form.budget) || 0,
      risks: form.risks.trim(),
    })
    await projects.reload()
    setSelectedId(created.id)
    return created
  })

  const rollup = useAsync<Rollup>(
    () => api.get<Rollup>(`/api/v1/integration/projects/${activeId}/rollup`),
    [activeId],
    Boolean(activeId),
  )

  const milestones = useAsync<Milestone[]>(
    () => api.get<Milestone[]>(`/api/v1/integration/projects/${activeId}/milestones`),
    [activeId],
    Boolean(activeId),
  )

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <Panel
          title="Projects"
          subtitle="Workstreams under this deal"
          actions={
            <Button size="sm" variant="primary" onClick={() => setCreating((v) => !v)}>
              {creating ? 'Cancel' : '+ New'}
            </Button>
          }
        >
          {creating && (
            <form
              className="mb-3 space-y-2 border-b border-ink-700 pb-3"
              onSubmit={async (e) => {
                e.preventDefault()
                if (!form.name.trim()) return
                const ok = await create.run()
                if (ok) {
                  setCreating(false)
                  setForm({ ...form, name: '', risks: '' })
                }
              }}
            >
              <Field label="Name" required>
                <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </Field>
              <div className="grid grid-cols-2 gap-2">
                <Field label="Department">
                  <Select
                    value={form.department}
                    onChange={(e) => setForm({ ...form, department: e.target.value })}
                  >
                    {['finance', 'people', 'it', 'sales', 'legal', 'operations'].map((d) => (
                      <option key={d}>{d}</option>
                    ))}
                  </Select>
                </Field>
                <Field label="Owner">
                  <Input value={form.owner} onChange={(e) => setForm({ ...form, owner: e.target.value })} />
                </Field>
                <Field label="Planned start">
                  <Input
                    type="date"
                    value={form.planned_start}
                    onChange={(e) => setForm({ ...form, planned_start: e.target.value })}
                  />
                </Field>
                <Field label="Planned end">
                  <Input
                    type="date"
                    value={form.planned_end}
                    onChange={(e) => setForm({ ...form, planned_end: e.target.value })}
                  />
                </Field>
                <Field label="Budget">
                  <Input value={form.budget} onChange={(e) => setForm({ ...form, budget: e.target.value })} />
                </Field>
              </div>
              <Field label="Risks">
                <Input value={form.risks} onChange={(e) => setForm({ ...form, risks: e.target.value })} />
              </Field>
              {create.error && <ErrorBanner message={create.error} />}
              <Button type="submit" size="sm" variant="primary" disabled={create.pending}>
                {create.pending ? 'Creating…' : 'Create project'}
              </Button>
            </form>
          )}

          {projects.loading ? (
            <Spinner label="Loading projects" />
          ) : projects.error ? (
            <ErrorBanner message={projects.error} onRetry={projects.reload} />
          ) : (projects.data ?? []).length === 0 ? (
            <EmptyState title="No integration projects" hint="Create a workstream to start tracking milestones and budget." />
          ) : (
            <ul className="space-y-1">
              {(projects.data ?? []).map((p) => (
                <li key={p.id}>
                  <button
                    onClick={() => setSelectedId(p.id)}
                    className={`flex w-full items-center justify-between gap-2 rounded px-2.5 py-2 text-left text-[12.5px] transition-colors ${
                      p.id === activeId ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-850'
                    }`}
                  >
                    <span className="truncate">{p.name}</span>
                    <Badge
                      tone={
                        p.status === 'complete'
                          ? 'positive'
                          : p.status === 'in_progress'
                            ? 'blue'
                            : 'neutral'
                      }
                    >
                      {humanize(p.status)}
                    </Badge>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <div className="space-y-4 lg:col-span-2">
          {activeId && rollup.data && (
            <Grid cols={4}>
              <KpiTile
                label="Completion"
                value={formatPct(rollup.data.completion_pct)}
                sub={`${rollup.data.milestones_complete}/${rollup.data.milestones_total} milestones`}
              />
              <KpiTile
                label="Overdue"
                value={String(rollup.data.milestones_overdue)}
                sub={
                  rollup.data.days_to_planned_end === null
                    ? 'no planned end'
                    : `${rollup.data.days_to_planned_end} days to planned end`
                }
                tone={rollup.data.milestones_overdue > 0 ? 'negative' : 'positive'}
              />
              <KpiTile
                label="Budget used"
                value={
                  rollup.data.budget_utilization === null
                    ? '—'
                    : formatPct(rollup.data.budget_utilization)
                }
                sub={`spent ${formatMoney(rollup.data.actual_cost, 'USD', { compact: true })}`}
                tone={
                  (rollup.data.budget_utilization ?? 0) > 1 ? 'negative' : (rollup.data.budget_utilization ?? 0) > 0.9 ? 'warn' : 'positive'
                }
              />
              <KpiTile
                label="Schedule"
                value={humanize(rollup.data.schedule_health)}
                sub={`variance ${formatMoney(rollup.data.budget_variance, 'USD', { compact: true })}`}
                tone={HEALTH_TONES[rollup.data.schedule_health] ?? 'neutral'}
              />
            </Grid>
          )}

          <Panel
            title="Milestones"
            subtitle="Update status or completion; the project rollup recomputes on write"
            actions={activeId && <AddMilestone projectId={activeId} onDone={() => milestones.reload()} />}
          >
            {milestones.loading ? (
              <Spinner label="Loading milestones" />
            ) : milestones.error ? (
              <ErrorBanner message={milestones.error} onRetry={milestones.reload} />
            ) : (milestones.data ?? []).length === 0 ? (
              <p className="text-[12px] text-ink-500">No milestones in this project yet.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Title</Th>
                    <Th>Owner</Th>
                    <Th>Due</Th>
                    <Th>Status</Th>
                    <Th align="right">Completion</Th>
                    <Th align="right">Budget</Th>
                    <Th align="right">Actual</Th>
                  </tr>
                </thead>
                <tbody>
                  {(milestones.data ?? []).map((m) => (
                    <MilestoneRow key={m.id} milestone={m} onChanged={() => milestones.reload()} />
                  ))}
                </tbody>
              </Table>
            )}
          </Panel>

          {rollup.loading && <Spinner label="Loading rollup" />}
          {rollup.error && <ErrorBanner message={rollup.error} onRetry={rollup.reload} />}
        </div>
      </div>
    </div>
  )
}

function AddMilestone({ projectId, onDone }: { projectId: string; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [due, setDue] = useState('')
  const [budget, setBudget] = useState('0')

  const create = useMutation(async () => {
    await api.post<Milestone>('/api/v1/integration/milestones', {
      project_id: projectId,
      title: title.trim(),
      due_date: due || null,
      budget: Number(budget) || 0,
    })
    setTitle('')
    setDue('')
    setBudget('0')
    onDone()
    setOpen(false)
  })

  if (!open) {
    return (
      <Button size="sm" onClick={() => setOpen(true)}>
        + Milestone
      </Button>
    )
  }

  return (
    <div className="flex items-end gap-2">
      <Field label="Title">
        <Input value={title} onChange={(e) => setTitle(e.target.value)} className="w-44 py-1" />
      </Field>
      <Field label="Due">
        <Input type="date" value={due} onChange={(e) => setDue(e.target.value)} className="py-1" />
      </Field>
      <Field label="Budget">
        <Input value={budget} onChange={(e) => setBudget(e.target.value)} className="w-24 py-1" />
      </Field>
      <Button
        size="sm"
        variant="primary"
        disabled={create.pending || !title.trim()}
        onClick={() => void create.run()}
      >
        Add
      </Button>
      <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
        Done
      </Button>
      {create.error && <span className="text-[11px] text-neg-400">{create.error}</span>}
    </div>
  )
}

function MilestoneRow({ milestone, onChanged }: { milestone: Milestone; onChanged: () => void }) {
  const update = useMutation(async (patch: Partial<Milestone>) => {
    await api.patch<Milestone>(`/api/v1/integration/milestones/${milestone.id}`, patch)
    onChanged()
  })

  return (
    <Row>
      <Td className="text-ink-100">{milestone.title}</Td>
      <Td className="text-ink-400">{milestone.owner || '—'}</Td>
      <Td className="text-ink-400">{formatDate(milestone.due_date)}</Td>
      <Td>
        <Select
          value={milestone.status}
          onChange={(e) => void update.run({ status: e.target.value })}
          className="py-0.5 text-[11.5px]"
        >
          {['not_started', 'in_progress', 'blocked', 'complete'].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </Select>
        {update.error && <span className="ml-1 text-[10.5px] text-neg-400">failed</span>}
      </Td>
      <Td align="right" className="text-ink-200">
        <div className="flex items-center justify-end gap-2">
          <div className="h-1.5 w-16 overflow-hidden rounded bg-ink-700">
            <div
              className="h-full bg-accent-500"
              style={{ width: `${Math.max(0, Math.min(100, milestone.completion_pct * 100))}%` }}
            />
          </div>
          <span className="tnum w-10 text-right">{formatPct(milestone.completion_pct)}</span>
        </div>
      </Td>
      <Td align="right" className="text-ink-300">
        {formatMoney(milestone.budget, 'USD', { compact: true })}
      </Td>
      <Td align="right" className="text-ink-300">
        {formatMoney(milestone.actual_cost, 'USD', { compact: true })}
      </Td>
    </Row>
  )
}

/* ---------------------------------------------------------------- synergies */

function SynergiesTab({ dealId }: { dealId: string }) {
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({
    name: '',
    synergy_type: 'cost',
    department: '',
    owner: '',
    expected_value: '0',
    implementation_cost: '0',
    realized_value: '0',
    evidence: '',
    is_disclosed: false,
  })

  const realization = useAsync<RealizationResponse>(
    () => api.get<RealizationResponse>(`/api/v1/integration/synergies/${dealId}/realization`),
    [dealId],
  )
  const synergies = useAsync<Synergy[]>(
    () => api.get<Synergy[]>('/api/v1/integration/synergies', { deal_id: dealId }),
    [dealId],
  )

  const create = useMutation(async () => {
    await api.post<Synergy>('/api/v1/integration/synergies', {
      deal_id: dealId,
      name: form.name.trim(),
      synergy_type: form.synergy_type,
      department: form.department.trim(),
      owner: form.owner.trim(),
      expected_value: Number(form.expected_value) || 0,
      implementation_cost: Number(form.implementation_cost) || 0,
      realized_value: Number(form.realized_value) || 0,
      evidence: form.evidence.trim(),
      is_disclosed: form.is_disclosed,
    })
    await realization.reload()
    await synergies.reload()
    setCreating(false)
    setForm({ ...form, name: '', evidence: '' })
  })

  const totals = realization.data?.totals
  const items = realization.data?.items ?? []

  return (
    <div className="space-y-4">
      <Grid cols={4}>
        <KpiTile label="Expected" value={formatMoney(totals?.expected, 'USD', { compact: true })} sub="as underwritten" />
        <KpiTile label="Effective" value={formatMoney(totals?.effective, 'USD', { compact: true })} sub="revised where set" />
        <KpiTile label="Realized" value={formatMoney(totals?.realized, 'USD', { compact: true })} sub="evidence-backed" />
        <KpiTile
          label="Variance"
          value={totals?.variance_pct === null || totals?.variance_pct === undefined ? '—' : formatPct(totals.variance_pct)}
          sub={`net of ${formatMoney(totals?.cost, 'USD', { compact: true })} cost`}
          tone={(totals?.variance ?? 0) >= 0 ? 'positive' : 'negative'}
        />
      </Grid>

      <Panel
        title="Realization detail"
        subtitle="Expected → revised → realized, with variance"
        actions={
          <Button size="sm" variant="primary" onClick={() => setCreating((v) => !v)}>
            {creating ? 'Cancel' : '+ Synergy'}
          </Button>
        }
      >
        {creating && (
          <form
            className="mb-3 grid gap-2 border-b border-ink-700 pb-3 md:grid-cols-4"
            onSubmit={async (e) => {
              e.preventDefault()
              if (!form.name.trim()) return
              const ok = await create.run()
              if (ok !== null || !create.error) return
            }}
          >
            <Field label="Name" required>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </Field>
            <Field label="Type">
              <Select
                value={form.synergy_type}
                onChange={(e) => setForm({ ...form, synergy_type: e.target.value })}
              >
                {['cost', 'revenue', 'capital', 'tax'].map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </Select>
            </Field>
            <Field label="Expected">
              <Input
                value={form.expected_value}
                onChange={(e) => setForm({ ...form, expected_value: e.target.value })}
              />
            </Field>
            <Field label="Implementation cost">
              <Input
                value={form.implementation_cost}
                onChange={(e) => setForm({ ...form, implementation_cost: e.target.value })}
              />
            </Field>
            <Field label="Realized to date">
              <Input
                value={form.realized_value}
                onChange={(e) => setForm({ ...form, realized_value: e.target.value })}
              />
            </Field>
            <Field label="Department">
              <Input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} />
            </Field>
            <Field label="Owner">
              <Input value={form.owner} onChange={(e) => setForm({ ...form, owner: e.target.value })} />
            </Field>
            <Field label="Evidence" hint="where the realized figure comes from">
              <Input value={form.evidence} onChange={(e) => setForm({ ...form, evidence: e.target.value })} />
            </Field>
            <label className="flex items-center gap-2 text-[11.5px] text-ink-300">
              <input
                type="checkbox"
                checked={form.is_disclosed}
                onChange={(e) => setForm({ ...form, is_disclosed: e.target.checked })}
                className="accent-accent-500"
              />
              Disclosed by the parties
            </label>
            <div>
              <Button type="submit" size="sm" variant="primary" disabled={create.pending}>
                {create.pending ? 'Saving…' : 'Add'}
              </Button>
            </div>
            {create.error && <div className="md:col-span-4"><ErrorBanner message={create.error} /></div>}
          </form>
        )}

        {realization.loading ? (
          <Spinner label="Loading realization" />
        ) : realization.error ? (
          <ErrorBanner message={realization.error} onRetry={realization.reload} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No synergies recorded"
            hint="Add the cost, revenue, capital and tax synergies you underwrite, then record what was realized against them."
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Synergy</Th>
                <Th>Type</Th>
                <Th align="right">Expected</Th>
                <Th align="right">Effective</Th>
                <Th align="right">Realized</Th>
                <Th align="right">Variance</Th>
                <Th align="right">Net</Th>
                <Th>Evidence</Th>
              </tr>
            </thead>
            <tbody>
              {items.map((it) => (
                <Row key={it.id}>
                  <Td className="text-ink-100">
                    {it.name}{' '}
                    {it.is_disclosed && <Badge tone="blue">disclosed</Badge>}
                  </Td>
                  <Td className="text-ink-400">{it.synergy_type}</Td>
                  <Td align="right" className="text-ink-300">
                    {formatMoney(it.expected_value, 'USD', { compact: true })}
                  </Td>
                  <Td align="right" className="text-ink-300">
                    {formatMoney(it.effective_value, 'USD', { compact: true })}
                  </Td>
                  <Td align="right" className="text-ink-100">
                    {formatMoney(it.realized_value, 'USD', { compact: true })}
                  </Td>
                  <Td align="right" className={it.variance >= 0 ? 'text-pos-400' : 'text-neg-400'}>
                    {formatMoney(it.variance, 'USD', { compact: true })}
                    <span className="ml-1 text-[10.5px] text-ink-500">
                      {it.variance_pct === null ? '' : formatPct(it.variance_pct)}
                    </span>
                  </Td>
                  <Td align="right" className="text-ink-200">
                    {formatMoney(it.net_realized, 'USD', { compact: true })}
                  </Td>
                  <Td className="max-w-[200px] truncate text-ink-400" title={it.evidence}>
                    {it.evidence || '—'}
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        )}
        {realization.data?.note && (
          <p className="mt-2 text-[11px] text-ink-500">{realization.data.note}</p>
        )}
      </Panel>

      {items.length > 0 && (
        <Panel title="Expected vs realized" subtitle="By synergy line">
          <Chart
            height={300}
            data={[
              {
                type: 'bar',
                name: 'Effective',
                x: items.map((i) => i.name),
                y: items.map((i) => i.effective_value),
                marker: { color: CHART_PALETTE[7] },
              },
              {
                type: 'bar',
                name: 'Realized',
                x: items.map((i) => i.name),
                y: items.map((i) => i.realized_value),
                marker: { color: CHART_PALETTE[1] },
              },
            ]}
            layout={{ barmode: 'group', yaxis: { title: { text: 'USD' } } }}
            caption="Realized values are user-entered with an evidence field; they are not model outputs."
          />
        </Panel>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ actuals */

function ActualsTab({ dealId }: { dealId: string }) {
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({
    metric: '',
    period_type: 'quarter',
    period_end: '',
    value: '',
    currency: 'USD',
    source: 'manual',
    source_ref: '',
  })

  const vsPlan = useAsync<{
    deal_id: string
    rows: {
      metric: string
      period_end: string
      period_type: string
      actual: number
      currency: string
      source: string
      source_ref: string | null
      plan: number | null
      variance: number | null
      tracked: boolean
    }[]
    note: string
  }>(() => api.get(`/api/v1/integration/actuals/${dealId}/vs-plan`), [dealId])

  const actuals = useAsync<ActualResult[]>(
    () => api.get<ActualResult[]>('/api/v1/integration/actuals', { deal_id: dealId }),
    [dealId],
  )

  const create = useMutation(async () => {
    if (!form.metric.trim() || !form.period_end) throw new Error('Metric and period end are required.')
    const value = Number(form.value)
    if (!Number.isFinite(value)) throw new Error(`"${form.value}" is not a number.`)
    await api.post<ActualResult>('/api/v1/integration/actuals', {
      deal_id: dealId,
      metric: form.metric.trim(),
      period_type: form.period_type,
      period_end: form.period_end,
      value,
      currency: form.currency,
      source: form.source,
      source_ref: form.source_ref.trim() || null,
    })
    await vsPlan.reload()
    await actuals.reload()
    setCreating(false)
    setForm({ ...form, metric: '', value: '', source_ref: '' })
  })

  return (
    <div className="space-y-4">
      <Panel
        title="Imported actuals"
        subtitle="Every row carries its own source; nothing here is derived from the model"
        actions={
          <Button size="sm" variant="primary" onClick={() => setCreating((v) => !v)}>
            {creating ? 'Cancel' : '+ Actual'}
          </Button>
        }
      >
        {creating && (
          <form
            className="mb-3 grid gap-2 border-b border-ink-700 pb-3 md:grid-cols-3"
            onSubmit={async (e) => {
              e.preventDefault()
              const ok = await create.run()
              if (ok !== null || !create.error) return
            }}
          >
            <Field label="Metric" required>
              <Input value={form.metric} onChange={(e) => setForm({ ...form, metric: e.target.value })} />
            </Field>
            <Field label="Period type">
              <Select
                value={form.period_type}
                onChange={(e) => setForm({ ...form, period_type: e.target.value })}
              >
                {['month', 'quarter', 'year'].map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </Select>
            </Field>
            <Field label="Period end" required>
              <Input
                type="date"
                value={form.period_end}
                onChange={(e) => setForm({ ...form, period_end: e.target.value })}
              />
            </Field>
            <Field label="Value" required>
              <Input value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
            </Field>
            <Field label="Source">
              <Select value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })}>
                {['manual', 'earnings_release', 'filing', 'import'].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </Select>
            </Field>
            <Field label="Source ref" hint="accession, URL or page">
              <Input value={form.source_ref} onChange={(e) => setForm({ ...form, source_ref: e.target.value })} />
            </Field>
            <div>
              <Button type="submit" size="sm" variant="primary" disabled={create.pending}>
                {create.pending ? 'Saving…' : 'Add actual'}
              </Button>
            </div>
            {create.error && <div className="md:col-span-3"><ErrorBanner message={create.error} /></div>}
          </form>
        )}

        {vsPlan.loading ? (
          <Spinner label="Loading actuals" />
        ) : vsPlan.error ? (
          <ErrorBanner message={vsPlan.error} onRetry={vsPlan.reload} />
        ) : (vsPlan.data?.rows ?? []).length === 0 ? (
          <p className="text-[12px] text-ink-500">
            No actuals imported yet. Rows appear here once you record a realised figure.
          </p>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Metric</Th>
                <Th>Period</Th>
                <Th align="right">Actual</Th>
                <Th align="right">Plan</Th>
                <Th align="right">Variance</Th>
                <Th>Tracked</Th>
                <Th>Source</Th>
              </tr>
            </thead>
            <tbody>
              {(vsPlan.data?.rows ?? []).map((row, i) => (
                <Row key={`${row.metric}-${row.period_end}-${i}`}>
                  <Td className="text-ink-100">{row.metric}</Td>
                  <Td className="text-ink-400">
                    {formatDate(row.period_end)} · {row.period_type}
                  </Td>
                  <Td align="right" className="text-ink-100">
                    {formatMoney(row.actual, row.currency)}
                  </Td>
                  <Td align="right" className="text-ink-300">
                    {row.plan === null ? '—' : formatMoney(row.plan, row.currency)}
                  </Td>
                  <Td align="right" className={row.variance === null ? 'text-ink-500' : row.variance >= 0 ? 'text-pos-400' : 'text-neg-400'}>
                    {row.variance === null ? '—' : formatMoney(row.variance, row.currency)}
                  </Td>
                  <Td>
                    <Badge tone={row.tracked ? 'teal' : 'warn'}>{row.tracked ? 'tracked' : 'untracked'}</Badge>
                  </Td>
                  <Td className="max-w-[180px] truncate text-ink-400" title={row.source_ref ?? undefined}>
                    {row.source}
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        )}
        {vsPlan.data?.note && <p className="mt-2 text-[11px] text-ink-500">{vsPlan.data.note}</p>}
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Recorded actuals" subtitle="Raw rows with provenance">
          {actuals.loading ? (
            <Spinner label="Loading actuals" />
          ) : actuals.error ? (
            <ErrorBanner message={actuals.error} onRetry={actuals.reload} />
          ) : (actuals.data ?? []).length === 0 ? (
            <p className="text-[12px] text-ink-500">Nothing recorded.</p>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Metric</Th>
                  <Th>Period</Th>
                  <Th align="right">Value</Th>
                  <Th>Source</Th>
                  <Th>Reference</Th>
                </tr>
              </thead>
              <tbody>
                {(actuals.data ?? []).map((a) => (
                  <Row key={a.id}>
                    <Td className="text-ink-100">{a.metric}</Td>
                    <Td className="text-ink-400">{formatDate(a.period_end)}</Td>
                    <Td align="right" className="text-ink-100">
                      {formatMoney(a.value, a.currency)}
                    </Td>
                    <Td className="text-ink-400">{a.source}</Td>
                    <Td className="max-w-[160px] truncate text-ink-500" title={a.source_ref ?? undefined}>
                      {a.source_ref || '—'}
                    </Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}
        </Panel>

        <Panel title="Plan vs actual" subtitle="Timeline of imported figures">
          {(vsPlan.data?.rows ?? []).length === 0 ? (
            <p className="text-[12px] text-ink-500">No data to plot.</p>
          ) : (
            <Chart
              height={280}
              data={[
                {
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: 'Actual',
                  x: (vsPlan.data?.rows ?? []).map((r) => formatDate(r.period_end)),
                  y: (vsPlan.data?.rows ?? []).map((r) => r.actual),
                  line: { color: CHART_PALETTE[0], width: 2 },
                },
                {
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: 'Plan',
                  x: (vsPlan.data?.rows ?? []).map((r) => formatDate(r.period_end)),
                  y: (vsPlan.data?.rows ?? []).map((r) => r.plan),
                  line: { color: CHART_PALETTE[7], width: 2, dash: 'dot' },
                  connectgaps: false,
                },
              ]}
              layout={{ yaxis: { title: { text: 'USD' } }, hovermode: 'x unified' }}
              caption="Plan points are absent until a model run publishes a matching metric; gaps are gaps, not zeros."
            />
          )}
        </Panel>
      </div>

      <NoticeBar>
        {(actuals.data?.length ?? 0)} actual(s) recorded. Actuals are evidence-bearing inputs, never model
        outputs — a row with no matching plan is reported as untracked rather than as zero variance.
      </NoticeBar>

      <Panel title="Import CSV / Excel actuals" subtitle="Upload columns: metric, period_end (YYYY-MM-DD), value">
        <ActualsImportForm
          dealId={dealId}
          onImported={async () => {
            await actuals.reload()
            await vsPlan.reload()
          }}
        />
      </Panel>
    </div>
  )
}

function ActualsImportForm({ dealId, onImported }: { dealId: string; onImported: () => Promise<void> }) {
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function onUpload(file: File | undefined) {
    if (!file) return
    setBusy(true)
    setErr(null)
    setMsg(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const token = getAccessToken()
      const res = await fetch(`/api/v1/integration/actuals/import?deal_id=${encodeURIComponent(dealId)}`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      })
      if (!res.ok) throw new Error(await res.text())
      const data = (await res.json()) as { created: number; updated: number; source: string }
      setMsg(`Imported via ${data.source}: ${data.created} created, ${data.updated} updated.`)
      await onImported()
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-2">
      <input
        type="file"
        accept=".csv,.xlsx,.xlsm"
        disabled={busy}
        onChange={(e) => void onUpload(e.target.files?.[0])}
        className="text-[12px] text-ink-300 file:mr-3 file:rounded file:border file:border-ink-600 file:bg-ink-800 file:px-3 file:py-1 file:text-[11.5px] file:text-ink-100"
      />
      {msg && <NoticeBar>{msg}</NoticeBar>}
      {err && <ErrorBanner message={err} />}
    </div>
  )
}

interface AttributionResponse {
  deal_id: string
  components: { driver: string; expected: number; realized: number; kind: string }[]
  total_expected_net_value: number
  total_realized_net_value: number
}

function AttributionTab({ dealId }: { dealId: string }) {
  const attr = useAsync<AttributionResponse>(
    () => api.get<AttributionResponse>(`/api/v1/integration/${dealId}/attribution`),
    [dealId],
  )

  if (attr.loading) return <Spinner label="Computing value attribution" />
  if (attr.error) return <ErrorBanner message={attr.error} onRetry={attr.reload} />
  if (!attr.data) return null

  return (
    <div className="space-y-4">
      <Grid cols={2}>
        <KpiTile
          label="Expected net value creation"
          value={formatMoney(attr.data.total_expected_net_value, 'USD', { compact: true })}
          sub="Expected synergies less planned integration budget"
        />
        <KpiTile
          label="Realized net value creation"
          value={formatMoney(attr.data.total_realized_net_value, 'USD', { compact: true })}
          sub="Realized synergies less actual integration spend"
          tone={attr.data.total_realized_net_value >= 0 ? 'positive' : 'negative'}
        />
      </Grid>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Value creation attribution" subtitle="Expected vs realized drivers">
          <Table>
            <thead>
              <tr>
                <Th>Driver</Th>
                <Th align="right">Expected</Th>
                <Th align="right">Realized</Th>
              </tr>
            </thead>
            <tbody>
              {attr.data.components.map((c) => (
                <Row key={c.driver}>
                  <Td className="text-ink-200">{c.driver}</Td>
                  <Td align="right" className="text-ink-300">{formatMoney(c.expected, 'USD', { compact: true })}</Td>
                  <Td align="right" className={c.realized >= 0 ? 'text-pos-400' : 'text-neg-400'}>
                    {formatMoney(c.realized, 'USD', { compact: true })}
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        </Panel>
        <Panel title="Expected vs realized chart">
          <Chart
            height={260}
            data={[
              {
                type: 'bar',
                name: 'Expected',
                x: attr.data.components.map((c) => c.driver),
                y: attr.data.components.map((c) => c.expected),
                marker: { color: CHART_PALETTE[0] },
              },
              {
                type: 'bar',
                name: 'Realized',
                x: attr.data.components.map((c) => c.driver),
                y: attr.data.components.map((c) => c.realized),
                marker: { color: CHART_PALETTE[2] },
              },
            ]}
            layout={{ barmode: 'group', yaxis: { title: { text: 'USD' } } }}
          />
        </Panel>
      </div>
    </div>
  )
}
