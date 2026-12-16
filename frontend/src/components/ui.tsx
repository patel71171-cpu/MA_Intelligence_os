import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react'
import type { ValueKind } from '../lib/types'
import { humanize } from '../lib/format'

/* ------------------------------------------------------------------ layout */

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = '',
  dense = false,
}: {
  title?: ReactNode
  subtitle?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
  dense?: boolean
}) {
  return (
    <section className={`rounded-sm border border-ink-700 bg-ink-850 ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-4 border-b border-ink-700 bg-ink-900/80 px-3 py-2">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 truncate font-mono text-[11.5px] font-semibold uppercase tracking-[0.08em] text-accent-400">
              <span className="inline-block h-1.5 w-1.5 bg-accent-500" />
              {title}
            </h2>
            {subtitle && <p className="mt-0.5 text-[10.5px] leading-snug text-ink-400">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={dense ? '' : 'p-3'}>{children}</div>
    </section>
  )
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink-50">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-[12.5px] leading-relaxed text-ink-400">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Stack({ children, gap = 4 }: { children: ReactNode; gap?: number }) {
  return <div style={{ display: 'grid', gap: `${gap * 0.25}rem` }}>{children}</div>
}

export function Grid({ children, cols = 4, className = '' }: { children: ReactNode; cols?: number; className?: string }) {
  return (
    <div
      className={`grid gap-3 ${className}`}
      style={{ gridTemplateColumns: `repeat(auto-fit, minmax(${cols > 4 ? 180 : 200}px, 1fr))` }}
    >
      {children}
    </div>
  )
}

/* -------------------------------------------------------------------- kpi */

export function KpiTile({
  label,
  value,
  sub,
  tone = 'neutral',
  hint,
}: {
  label: string
  value: ReactNode
  sub?: ReactNode
  tone?: 'neutral' | 'positive' | 'negative' | 'warn'
  hint?: string
}) {
  const toneClass =
    tone === 'positive'
      ? 'text-pos-400'
      : tone === 'negative'
        ? 'text-neg-400'
        : tone === 'warn'
          ? 'text-accent-400'
          : 'text-ink-50'
  const topBorder =
    tone === 'positive'
      ? 'border-t-pos-500'
      : tone === 'negative'
        ? 'border-t-neg-500'
        : tone === 'warn'
          ? 'border-t-accent-500'
          : 'border-t-teal-500/70'
  return (
    <div className={`rounded-sm border border-ink-700 border-t-2 ${topBorder} bg-ink-850 px-3 py-2.5`} title={hint}>
      <div className="font-mono text-[9.5px] font-semibold uppercase tracking-[0.1em] text-ink-400">{label}</div>
      <div className={`tnum mt-1 text-[20px] font-bold leading-none ${toneClass}`}>{value}</div>
      {sub && <div className="mt-1.5 truncate text-[10.5px] leading-snug text-ink-400">{sub}</div>}
    </div>
  )
}

/* ------------------------------------------------------------------ badge */

export type BadgeTone = 'neutral' | 'blue' | 'teal' | 'positive' | 'negative' | 'warn' | 'purple'

const BADGE_TONES: Record<BadgeTone, string> = {
  neutral: 'border-ink-600 bg-ink-800 text-ink-300',
  blue: 'border-accent-600/60 bg-accent-600/15 text-accent-300',
  teal: 'border-teal-600/60 bg-teal-600/15 text-teal-400',
  positive: 'border-pos-500/50 bg-pos-500/15 text-pos-400',
  negative: 'border-neg-500/50 bg-neg-500/15 text-neg-400',
  warn: 'border-warn-500/50 bg-warn-500/15 text-warn-400',
  purple: 'border-[#7c6bd6]/50 bg-[#7c6bd6]/15 text-[#b3a5f5]',
}

export function Badge({ tone = 'neutral', children }: { tone?: BadgeTone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10.5px] font-medium leading-none ${BADGE_TONES[tone]}`}
    >
      {children}
    </span>
  )
}

const KIND_TONES: Record<ValueKind, BadgeTone> = {
  reported_fact: 'blue',
  derived_metric: 'teal',
  assumption: 'warn',
  model_output: 'purple',
  ai_commentary: 'neutral',
}

/**
 * Provenance chip. Every number in the product carries one of these so a reader
 * can tell a filed fact from an assumption or an engine output at a glance.
 */
export function ProvenanceChip({ kind }: { kind: ValueKind }) {
  const label: Record<ValueKind, string> = {
    reported_fact: 'Fact',
    derived_metric: 'Derived',
    assumption: 'Assumption',
    model_output: 'Model',
    ai_commentary: 'AI text',
  }
  return (
    <Badge tone={KIND_TONES[kind]}>
      {label[kind]} · {humanize(kind)}
    </Badge>
  )
}

export function SeverityBadge({ severity }: { severity: string }) {
  const tone: BadgeTone =
    severity === 'critical' || severity === 'high'
      ? 'negative'
      : severity === 'medium' || severity === 'moderate'
        ? 'warn'
        : 'neutral'
  return <Badge tone={tone}>{humanize(severity)}</Badge>
}

/* ---------------------------------------------------------------- button */

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'sm' | 'md'
}

