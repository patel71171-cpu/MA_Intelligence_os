/**
 * Display formatters.
 *
 * Every formatter is total: it returns an explicit "not reported" marker for
 * null/undefined/NaN rather than falling back to 0, because in a financial
 * interface "absent" and "zero" are different claims.
 */

export const NA = '—'

export function isMissing(v: unknown): boolean {
  return v === null || v === undefined || (typeof v === 'number' && !Number.isFinite(v))
}

const nf = (min: number, max: number) =>
  new Intl.NumberFormat('en-US', { minimumFractionDigits: min, maximumFractionDigits: max })

const nf0 = nf(0, 0)
const nf2 = nf(2, 2)

export interface MoneyOptions {
  /** Compact notation for headline KPIs (25.4B, 1.2M). */
  compact?: boolean
  /** Override the currency symbol (defaults to the passed code). */
  symbol?: string
  /** Force a number of decimals; otherwise chosen by magnitude. */
  decimals?: number
}

const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: '$',
  EUR: '€',
  GBP: '£',
  JPY: '¥',
  CNY: '¥',
  INR: '₹',
}

/** Scale of the figure, used to pick a sensible number of decimals. */
function decimalsFor(v: number): number {
  const a = Math.abs(v)
  if (a >= 1000) return 0
  if (a >= 100) return 1
  if (a >= 1) return 2
  if (a >= 0.01) return 3
  return 4
}

export function formatMoney(v: number | null | undefined, currency = 'USD', opts: MoneyOptions = {}): string {
  if (isMissing(v)) return NA
  const value = v as number
  const symbol = opts.symbol ?? CURRENCY_SYMBOLS[currency] ?? `${currency} `

  if (opts.compact) {
    const a = Math.abs(value)
    const sign = value < 0 ? '-' : ''
    if (a >= 1e12) return `${sign}${symbol}${nf2.format(a / 1e12)}T`
    if (a >= 1e9) return `${sign}${symbol}${nf2.format(a / 1e9)}B`
    if (a >= 1e6) return `${sign}${symbol}${nf2.format(a / 1e6)}M`
    if (a >= 1e3) return `${sign}${symbol}${nf0.format(a / 1e3)}K`
    return `${sign}${symbol}${nf2.format(a)}`
  }

  const d = opts.decimals ?? decimalsFor(value)
  const body = nf(d, d).format(Math.abs(value))
  return value < 0 ? `(${symbol}${body})` : `${symbol}${body}`
}

/** Plain grouped number, no currency. */
export function formatNumber(v: number | null | undefined, decimals?: number): string {
  if (isMissing(v)) return NA
  const d = decimals ?? decimalsFor(v as number)
  return nf(d, d).format(v as number)
}

/** Percentage given a ratio (0.065 → 6.5%). Pass { alreadyPercent } for 6.5 → 6.5%. */
export function formatPct(
  v: number | null | undefined,
  opts: { alreadyPercent?: boolean; decimals?: number } = {},
): string {
  if (isMissing(v)) return NA
  const ratio = opts.alreadyPercent ? (v as number) / 100 : (v as number)
  const d = opts.decimals ?? (Math.abs(ratio) < 0.1 ? 2 : 1)
  const body = (ratio * 100).toFixed(d)
  return `${ratio > 0 ? '' : ''}${body}%`
}

/** Signed percentage — direction matters in accretion/dilution contexts. */
export function formatSignedPct(v: number | null | undefined, decimals = 1): string {
  if (isMissing(v)) return NA
  const ratio = Math.abs(v as number) > 1.5 ? (v as number) / 100 : (v as number)
  const body = (ratio * 100).toFixed(decimals)
  return `${ratio > 0 ? '+' : ''}${body}%`
}

/** Multiple, e.g. 12.4x. */
export function formatX(v: number | null | undefined, decimals = 1): string {
  if (isMissing(v)) return NA
  return `${nf(decimals, decimals).format(v as number)}x`
}

export function formatDate(v: string | null | undefined): string {
  if (!v) return NA
  const d = new Date(v)
  if (Number.isNaN(d.getTime())) return v
  return d.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: '2-digit' })
}

export function formatDateTime(v: string | null | undefined): string {
  if (!v) return NA
  const d = new Date(v)
  if (Number.isNaN(d.getTime())) return v
  return d.toLocaleString('en-US', {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Short human duration from an ISO date string to now (for schedule health). */
export function daysUntil(v: string | null | undefined): number | null {
  if (!v) return null
  const d = new Date(v)
  if (Number.isNaN(d.getTime())) return null
  return Math.round((d.getTime() - Date.now()) / 86_400_000)
}

/** Title-case a snake_case enum value coming off the API. */
export function humanize(v: string | null | undefined): string {
  if (!v) return NA
  return v
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

/** Shorten long identifiers for table cells while keeping them copyable. */
export function shortId(v: string, len = 8): string {
  return v.length > len ? `${v.slice(0, len)}…` : v
}
