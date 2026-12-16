/**
 * Typed API client for the M&A Intelligence API.
 *
 * Rules:
 *  - Never fabricates data. A non-2xx response throws ApiError carrying the
 *    server's detail so the UI can show the real reason.
 *  - The JWT is the only credential held by the SPA; it is stored in
 *    sessionStorage (cleared on tab close) rather than localStorage.
 *  - No value is defaulted to zero on the client: absent data stays absent
 *    and the UI renders an explicit "not tracked" state.
 */

const ACCESS_KEY = 'ma_access'
const REFRESH_KEY = 'ma_refresh'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : JSON.stringify(detail))
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }

  /** Human-readable message, unwrapping FastAPI's validation error shape. */
  get message(): string {
    const d = this.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) {
      return d
        .map((e) => {
          const item = e as { loc?: unknown[]; msg?: string }
          const path = Array.isArray(item.loc)
            ? item.loc.filter((p) => p !== 'body').join('.')
            : ''
          return path ? `${path}: ${item.msg ?? 'invalid'}` : (item.msg ?? 'invalid')
        })
        .join('; ')
    }
    if (d && typeof d === 'object' && 'detail' in d) {
      return String((d as { detail: unknown }).detail)
    }
    return this.statusText ?? 'Request failed'
  }

  get statusText(): string {
    return `HTTP ${this.status}`
  }
}

export function getAccessToken(): string | null {
  return sessionStorage.getItem(ACCESS_KEY)
}

export function setTokens(access: string, refresh: string): void {
  sessionStorage.setItem(ACCESS_KEY, access)
  sessionStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens(): void {
  sessionStorage.removeItem(ACCESS_KEY)
  sessionStorage.removeItem(REFRESH_KEY)
}

export function isAuthed(): boolean {
  return getAccessToken() !== null
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

interface RequestOptions {
  method?: Method
  body?: unknown
  /** Query-string parameters; null/undefined entries are omitted. */
  query?: Record<string, string | number | boolean | null | undefined>
  /** Skip the Authorization header (login/register). */
  anonymous?: boolean
  /** Internal: set while attempting a single token refresh. */
  retried?: boolean
}

function buildUrl(path: string, query?: RequestOptions['query']): string {
  const url = path.startsWith('/') ? path : `/${path}`
  if (!query) return url
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === null || value === undefined || value === '') continue
    params.set(key, String(value))
  }
  const qs = params.toString()
  return qs ? `${url}?${qs}` : url
}

async function tryRefresh(): Promise<boolean> {
  const refresh = sessionStorage.getItem(REFRESH_KEY)
  if (!refresh) return false
  try {
    const res = await fetch('/api/v1/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    })
    if (!res.ok) return false
    const data = (await res.json()) as { access_token: string; refresh_token: string }
    setTokens(data.access_token, data.refresh_token)
    return true
  } catch {
    return false
  }
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, anonymous = false, retried = false } = options

  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (!anonymous) {
    const token = getAccessToken()
    if (token) headers['Authorization'] = `Bearer ${token}`
  }

  let res: Response
  try {
    res = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (cause) {
    throw new ApiError(0, `Network error: ${String(cause)}`)
  }

  // One silent refresh attempt on 401, then a single retry.
  if (res.status === 401 && !anonymous && !retried && (await tryRefresh())) {
    return request<T>(path, { ...options, retried: true })
  }

  if (res.status === 204) return undefined as T

  const text = await res.text()
  let payload: unknown = null
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      payload = text
    }
  }

  if (!res.ok) {
    if (res.status === 401 && !anonymous) clearTokens()
    throw new ApiError(res.status, payload ?? res.statusText)
  }
  return payload as T
}

export const api = {
  get: <T>(path: string, query?: RequestOptions['query']) =>
    request<T>(path, { method: 'GET', query }),
  post: <T>(path: string, body?: unknown, query?: RequestOptions['query']) =>
    request<T>(path, { method: 'POST', body, query }),
  put: <T>(path: string, body?: unknown, query?: RequestOptions['query']) =>
    request<T>(path, { method: 'PUT', body, query }),
  patch: <T>(path: string, body?: unknown, query?: RequestOptions['query']) =>
    request<T>(path, { method: 'PATCH', body, query }),
  del: <T>(path: string, query?: RequestOptions['query']) =>
    request<T>(path, { method: 'DELETE', query }),
}

/**
 * Authenticated file download.
 *
 * A plain `<a href>` cannot carry the bearer token, so the bytes are fetched
 * with the same credentials as every other call and handed to the browser as a
 * blob. A failed download throws rather than silently doing nothing.
 */
export async function download(path: string, filename?: string): Promise<void> {
  const headers: Record<string, string> = {}
  const token = getAccessToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(path, { headers })
  if (!res.ok) {
    const text = await res.text()
    let payload: unknown = text
    try {
      payload = JSON.parse(text)
    } catch {
      /* keep the raw body */
    }
    throw new ApiError(res.status, payload || res.statusText)
  }

  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename ?? path.split('/').pop() ?? 'download'
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
