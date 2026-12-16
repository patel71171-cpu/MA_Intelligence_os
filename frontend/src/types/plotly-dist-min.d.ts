/**
 * Types for `plotly.js-dist-min`, which ships no declarations of its own.
 *
 * The module is loaded through `react-plotly.js/factory`, so only the handful
 * of top-level helpers the app calls directly need to be typed.
 */
declare module 'plotly.js-dist-min' {
  export interface PlotlyModule {
    react: (graphDiv: HTMLElement, data: unknown[], layout?: unknown, config?: unknown) => unknown
    relayout: (graphDiv: HTMLElement, update: unknown) => unknown
    toImage: (graphDiv: HTMLElement, opts: unknown) => Promise<string>
    downloadImage: (graphDiv: HTMLElement, opts: unknown) => Promise<string>
    purge: (graphDiv: HTMLElement) => void
    version: string
  }

  const Plotly: PlotlyModule
  export default Plotly
}
