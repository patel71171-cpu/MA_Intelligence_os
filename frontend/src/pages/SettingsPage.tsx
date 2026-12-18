import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { useWorkspace } from '../workspace/WorkspaceContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import type { Health, ValueKind } from '../lib/types'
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
  ProvenanceChip,
  Row,
  Select,
  Spinner,
  Table,
  Td,
  Th,
} from '../components/ui'
import { formatDateTime, formatNumber, humanize } from '../lib/format'

const PROVENANCE: { kind: ValueKind; meaning: string }[] = [
  { kind: 'reported_fact', meaning: 'Taken unchanged from a filed document (XBRL fact with accession and form).' },
  { kind: 'derived_metric', meaning: 'Computed from reported facts by a documented formula shown next to it.' },
  { kind: 'assumption', meaning: 'An analyst input you own. Editable, versioned and never presented as fact.' },
  { kind: 'model_output', meaning: 'Produced by the deterministic Python engine from the stated inputs.' },
  { kind: 'ai_commentary', meaning: 'Generated prose. Never a source of numbers; may be rejected or edited.' },
]

export function SettingsPage() {
  const { user, logout } = useAuth()
  const { workspaces, current, create, loading } = useWorkspace()
  const health = useAsync<Health>(() => api.get<Health>('/api/v1/health'), [])

  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [currency, setCurrency] = useState('USD')

  const createWs = useMutation(async () => {
    await create(name.trim(), description.trim(), currency)
    setName('')
    setDescription('')
    setOpen(false)
  })

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-50">Settings</h1>
          <p className="mt-1 max-w-3xl text-[12.5px] text-ink-400">
            Account, workspaces, service status and the provenance legend used throughout the product.
          </p>
        </div>
        <Button variant="secondary" onClick={logout}>
          Sign out
        </Button>
      </div>

      <Grid cols={4}>
        <KpiTile label="Signed in as" value={user?.email ?? '—'} sub={user?.full_name || 'no name set'} />
        <KpiTile
          label="Workspaces"
          value={formatNumber(workspaces.length, 0)}
          sub={current ? `current: ${current.name}` : 'none selected'}
        />
        <KpiTile
          label="Service"
          value={health.loading ? '…' : (health.data?.status ?? 'unreachable')}
          sub={health.data?.environment ?? ''}
          tone={health.data?.status === 'ok' ? 'positive' : 'warn'}
        />
        <KpiTile
          label="Engine"
          value={health.data?.financial_engine ?? '—'}
          sub={health.data?.offline_mode ? 'offline/cached data mode' : 'live provider mode'}
        />
      </Grid>

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel
          title="Account"
          subtitle="Local to this deployment"
        >
          <dl className="space-y-2 text-[12.5px]">
            {[
              ['Email', user?.email ?? '—'],
              ['Full name', user?.full_name || '—'],
              ['Status', user?.is_active ? 'active' : 'inactive'],
              ['User ID', user?.id ?? '—'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3 border-b border-ink-700/60 pb-1.5">
                <dt className="text-ink-400">{k}</dt>
                <dd className="tnum truncate text-ink-100" title={String(v)}>
                  {v}
                </dd>
              </div>
            ))}
          </dl>
          <div className="mt-3 text-[11px] leading-relaxed text-ink-500">
            The access token lives in <code>sessionStorage</code> and is cleared when the tab closes. A single
            silent refresh is attempted on 401 before the session is dropped.
          </div>
        </Panel>

        <Panel
          title="Workspaces"
          subtitle="Isolation boundary for deals, files and rankings"
          actions={
            <Button size="sm" variant="primary" onClick={() => setOpen((v) => !v)}>
              {open ? 'Cancel' : '+ New'}
            </Button>
          }
        >
          {open && (
            <form
              className="mb-3 space-y-2 border-b border-ink-700 pb-3"
              onSubmit={async (e) => {
                e.preventDefault()
                if (!name.trim()) return
                await createWs.run()
              }}
            >
              <Field label="Name" required>
                <Input value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
              <Field label="Description">
                <Input value={description} onChange={(e) => setDescription(e.target.value)} />
              </Field>
              <Field label="Reporting currency">
                <Select value={currency} onChange={(e) => setCurrency(e.target.value)}>
                  {['USD', 'EUR', 'GBP', 'JPY', 'CNY', 'INR'].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </Select>
              </Field>
              {createWs.error && <ErrorBanner message={createWs.error} />}
              <Button type="submit" size="sm" variant="primary" disabled={createWs.pending}>
                {createWs.pending ? 'Creating…' : 'Create workspace'}
              </Button>
            </form>
          )}

          {loading ? (
            <Spinner label="Loading workspaces" />
          ) : workspaces.length === 0 ? (
            <p className="text-[12px] text-ink-500">No workspaces yet — create one above.</p>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Currency</Th>
                  <Th align="right">Created</Th>
                </tr>
              </thead>
              <tbody>
                {workspaces.map((w) => (
                  <Row key={w.id}>
                    <Td className={w.id === current?.id ? 'text-ink-50' : 'text-ink-300'}>
                      {w.name}
                      {w.id === current?.id && (
                        <span className="ml-2">
                          <Badge tone="blue">current</Badge>
                        </span>
                      )}
                    </Td>
                    <Td className="text-ink-400">{w.currency}</Td>
                    <Td align="right" className="text-ink-500">
                      {formatDateTime(w.created_at)}
                    </Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}
        </Panel>

        <Panel title="Service status" subtitle="Live from /api/v1/health">
          {health.loading ? (
            <Spinner label="Loading status" />
          ) : health.error ? (
            <ErrorBanner message={health.error} onRetry={health.reload} />
          ) : (
            <dl className="space-y-2 text-[12.5px]">
              {[
                ['Application', health.data?.app ?? '—'],
                ['Environment', health.data?.environment ?? '—'],
                ['Financial engine', health.data?.financial_engine ?? '—'],
                ['AI provider', health.data?.ai_provider ?? '—'],
                ['Offline mode', health.data?.offline_mode ? 'enabled' : 'disabled'],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3 border-b border-ink-700/60 pb-1.5">
                  <dt className="text-ink-400">{k}</dt>
                  <dd className="tnum text-ink-100">{v}</dd>
                </div>
              ))}
            </dl>
          )}
          {health.data?.disclaimer && (
            <div className="mt-3">
              <NoticeBar>{health.data.disclaimer}</NoticeBar>
            </div>
          )}
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Provenance legend"
          subtitle="Every figure in the product carries one of these classes"
        >
          <div className="space-y-2.5">
            {PROVENANCE.map((p) => (
              <div key={p.kind} className="flex items-start gap-3 border-b border-ink-700/60 pb-2.5">
                <div className="w-40 shrink-0">
                  <ProvenanceChip kind={p.kind} />
                </div>
                <p className="text-[11.5px] leading-relaxed text-ink-400">{p.meaning}</p>
              </div>
            ))}
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-ink-500">
            AI commentary is classified separately and is never allowed to introduce, modify or round a number. If
            a figure has no source, the interface shows <span className="text-ink-300">—</span> rather than zero.
          </p>
        </Panel>

        <Panel title="Scoring & governance" subtitle="How decisions are recorded">
          <ul className="space-y-2.5 text-[12px] leading-relaxed text-ink-400">
            <li>
              <span className="text-ink-200">Versioned assumptions.</span> Every write bumps the version instead of
              overwriting, so a change of judgement never destroys history.
            </li>
            <li>
              <span className="text-ink-200">Invariant checks.</span> Model runs persist the engine's identity
              checks; a failed check is surfaced as a failure, not hidden.
            </li>
            <li>
              <span className="text-ink-200">Append-only audit.</span> Mutations are recorded and cannot be edited
              through the API.
            </li>
            <li>
              <span className="text-ink-200">Scoped access.</span> Deals, reports and simulations are only listed
              within workspaces you belong to; a foreign ID returns 404, so IDs cannot be probed.
            </li>
            <li>
              <span className="text-ink-200">Scoring weights.</span> Category weights are per workspace and can be
              inspected or changed on the{' '}
              <Link to="/comparison" className="text-accent-300 hover:text-accent-400">
                Comparison
              </Link>{' '}
              page.
            </li>
          </ul>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link to="/comparison">
              <Button size="sm">Open Comparison</Button>
            </Link>
            <Link to="/audit">
              <Button size="sm">Open Audit</Button>
            </Link>
          </div>
        </Panel>
      </div>

      <Panel title="Current workspace" subtitle={current?.description || 'No description'}>
        {current ? (
          <Table>
            <thead>
              <tr>
                <Th>Field</Th>
                <Th>Value</Th>
              </tr>
            </thead>
            <tbody>
              {[
                ['ID', current.id],
                ['Name', current.name],
                ['Reporting currency', current.currency],
                ['Created', formatDateTime(current.created_at)],
                ['Mode', humanize(current.description || 'n/a')],
              ].map(([k, v]) => (
                <Row key={k}>
                  <Td className="text-ink-400">{k}</Td>
                  <Td className="tnum text-ink-100">{v}</Td>
                </Row>
              ))}
            </tbody>
          </Table>
        ) : (
          <p className="text-[12px] text-ink-500">No workspace selected.</p>
        )}
      </Panel>
    </div>
  )
}
