import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, api, clearTokens, getAccessToken, setTokens } from '../lib/api'
import type { User } from '../lib/types'

interface AuthState {
  user: User | null
  /** True while the initial session restore is in flight. */
  loading: boolean
  error: string | null
}

interface AuthApi extends AuthState {
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName: string) => Promise<void>
  logout: () => void
  /** Re-read /me from the server (after profile edits elsewhere). */
  refresh: () => Promise<void>
}

const AuthContext = createContext<AuthApi | null>(null)

function messageOf(err: unknown): string {
  if (err instanceof ApiError) return err.message
  return err instanceof Error ? err.message : String(err)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ user: null, loading: true, error: null })

  const loadMe = useCallback(async () => {
    if (!getAccessToken()) {
      setState({ user: null, loading: false, error: null })
      return
    }
    try {
      const user = await api.get<User>('/api/v1/auth/me')
      setState({ user, loading: false, error: null })
    } catch (err) {
      // A rejected token means "signed out", not "broken".
      if (err instanceof ApiError && err.status === 401) {
        clearTokens()
        setState({ user: null, loading: false, error: null })
      } else {
        setState({ user: null, loading: false, error: messageOf(err) })
      }
    }
  }, [])

  useEffect(() => {
    void loadMe()
  }, [loadMe])

  const login = useCallback(async (email: string, password: string) => {
    try {
      const res = await api.post<{ access_token: string; refresh_token: string }>(
        '/api/v1/auth/login',
        { email, password },
        undefined,
      )
      setTokens(res.access_token, res.refresh_token)
      const user = await api.get<User>('/api/v1/auth/me')
      setState({ user, loading: false, error: null })
    } catch (err) {
      setState((s) => ({ ...s, error: messageOf(err) }))
      throw err
    }
  }, [])

  const register = useCallback(async (email: string, password: string, fullName: string) => {
    try {
      const res = await api.post<{ access_token: string; refresh_token: string }>(
        '/api/v1/auth/register',
        { email, password, full_name: fullName },
        undefined,
      )
      setTokens(res.access_token, res.refresh_token)
      const user = await api.get<User>('/api/v1/auth/me')
      setState({ user, loading: false, error: null })
    } catch (err) {
      setState((s) => ({ ...s, error: messageOf(err) }))
      throw err
    }
  }, [])

  const logout = useCallback(() => {
    clearTokens()
    setState({ user: null, loading: false, error: null })
  }, [])

  const value = useMemo<AuthApi>(
    () => ({ ...state, login, register, logout, refresh: loadMe }),
    [state, login, register, logout, loadMe],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthApi {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
