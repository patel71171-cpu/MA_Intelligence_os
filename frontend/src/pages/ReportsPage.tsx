import { useState } from 'react'
import { DealPicker, RequireDeal } from '../deals/DealPicker'
import { useDeals } from '../deals/DealContext'
import { useAsync, useMutation } from '../hooks/useAsync'
import { api, download } from '../lib/api'
import type { Report } from '../lib/types'
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  NoticeBar,
  Panel,
  Row,
  Select,
  Spinner,
  Table,
  Td,
  Th,
} from '../components/ui'
import { formatDateTime, formatNumber } from '../lib/format'

interface Checksum {
  report_id: string
  sha256: string
  size_bytes: number
  model_version: string
}

function bytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(2)} MB`
}

export function ReportsPage() {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-50">Reports</h1>
          <p className="mt-1 max-w-3xl text-[12.5px] text-ink-400">
            Excel and PDF deliverables built by the same deterministic engine. Each artefact carries a SHA-256 so a
            rebuild can be proven identical.
          </p>
        </div>
      </div>

      <DealPicker />

      <RequireDeal>
        <ReportsBody />
      </RequireDeal>
    </div>
  )
}

function ReportsBody() {
  const { current } = useDeals()
  const [kind, setKind] = useState<'excel' | 'pdf'>('excel')
  const [title, setTitle] = useState('')
  const [checksums, setChecksums] = useState<Record<string, Checksum>>({})
  const [downloadError, setDownloadError] = useState<string | null>(null)

  const reports = useAsync<Report[]>(
    () => api.get<Report[]>('/api/v1/reports', { deal_id: current?.id ?? '' }),
    [current?.id],
    Boolean(current),
  )

  const generate = useMutation(async () => {
    const created = await api.post<Report>('/api/v1/reports', {
      deal_id: current!.id,
      kind,
      title: title.trim(),
    })
    await reports.reload()
    setTitle('')
    return created
  })

  async function loadChecksum(report: Report) {
    setDownloadError(null)
    try {
      const sum = await api.get<Checksum>(`/api/v1/reports/${report.id}/checksum`)
      setChecksums((prev) => ({ ...prev, [report.id]: sum }))
    } catch (err) {
      setDownloadError(err instanceof Error ? err.message : String(err))
    }
  }

  const rows = reports.data ?? []
  const fixtureTickers = `${current?.acquirer_ticker || '—'}/${current?.target_ticker || '—'}`

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <Panel title="Generate deliverable" subtitle="Only deals with a committed fixture can produce a report">
          <div className="grid gap-3">
            <Field label="Format">
              <Select value={kind} onChange={(e) => setKind(e.target.value as 'excel' | 'pdf')}>
                <option value="excel">Excel workbook (.xlsx)</option>
                <option value="pdf">PDF report (.pdf)</option>
              </Select>
            </Field>
            <Field label="Title" hint="Defaults to the deal name and format.">
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={`${current?.name ?? 'Deal'} — ${kind.toUpperCase()}`}
                className="w-full rounded border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-[12.5px] text-ink-100 placeholder:text-ink-500 focus:border-accent-500 focus:outline-none"
              />
            </Field>
            <Button variant="primary" disabled={generate.pending} onClick={() => void generate.run()}>
              {generate.pending ? 'Building…' : `Generate ${kind.toUpperCase()}`}
            </Button>
            {generate.error && <ErrorBanner message={generate.error} />}
            <NoticeBar tone="warn">
              Fixture coverage is explicit: this build ships committed SEC data for Synopsys/ANSYS and Cisco/Splunk
              only. A deal on other tickers ({fixtureTickers}) returns an explicit 409 rather than a document full
              of placeholders.
            </NoticeBar>
          </div>
        </Panel>

        <Panel
          title="Generated reports"
          subtitle="Stored on disk, served through the API"
          className="lg:col-span-2"
          actions={<Badge tone="blue">{rows.length}</Badge>}
        >
          {reports.loading ? (
            <Spinner label="Loading reports" />
          ) : reports.error ? (
            <ErrorBanner message={reports.error} onRetry={reports.reload} />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No reports yet"
              hint="Generate an Excel workbook or PDF for this deal. Both are produced from committed fixtures by the deterministic engine."
            />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Title</Th>
                  <Th>Kind</Th>
                  <Th align="right">Size</Th>
                  <Th>Model version</Th>
                  <Th>Created</Th>
                  <Th align="right">Actions</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <Row key={r.id}>
                    <Td className="max-w-[260px] truncate text-ink-100" title={r.title}>
                      {r.title}
                    </Td>
                    <Td>
                      <Badge tone={r.kind === 'pdf' ? 'negative' : 'positive'}>{r.kind.toUpperCase()}</Badge>
                    </Td>
                    <Td align="right" className="tnum text-ink-300">
                      {bytes(r.size_bytes)}
                    </Td>
                    <Td className="text-ink-400">{r.model_version}</Td>
                    <Td className="text-ink-500">{formatDateTime(r.created_at)}</Td>
                    <Td align="right">
                      <div className="flex justify-end gap-1.5">
                        <Button
                          size="sm"
                          variant="primary"
                          onClick={async () => {
                            setDownloadError(null)
                            try {
                              const ext = r.kind === 'pdf' ? 'pdf' : 'xlsx'
                              const safe = r.title.replace(/[^\w.-]+/g, '_').slice(0, 60) || 'report'
                              await download(`/api/v1/reports/${r.id}/download`, `${safe}.${ext}`)
                            } catch (err) {
                              setDownloadError(err instanceof Error ? err.message : String(err))
                            }
                          }}
                        >
                          Download
                        </Button>
                        <Button size="sm" onClick={() => void loadChecksum(r)}>
                          SHA-256
                        </Button>
                      </div>
                    </Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}

          {downloadError && <div className="mt-3"><ErrorBanner message={downloadError} /></div>}

          {Object.keys(checksums).length > 0 && (
            <div className="mt-3 space-y-1.5">
              {Object.values(checksums).map((c) => (
                <div key={c.report_id} className="rounded border border-ink-700 bg-ink-900 px-3 py-2">
                  <div className="flex items-baseline justify-between gap-3 text-[11px]">
                    <span className="text-ink-400">report {c.report_id.slice(0, 8)}…</span>
                    <span className="tnum text-ink-500">
                      {formatNumber(c.size_bytes, 0)} bytes · model {c.model_version}
                    </span>
                  </div>
                  <code className="mt-1 block break-all font-mono text-[11px] text-teal-400">{c.sha256}</code>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <NoticeBar>
        Downloads are fetched with the same bearer token as the rest of the session — no public file URLs are
        exposed, and a missing artefact returns an explicit 410 telling you to regenerate it.
      </NoticeBar>
    </div>
  )
}
