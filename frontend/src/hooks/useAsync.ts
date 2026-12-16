import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../lib/api'

export interface AsyncState<T> {
  data: T | null
  error: string | null
  loading: boolean
  /** Re-run the fetcher. */
  reload: () => void
  /** Replace the data locally (optimistic updates after a write). */
  set: (value: T | null) => void
}

/**
 * Minimal data-fetching hook.
 *
 * - Aborts stale responses when dependencies change or the component unmounts,
 *   so a slow request can never overwrite a newer one.
 * - Surfaces the server's real error message instead of a generic string.
 * - Never seeds a default value: `data` stays null until something arrives.
 */
export function useAsync<T>(
  fn: () => Promise<T>,
  deps: readonly unknown[],
  /** When false the fetcher is not called and the state resets to empty. */
  enabled = true,
): AsyncState<T> {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [nonce, setNonce] = useState(0)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const aliveRef = useRef(true)

  useEffect(() => {
    aliveRef.current = true
    return () => {
      aliveRef.current = false
    }
  }, [])

  useEffect(() => {
    if (!enabled) {
      setData(null)
      setError(null)
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    setError(null)
    fnRef
      .current()
      .then((value) => {
        if (cancelled) return
        setData(value)
        setLoading(false)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : String(err))
        setLoading(false)
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce, enabled])

  const reload = useCallback(() => setNonce((n) => n + 1), [])
  const set = useCallback((value: T | null) => setData(value), [])

  return { data, error, loading, reload, set }
}

/** Run a mutation with loading/error state, without re-fetching anything. */
export function useMutation<Args extends unknown[], R>(
  fn: (...args: Args) => Promise<R>,
): {
  run: (...args: Args) => Promise<R | null>
  pending: boolean
  error: string | null
  reset: () => void
} {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fnRef = useRef(fn)
  fnRef.current = fn

  const run = useCallback(async (...args: Args): Promise<R | null> => {
    setPending(true)
    setError(null)
    try {
      return await fnRef.current(...args)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : String(err))
      return null
    } finally {
      setPending(false)
    }
  }, [])

  const reset = useCallback(() => setError(null), [])

  return { run, pending, error, reset }
}
