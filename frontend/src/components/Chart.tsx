import { useMemo } from 'react'
import type { ReactNode } from 'react'
import createPlotlyComponent from 'react-plotly.js/factory'
import type { PlotParams } from 'react-plotly.js'
import Plotly from 'plotly.js-dist-min'

const Plot = createPlotlyComponent(Plotly)

/**
 * Terminal palette: amber primary, cyan, emerald, crimson, violet.
 * Ordered for contrast on a dark panel.
 */
export const CHART_PALETTE = [
  '#ff9e0b', // amber (primary / benchmark)
  '#22d3ee', // cyan
  '#34d399', // emerald
  '#fb7185', // rose
  '#a78bfa', // violet
  '#fbbf24', // gold
  '#60a5fa', // blue
  '#e2e8f0', // slate (reference)
] as const

const FONT = "'JetBrains Mono', 'Inter', ui-monospace, monospace"

/** Shared axis styling: clean grid, no heavy chrome, readable ticks. */
const AXIS = {
  gridcolor: 'rgba(148, 163, 184, 0.10)',
  gridwidth: 1,
  zerolinecolor: 'rgba(148, 163, 184, 0.22)',
  zerolinewidth: 1,
  linecolor: 'rgba(148, 163, 184, 0.18)',
  linewidth: 1,
  tickfont: { color: '#8ea0b8', size: 10, family: FONT },
  title: { font: { color: '#7f93ab', size: 10, family: FONT }, standoff: 8 },
  automargin: true,
  ticks: '' as const,
  showline: false,
  mirror: false,
}

/** Layout applied to every chart so the product reads as one instrument panel. */
export const BASE_LAYOUT = {
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: '#0a1018',
  font: { color: '#c2cedd', size: 11, family: FONT },
  margin: { l: 60, r: 24, t: 28, b: 44 },
  showlegend: true,
  legend: {
    orientation: 'h' as const,
    y: 1.0,
    yanchor: 'bottom' as const,
    x: 0,
    xanchor: 'left' as const,
    font: { size: 10, color: '#9fb0c6', family: FONT },
    bgcolor: 'rgba(0,0,0,0)',
    itemsizing: 'constant' as const,
    itemwidth: 40,
  },
  hovermode: 'x unified' as const,
  hoverlabel: {
    bgcolor: '#0f1724',
    bordercolor: '#ff9e0b',
    font: { color: '#f3f6fc', size: 11, family: FONT },
    namelength: -1,
  },
  xaxis: {
    ...AXIS,
    showspikes: true,
    spikemode: 'across' as const,
    spikesnap: 'cursor' as const,
    spikecolor: 'rgba(255,158,11,0.35)',
    spikethickness: 1,
    spikedash: 'dot' as const,
  },
  yaxis: {
    ...AXIS,
    showspikes: false,
    rangemode: 'normal' as const,
  },
  bargap: 0.28,
  bargroupgap: 0.12,
  uniformtext: { minsize: 9, mode: 'hide' as const },
} satisfies Record<string, unknown>

export const BASE_CONFIG = {
  displaylogo: false,
  responsive: true,
  scrollZoom: false,
  modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d', 'toggleSpikelines'],
  displayModeBar: 'hover' as const,
  toImageButtonOptions: { format: 'png' as const, filename: 'ma-intelligence-chart', scale: 2 },
}

export interface ChartProps {
  data: PlotParams['data']
  layout?: Record<string, unknown>
  config?: Record<string, unknown>
  height?: number
  className?: string
  /** Rendered in the header area outside the plot (legend controls, notes). */
  caption?: ReactNode
  /** Show a compact market-style stats strip (last / min / max / change). */
  showStats?: boolean
  /** Format values in the stats strip. */
  valueFormat?: (v: number) => string
}

interface StatRow {
  name: string
  color: string
  last: number
  min: number
  max: number
  change: number | null
  changePct: number | null
}

function toNum(v: unknown): number | null {
  if (typeof v === 'number' && Number.isFinite(v)) return v
  if (typeof v === 'string' && v.trim() !== '') {
    const n = Number(v)
    return Number.isFinite(n) ? n : null
  }
  return null
}

