import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useDeals } from '../deals/DealContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import type { Assumption, Deal } from '../lib/types'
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
  Textarea,
  Th,
} from '../components/ui'
import { formatDate, formatDateTime, humanize } from '../lib/format'

const STAGES = ['sourcing', 'diligence', 'negotiation', 'signed', 'closed', 'abandoned']
const RISK_LEVELS = ['low', 'medium', 'high']

interface DealForm {
  name: string
  mode: string
  acquirer_ticker: string
  target_ticker: string
  announce_date: string
  currency: string
  strategic_rationale: string
  regulatory_risk: string
  integration_complexity: string
}

const EMPTY_FORM: DealForm = {
  name: '',
  mode: 'hypothetical',
  acquirer_ticker: '',
  target_ticker: '',
  announce_date: '',
  currency: 'USD',
  strategic_rationale: '',
  regulatory_risk: 'medium',
  integration_complexity: 'medium',
}

function toPayload(form: DealForm): Record<string, unknown> {
  return {
    ...form,
    announce_date: form.announce_date || null,
  }
}

export function DealsPage() {
  const { deals, current, select, loading, error, reload, create, update, remove } = useDeals()
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState<DealForm>(EMPTY_FORM)
  const [editing, setEditing] = useState(false)
  const [editForm, setEditForm] = useState<DealForm>(EMPTY_FORM)
  const [localError, setLocalError] = useState<string | null>(null)

  const assumptions = useAsync<Assumption[]>(
    () => api.get<Assumption[]>(`/api/v1/deals/${current?.id ?? ''}/assumptions`),
    [current?.id],
    Boolean(current),
  )

  const createMut = useMutation(create)
  const updateMut = useMutation(update)
  const deleteMut = useMutation(remove)
  const cloneMut = useMutation(async (id: string) => api.post<Deal>(`/api/v1/deals/${id}/clone`))

  useEffect(() => {
    if (!current) return
    setEditForm({
      name: current.name,
      mode: current.mode,
      acquirer_ticker: current.acquirer_ticker,
      target_ticker: current.target_ticker,
      announce_date: current.announce_date ?? '',
      currency: current.currency,
      strategic_rationale: current.strategic_rationale,
      regulatory_risk: current.regulatory_risk,
      integration_complexity: current.integration_complexity,
    })
    setEditing(false)
    setLocalError(null)
  }, [current])

  async function onCreate(e: FormEvent) {
    e.preventDefault()
    setLocalError(null)
    if (!form.name.trim()) {
      setLocalError('Deal name is required.')
      return
    }
    const created = await createMut.run({ ...toPayload(form), name: form.name.trim() } as Partial<Deal>)
    if (created) {
      setCreating(false)
      setForm(EMPTY_FORM)
    }
  }

  async function onUpdate(e: FormEvent) {
    e.preventDefault()
    if (!current) return
    setLocalError(null)
    await updateMut.run(current.id, { ...toPayload(editForm), name: editForm.name.trim() } as Partial<Deal>)
    setEditing(false)
  }

  if (loading && deals.length === 0) return <Spinner label="Loading deals" />
  if (error) return <ErrorBanner message={error} onRetry={reload} />

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-50">Deals</h1>
          <p className="mt-1 text-[12.5px] text-ink-400">
            Pipeline, deal metadata and the versioned assumption set each model reads from.
          </p>
        </div>
        <Button variant="primary" onClick={() => setCreating((v) => !v)}>
          {creating ? 'Cancel' : '+ New deal'}
        </Button>
      </div>

      {creating && (
        <Panel title="Create deal" subtitle="Historical deals use committed SEC reference data; hypothetical deals run on your assumptions">
          <form onSubmit={onCreate} className="grid gap-3 md:grid-cols-3">
            <Field label="Name" required>
              <Input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Project Atlas"
              />
            </Field>
            <Field label="Mode" hint="historical = reference SEC case; hypothetical = your assumptions">
              <Select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
                <option value="hypothetical">hypothetical</option>
                <option value="historical">historical</option>
              </Select>
            </Field>
            <Field label="Currency">
              <Select value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })}>
                {['USD', 'EUR', 'GBP', 'JPY', 'CNY', 'INR'].map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </Select>
            </Field>
            <Field label="Acquirer ticker">
              <Input
                value={form.acquirer_ticker}
                onChange={(e) => setForm({ ...form, acquirer_ticker: e.target.value.toUpperCase() })}
                placeholder="SNPS"
              />
            </Field>
            <Field label="Target ticker">
              <Input
                value={form.target_ticker}
                onChange={(e) => setForm({ ...form, target_ticker: e.target.value.toUpperCase() })}
                placeholder="ANSS"
              />
            </Field>
            <Field label="Announce date">
              <Input
                type="date"
                value={form.announce_date}
                onChange={(e) => setForm({ ...form, announce_date: e.target.value })}
              />
            </Field>
            <Field label="Regulatory risk">
              <Select
                value={form.regulatory_risk}
                onChange={(e) => setForm({ ...form, regulatory_risk: e.target.value })}
              >
                {RISK_LEVELS.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </Select>
            </Field>
            <Field label="Integration complexity">
              <Select
                value={form.integration_complexity}
                onChange={(e) => setForm({ ...form, integration_complexity: e.target.value })}
              >
                {RISK_LEVELS.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </Select>
            </Field>
            <div className="md:col-span-3">
              <Field label="Strategic rationale">
                <Textarea
                  rows={2}
                  value={form.strategic_rationale}
                  onChange={(e) => setForm({ ...form, strategic_rationale: e.target.value })}
                  placeholder="Why this combination creates value"
                />
              </Field>
            </div>
            {(localError || createMut.error) && (
              <div className="md:col-span-3">
                <ErrorBanner message={localError ?? createMut.error ?? ''} />
              </div>
            )}
            <div className="md:col-span-3">
              <Button type="submit" variant="primary" disabled={createMut.pending}>
                {createMut.pending ? 'Creating…' : 'Create deal'}
              </Button>
            </div>
          </form>
        </Panel>
      )}

      {deals.length === 0 ? (
        <EmptyState
          title="No deals yet"
          hint="Create the first deal for this workspace. Add a real company in Research, then model a historical or hypothetical transaction."
          action={
            <Button variant="primary" onClick={() => setCreating(true)}>
              Create deal
            </Button>
          }
        />
      ) : (
        <Panel title="Pipeline" dense subtitle={`${deals.length} deal(s)`} actions={<Badge tone="blue">{deals.length}</Badge>}>
          <Table>
            <thead>
              <tr>
                <Th>Name</Th>
                <Th>Stage</Th>
                <Th>Pair</Th>
                <Th>Mode</Th>
                <Th>Announced</Th>
                <Th align="right">Updated</Th>
              </tr>
            </thead>
            <tbody>
              {deals.map((d) => (
                <Row key={d.id} onClick={() => select(d.id)}>
                  <Td className={d.id === current?.id ? 'font-medium text-ink-50' : 'text-ink-200'}>
                    <span
                      className={`mr-2 inline-block h-1.5 w-1.5 rounded-full ${
                        d.id === current?.id ? 'bg-accent-400' : 'bg-ink-600'
                      }`}
                    />
                    {d.name}
                  </Td>
                  <Td>
                    <Badge tone={d.stage === 'closed' ? 'positive' : d.stage === 'abandoned' ? 'negative' : 'blue'}>
                      {humanize(d.stage)}
                    </Badge>
                  </Td>
                  <Td className="tnum text-ink-300">
                    {d.acquirer_ticker || '—'} → {d.target_ticker || '—'}
                  </Td>
                  <Td className="text-ink-400">{d.mode}</Td>
                  <Td className="text-ink-400">{formatDate(d.announce_date)}</Td>
                  <Td align="right" className="text-ink-500">
                    {formatDateTime(d.updated_at)}
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        </Panel>
      )}

      {current && (
        <div className="grid gap-4 lg:grid-cols-3">
          <Panel
            title={`Deal detail — ${current.name}`}
            subtitle={`Created ${formatDate(current.created_at)} · ${current.currency}`}
            className="lg:col-span-2"
            actions={
              <div className="flex gap-2">
                <Button size="sm" onClick={() => setEditing((v) => !v)}>
                  {editing ? 'Cancel' : 'Edit'}
                </Button>
                <Button
                  size="sm"
                  onClick={async () => {
                    const copy = await cloneMut.run(current.id)
                    if (copy) select(copy.id)
                  }}
                  disabled={cloneMut.pending}
                  title="Duplicate this deal and its assumptions"
                >
                  Clone
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={deleteMut.pending}
                  onClick={async () => {
                    if (!window.confirm(`Delete "${current.name}" and all its model runs?`)) return
                    const ok = await deleteMut.run(current.id)
                    if (ok !== null || !deleteMut.error) reload()
                  }}
                >
                  Delete
                </Button>
              </div>
            }
          >
            {deleteMut.error && <div className="mb-3"><ErrorBanner message={deleteMut.error} /></div>}
            {cloneMut.error && <div className="mb-3"><ErrorBanner message={cloneMut.error} /></div>}

            {editing ? (
              <form onSubmit={onUpdate} className="grid gap-3 md:grid-cols-2">
                <Field label="Name" required>
                  <Input
                    value={editForm.name}
                    onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                  />
                </Field>
                <Field label="Stage">
                  <Select
                    value={current.stage}
                    onChange={(e) => void update(current.id, { stage: e.target.value } as Partial<Deal>)}
                  >
                    {STAGES.map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </Select>
                </Field>
                <Field label="Announce date">
                  <Input
                    type="date"
                    value={editForm.announce_date}
                    onChange={(e) => setEditForm({ ...editForm, announce_date: e.target.value })}
                  />
                </Field>
                <Field label="Regulatory risk">
                  <Select
                    value={editForm.regulatory_risk}
                    onChange={(e) => setEditForm({ ...editForm, regulatory_risk: e.target.value })}
                  >
                    {RISK_LEVELS.map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </Select>
                </Field>
                <Field label="Integration complexity">
                  <Select
                    value={editForm.integration_complexity}
                    onChange={(e) => setEditForm({ ...editForm, integration_complexity: e.target.value })}
                  >
                    {RISK_LEVELS.map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </Select>
                </Field>
                <div className="md:col-span-2">
                  <Field label="Strategic rationale">
                    <Textarea
                      rows={3}
                      value={editForm.strategic_rationale}
                      onChange={(e) => setEditForm({ ...editForm, strategic_rationale: e.target.value })}
                    />
                  </Field>
                </div>
                {updateMut.error && (
                  <div className="md:col-span-2">
                    <ErrorBanner message={updateMut.error} />
                  </div>
                )}
                <div>
                  <Button type="submit" variant="primary" disabled={updateMut.pending}>
                    {updateMut.pending ? 'Saving…' : 'Save changes'}
                  </Button>
                </div>
              </form>
            ) : (
              <dl className="grid gap-x-6 gap-y-2.5 text-[12.5px] sm:grid-cols-2">
                {[
                  ['Stage', humanize(current.stage)],
                  ['Mode', current.mode],
                  ['Acquirer', current.acquirer_ticker || '—'],
                  ['Target', current.target_ticker || '—'],
                  ['Announced', formatDate(current.announce_date)],
                  ['Closed', formatDate(current.close_date)],
                  ['Currency', current.currency],
                  ['Regulatory risk', humanize(current.regulatory_risk)],
                  ['Integration complexity', humanize(current.integration_complexity)],
                  ['Updated', formatDateTime(current.updated_at)],
                ].map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-4 border-b border-ink-700/60 pb-1.5">
                    <dt className="text-ink-400">{k}</dt>
                    <dd className="tnum text-ink-100">{v}</dd>
                  </div>
                ))}
                <div className="sm:col-span-2">
                  <dt className="text-ink-400">Strategic rationale</dt>
                  <dd className="mt-1 whitespace-pre-wrap text-ink-200">
                    {current.strategic_rationale || '— none recorded —'}
                  </dd>
                </div>
              </dl>
            )}
          </Panel>

          <AssumptionsPanel
            dealId={current.id}
            assumptions={assumptions.data ?? []}
            loading={assumptions.loading}
            error={assumptions.error}
            onReload={assumptions.reload}
          />
        </div>
      )}
    </div>
  )
}

function AssumptionsPanel({
  dealId,
  assumptions,
  loading,
  error,
  onReload,
}: {
  dealId: string
  assumptions: Assumption[]
  loading: boolean
  error: string | null
  onReload: () => void
}) {
  const [key, setKey] = useState('')
  const [value, setValue] = useState('')
  const [unit, setUnit] = useState('')
  const [rationale, setRationale] = useState('')
  const [source, setSource] = useState('')
  const [disclosed, setDisclosed] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)

  const save = useMutation(async () => {
    const numeric = value.trim() === '' ? null : Number(value)
    if (value.trim() !== '' && !Number.isFinite(numeric)) {
      throw new Error(`"${value}" is not a number; leave blank for a text assumption.`)
    }
    await api.put<Assumption[]>(`/api/v1/deals/${dealId}/assumptions`, [
      {
        key: key.trim(),
        value: numeric,
        text_value: numeric === null ? value.trim() || null : null,
        unit: unit.trim(),
        rationale: rationale.trim(),
        source: source.trim(),
        is_disclosed: disclosed,
      },
    ])
  })

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setLocalError(null)
    if (!key.trim()) {
      setLocalError('Assumption key is required.')
      return
    }
    const ok = await save.run()
    if (ok !== null || !save.error) {
      setKey('')
      setValue('')
      setUnit('')
      setRationale('')
      setSource('')
      onReload()
    } else {
      setLocalError(save.error)
    }
  }

  return (
    <Panel
      title="Assumptions"
      subtitle="Versioned; writes bump the version instead of overwriting"
      actions={<Badge tone={assumptions.length ? 'warn' : 'neutral'}>{assumptions.length}</Badge>}
    >
      {loading ? (
        <Spinner label="Loading assumptions" />
      ) : error ? (
        <ErrorBanner message={error} onRetry={onReload} />
      ) : assumptions.length === 0 ? (
        <p className="mb-3 text-[12px] text-ink-500">
          No assumptions stored. Add the inputs the ranking engine and models read.
        </p>
      ) : (
        <div className="mb-3 max-h-64 overflow-y-auto">
          <Table>
            <thead>
              <tr>
                <Th>Key</Th>
                <Th align="right">Value</Th>
                <Th>Kind</Th>
              </tr>
            </thead>
            <tbody>
              {assumptions.map((a) => (
                <Row key={a.id}>
                  <Td className="font-medium text-ink-100" title={a.rationale || a.source || undefined}>
                    {a.key}
                  </Td>
                  <Td align="right" className="text-ink-200">
                    {a.value ?? a.text_value ?? '—'}
                    {a.unit ? <span className="ml-1 text-ink-500">{a.unit}</span> : null}
                  </Td>
                  <Td>
                    <Badge tone={a.is_disclosed ? 'blue' : 'warn'}>
                      {a.is_disclosed ? 'disclosed' : `v${a.version}`}
                    </Badge>
                  </Td>
                </Row>
              ))}
            </tbody>
          </Table>
        </div>
      )}

      <form onSubmit={onSubmit} className="space-y-2 border-t border-ink-700 pt-3">
        <div className="grid grid-cols-2 gap-2">
          <Field label="Key" required>
            <Input value={key} onChange={(e) => setKey(e.target.value)} placeholder="ev_ebitda" />
          </Field>
          <Field label="Value" hint="number, or text">
            <Input value={value} onChange={(e) => setValue(e.target.value)} placeholder="12.5" />
          </Field>
          <Field label="Unit">
            <Input value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="x" />
          </Field>
          <Field label="Source">
            <Input value={source} onChange={(e) => setSource(e.target.value)} placeholder="10-K p.42" />
          </Field>
        </div>
        <Field label="Rationale">
          <Input value={rationale} onChange={(e) => setRationale(e.target.value)} placeholder="Why this value" />
        </Field>
        <label className="flex items-center gap-2 text-[11.5px] text-ink-300">
          <input
            type="checkbox"
            checked={disclosed}
            onChange={(e) => setDisclosed(e.target.checked)}
            className="accent-accent-500"
          />
          Disclosed by the parties (stored as a reported fact)
        </label>
        {(localError || save.error) && <ErrorBanner message={localError ?? save.error ?? ''} />}
        <Button type="submit" size="sm" variant="primary" disabled={save.pending}>
          {save.pending ? 'Saving…' : 'Save assumption'}
        </Button>
      </form>
    </Panel>
  )
}
