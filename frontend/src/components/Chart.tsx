import { useMemo } from 'react'
import type { ReactNode } from 'react'
import createPlotlyComponent from 'react-plotly.js/factory'
import type { PlotParams } from 'react-plotly.js'
import Plotly from 'plotly.js-dist-min'

const Plot = createPlotlyComponent(Plotly)

/**
 * Bloomberg Terminal categorical palette: amber primary, cyan, emerald, crimson, violet.
 */
export const CHART_PALETTE = [
  '#ff9e0b', // Bloomberg amber
  '#38bdf8', // terminal cyan
  '#10b981', // emerald
  '#f43f5e', // crimson
  '#a78bfa', // violet
  '#fbbf24', // gold
  '#2dd4bf', // teal
  '#94a3b8', // slate (baseline / benchmark)
] as const

const FONT = 'JetBrains Mono, Inter, ui-monospace, monospace'

/** Layout applied to every chart so the product reads as one Bloomberg instrument panel. */
export const BASE_LAYOUT = {
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: '#060a10',
  font: { color: '#b8c4d4', size: 10.5, family: FONT },
  margin: { l: 56, r: 16, t: 34, b: 38 },
  showlegend: true,
  legend: {
    orientation: 'h' as const,
    y: 1.14,
    x: 0,
    font: { size: 10, color: '#94a3b8' },
    bgcolor: 'rgba(0,0,0,0)',
  },
  hoverlabel: {
    bgcolor: '#0c111a',
    bordercolor: '#ff9e0b',
    font: { color: '#f3f6fc', size: 11, family: FONT },
  },
  xaxis: {
    gridcolor: '#131c2a',
    zerolinecolor: '#2a384c',
    linecolor: '#243042',
    tickfont: { color: '#8e9db3', size: 10 },
    title: { font: { color: '#6b7b92', size: 10 } },
    automargin: true,
  },
  yaxis: {
    gridcolor: '#131c2a',
    zerolinecolor: '#2a384c',
    linecolor: '#243042',
    tickfont: { color: '#8e9db3', size: 10 },
    title: { font: { color: '#6b7b92', size: 10 } },
    automargin: true,
  },
} satisfies Record<string, unknown>

export const BASE_CONFIG = {
  displaylogo: false,
  responsive: true,
  scrollZoom: false,
  modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d', 'toggleSpikelines'],
  displayModeBar: 'hover' as const,
}

export interface ChartProps {
  data: PlotParams['data']
  layout?: Record<string, unknown>
  config?: Record<string, unknown>
  height?: number
  className?: string
  /** Rendered in the header area outside the plot (legend controls, notes). */
  caption?: ReactNode
}

/**
 * Single chart primitive. Values always arrive from the caller — nothing is
 * defaulted or invented here, and an empty series renders as an empty axis
 * rather than as zeros.
 */
export function Chart({ data, layout, config, height = 300, className = '', caption }: ChartProps) {
  const mergedLayout = useMemo(
    () => ({
      ...BASE_LAYOUT,
      height,
      ...layout,
      // Nested axis objects must merge, not replace, or the theme is lost.
      xaxis: { ...(BASE_LAYOUT.xaxis as object), ...((layout?.xaxis as object) ?? {}) },
      yaxis: { ...(BASE_LAYOUT.yaxis as object), ...((layout?.yaxis as object) ?? {}) },
      legend: { ...(BASE_LAYOUT.legend as object), ...((layout?.legend as object) ?? {}) },
      font: { ...(BASE_LAYOUT.font as object), ...((layout?.font as object) ?? {}) },
    }),
    [layout, height],
  )

  const mergedConfig = useMemo(() => ({ ...BASE_CONFIG, ...config }), [config])

  return (
    <div className={className}>
      <Plot
        data={(data ?? []) as unknown[]}
        layout={mergedLayout}
        config={mergedConfig}
        useResizeHandler
        style={{ width: '100%', height }}
        className="w-full"
      />
      {caption && <div className="px-1 pt-1 text-[11px] leading-relaxed text-ink-500">{caption}</div>}
    </div>
  )
}

export { Plot }