function computeStats(data: PlotParams['data']): StatRow[] {
  const rows: StatRow[] = []
  const palette = CHART_PALETTE
  const arr = (data ?? []) as Record<string, unknown>[]
  for (let i = 0; i < arr.length; i++) {
    const trace = arr[i] ?? {}
    const ys = Array.isArray(trace.y) ? (trace.y as unknown[]) : []
    const nums = ys.map(toNum).filter((v): v is number => v !== null)
    if (nums.length === 0) continue
    const name = typeof trace.name === 'string' && trace.name ? trace.name : `Series ${i + 1}`
    const marker = (trace.marker ?? {}) as Record<string, unknown>
    const line = (trace.line ?? {}) as Record<string, unknown>
    const color =
      (typeof line.color === 'string' && line.color) ||
      (typeof marker.color === 'string' && marker.color) ||
      palette[i % palette.length]
    const last = nums[nums.length - 1]
    const first = nums[0]
    const change = nums.length > 1 ? last - first : null
    const changePct = nums.length > 1 && first !== 0 ? (last - first) / Math.abs(first) : null
    rows.push({ name, color, last, min: Math.min(...nums), max: Math.max(...nums), change, changePct })
  }
  return rows
}

function defaultFmt(v: number): string {
  const abs = Math.abs(v)
  if (abs >= 1_000_000_000) return `${(v / 1_000_000_000).toFixed(2)}B`
  if (abs >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`
  if (abs >= 10_000) return `${(v / 1_000).toFixed(1)}K`
  if (abs >= 100) return v.toFixed(2)
  if (abs >= 1) return v.toFixed(2)
  return v.toFixed(4)
}

function pctFmt(v: number): string {
  const sign = v > 0 ? '+' : ''
  return `${sign}${(v * 100).toFixed(2)}%`
}

/**
 * Single chart primitive. Values always arrive from the caller - nothing is
 * defaulted or invented here, and an empty series renders as an empty axis
 * rather than as zeros. When `showStats` is on, a compact market-style stats
 * strip (LAST / MIN / MAX / CHG) is rendered for each numeric series.
 */
export function Chart({
  data,
  layout,
  config,
  height = 300,
  className = '',
  caption,
  showStats = false,
  valueFormat,
}: ChartProps) {
  const fmt = valueFormat ?? defaultFmt
  const stats = useMemo(() => (showStats ? computeStats(data) : []), [data, showStats])

  const mergedLayout = useMemo(
    () => ({
      ...BASE_LAYOUT,
      height,
      ...layout,
      // Nested objects must merge, not replace, or the theme is lost.
      xaxis: { ...(BASE_LAYOUT.xaxis as object), ...((layout?.xaxis as object) ?? {}) },
      yaxis: { ...(BASE_LAYOUT.yaxis as object), ...((layout?.yaxis as object) ?? {}) },
      legend: { ...(BASE_LAYOUT.legend as object), ...((layout?.legend as object) ?? {}) },
      font: { ...(BASE_LAYOUT.font as object), ...((layout?.font as object) ?? {}) },
      hoverlabel: { ...(BASE_LAYOUT.hoverlabel as object), ...((layout?.hoverlabel as object) ?? {}) },
    }),
    [layout, height],
  )

  const mergedConfig = useMemo(() => ({ ...BASE_CONFIG, ...config }), [config])

  return (
    <div className={className}>
      {stats.length > 0 && (
        <div className="mb-2 flex flex-wrap gap-x-5 gap-y-2 border-b border-ink-700/70 pb-2">
          {stats.map((s) => {
            const up = (s.change ?? 0) > 0
            const down = (s.change ?? 0) < 0
            const tone = up ? 'text-[#34d399]' : down ? 'text-[#fb7185]' : 'text-ink-300'
            return (
              <div key={s.name} className="min-w-[150px] font-mono">
                <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-ink-500">
                  <span className="inline-block h-2 w-2 rounded-[2px]" style={{ backgroundColor: s.color }} />
                  <span className="max-w-[140px] truncate" title={s.name}>{s.name}</span>
                </div>
                <div className="mt-0.5 flex items-baseline gap-2">
                  <span className="text-[14px] font-semibold text-ink-50" title="Last value">{fmt(s.last)}</span>
                  {s.changePct !== null && (
                    <span className={`text-[11px] ${tone}`} title="Change over visible range">
                      {up ? '▲' : down ? '▼' : '—'} {pctFmt(s.changePct)}
                    </span>
                  )}
                </div>
                <div className="mt-0.5 text-[10px] text-ink-500" title="Range">
                  LO {fmt(s.min)} <span className="text-ink-700">|</span> HI {fmt(s.max)}
                </div>
              </div>
            )
          })}
        </div>
      )}
      <Plot
        data={(data ?? []) as unknown[]}
        layout={mergedLayout}
        config={mergedConfig}
        useResizeHandler
        style={{ width: '100%', height }}
        className="w-full"
      />
      {caption && <div className="px-1 pt-1.5 text-[11px] leading-relaxed text-ink-500">{caption}</div>}
    </div>
  )
}

export { Plot }
