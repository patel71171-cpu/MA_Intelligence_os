import { useDeals } from './DealContext'
import { EmptyState, ErrorBanner, NoticeBar, Spinner } from '../components/ui'
import { formatDate, humanize } from '../lib/format'
import type { ReactNode } from 'react'

/**
 * Shared deal selector. Pages that operate on a single deal render this at the
 * top so the rest of the page can assume `current` is set (they show an
 * empty state otherwise).
 */
export function DealPicker({ label = 'Deal' }: { label?: string }) {
  const { deals, current, select, loading, error, reload } = useDeals()

  if (loading && deals.length === 0) return <Spinner label="Loading deals" />
  if (error) return <ErrorBanner message={error} onRetry={reload} />
  if (deals.length === 0) {
    return (
      <EmptyState
        title="No deals in this workspace"
        hint="Create a deal from the Deals page. Assumptions, model runs and integration tasks all hang off a deal."
      />
    )
  }

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-ink-700 bg-ink-850 px-4 py-3">
      <label className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-ink-400">
        {label}
        <select
          value={current?.id ?? ''}
          onChange={(e) => select(e.target.value)}
          className="max-w-md rounded border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-[12.5px] normal-case tracking-normal text-ink-100 focus:border-accent-500 focus:outline-none"
        >
          {deals.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </label>
      {current && (
        <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-ink-400">
          <span className="rounded border border-ink-600 px-1.5 py-0.5 font-medium text-ink-200">
            {humanize(current.stage)}
          </span>
          {current.acquirer_ticker && (
            <span className="tnum">
              {current.acquirer_ticker} → {current.target_ticker || '?'}
            </span>
          )}
          {current.announce_date && <span>announced {formatDate(current.announce_date)}</span>}
          <span className="text-ink-500">{current.currency}</span>
        </div>
      )}
    </div>
  )
}

/** Wraps page content, showing a placeholder until a deal is chosen. */
export function RequireDeal({ children }: { children: ReactNode }) {
  const { current, deals, loading } = useDeals()
  if (loading && deals.length === 0) return <Spinner label="Loading deals" />
  if (!current) {
    return (
      <EmptyState
        title="Select a deal"
        hint="Choose a deal above, or create one from the Deals page, to load its assumptions and model runs."
      />
    )
  }
  return <>{children}</>
}

export function DealScopeNote({ children }: { children: ReactNode }) {
  return <NoticeBar>{children}</NoticeBar>
}