const BUTTON_VARIANTS: Record<NonNullable<ButtonProps['variant']>, string> = {
  primary: 'bg-accent-500 text-ink-950 font-semibold hover:bg-accent-400 border border-accent-400',
  secondary: 'bg-ink-800 text-ink-100 hover:bg-ink-700 border border-ink-600',
  ghost: 'bg-transparent text-ink-300 hover:bg-ink-800 border border-transparent',
  danger: 'bg-neg-500/15 text-neg-400 hover:bg-neg-500/25 border border-neg-500/50',
}

export function Button({ variant = 'secondary', size = 'md', className = '', ...rest }: ButtonProps) {
  const sizing = size === 'sm' ? 'px-2.5 py-1 text-[11.5px]' : 'px-3.5 py-1.5 text-[12.5px]'
  return (
    <button
      {...rest}
      className={`inline-flex items-center justify-center gap-1.5 rounded font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${BUTTON_VARIANTS[variant]} ${sizing} ${className}`}
    />
  )
}

/* ----------------------------------------------------------------- forms */

export function Field({
  label,
  hint,
  error,
  children,
  required,
}: {
  label: string
  hint?: ReactNode
  error?: string | null
  children: ReactNode
  required?: boolean
}) {
  return (
    <label className="block">
      <span className="mb-1 flex items-baseline gap-1 text-[11px] font-medium uppercase tracking-wide text-ink-400">
        {label}
        {required && <span className="text-neg-400">*</span>}
      </span>
      {children}
      {error ? (
        <span className="mt-1 block text-[11px] text-neg-400">{error}</span>
      ) : hint ? (
        <span className="mt-1 block text-[11px] leading-snug text-ink-500">{hint}</span>
      ) : null}
    </label>
  )
}

const INPUT_CLASS =
  'w-full rounded border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-[12.5px] text-ink-100 placeholder:text-ink-500 ' +
  'focus:border-accent-500 focus:outline-none disabled:opacity-60'

export function Input({ className = '', ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...rest} className={`${INPUT_CLASS} tnum ${className}`} />
}

export function Select({ className = '', ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...rest} className={`${INPUT_CLASS} ${className}`} />
}

export function Textarea({ className = '', ...rest }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...rest} className={`${INPUT_CLASS} ${className}`} />
}

/* --------------------------------------------------------------- states */

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-[12px] text-ink-400">
      <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-ink-600 border-t-accent-400" />
      {label}…
    </div>
  )
}

export function EmptyState({ title, hint, action }: { title: string; hint?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-ink-600 bg-ink-900/40 px-6 py-10 text-center">
      <p className="text-[13px] font-medium text-ink-200">{title}</p>
      {hint && <p className="mx-auto mt-1.5 max-w-lg text-[11.5px] leading-relaxed text-ink-500">{hint}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  )
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  if (!message) return null
  return (
    <div className="flex items-start justify-between gap-3 rounded border border-neg-500/50 bg-neg-500/10 px-3 py-2">
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-neg-400">Error</p>
        <p className="mt-0.5 break-words text-[12px] leading-relaxed text-ink-200">{message}</p>
      </div>
      {onRetry && (
        <Button size="sm" variant="danger" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  )
}

export function NoticeBar({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'warn' }) {
  return (
    <div
      className={`rounded border px-3 py-2 text-[11.5px] leading-relaxed ${
        tone === 'warn'
          ? 'border-warn-500/50 bg-warn-500/10 text-warn-400'
          : 'border-ink-600 bg-ink-900 text-ink-400'
      }`}
    >
      {children}
    </div>
  )
}

/* ----------------------------------------------------------------- table */

export function Table({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`-mx-4 overflow-x-auto px-4 ${className}`}>
      <table className="w-full border-collapse text-[12px]">{children}</table>
    </div>
  )
}

export function Th({
  children,
  align = 'left',
  numeric = false,
  className = '',
  title,
}: {
  children?: ReactNode
  align?: 'left' | 'right' | 'center'
  numeric?: boolean
  className?: string
  title?: string
}) {
  return (
    <th
      title={title}
      className={`whitespace-nowrap border-b border-ink-700 px-2.5 py-2 text-[10.5px] font-semibold uppercase tracking-wider text-ink-400 ${
        numeric || align === 'right' ? 'text-right' : align === 'center' ? 'text-center' : 'text-left'
      } ${className}`}
    >
      {children}
    </th>
  )
}

export function Td({
  children,
  align = 'left',
  numeric = false,
  className = '',
  title,
  colSpan,
}: {
  children?: ReactNode
  align?: 'left' | 'right' | 'center'
  numeric?: boolean
  className?: string
  title?: string
  colSpan?: number
}) {
  return (
    <td
      title={title}
      colSpan={colSpan}
      className={`border-b border-ink-700/60 px-2.5 py-1.5 align-middle ${
        numeric || align === 'right' ? `tnum text-right ${align === 'right' ? '' : ''}` : align === 'center' ? 'text-center' : 'text-left'
      } ${className}`}
    >
      {children}
    </td>
  )
}

export function Row({ children, onClick }: { children: ReactNode; onClick?: () => void }) {
  return (
    <tr
      onClick={onClick}
      className={onClick ? 'cursor-pointer transition-colors hover:bg-ink-800/70' : 'transition-colors hover:bg-ink-800/40'}
    >
      {children}
    </tr>
  )
}
