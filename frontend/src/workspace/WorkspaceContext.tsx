import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, api } from '../lib/api'
import type { Workspace } from '../lib/types'
import { useAuth } from '../auth/AuthContext'

interface WorkspaceApi {
  workspaces: Workspace[]
  current: Workspace | null
  loading: boolean
  error: string | null
  select: (id: string) => void
  reload: () => Promise<void>
  /** Create a workspace and make it current. Returns the new workspace. */
  create: (name: string, description: string, currency: string) => Promise<Workspace>
}

const WorkspaceContext = createContext<WorkspaceApi | null>(null)
const STORAGE_KEY = 'ma_workspace'

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { user, loading: authLoading } = useAuth()
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [currentId, setCurrentId] = useState<string | null>(() => sessionStorage.getItem(STORAGE_KEY))
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(async () => {
    if (!user) {
      setWorkspaces([])
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      const list = await api.get<Workspace[]>('/api/v1/workspaces')
      setWorkspaces(list)
      setError(null)
      setCurrentId((prev) => {
        const valid = prev && list.some((w) => w.id === prev)
        if (valid) return prev
        const next = list[0]?.id ?? null
        if (next) sessionStorage.setItem(STORAGE_KEY, next)
        else sessionStorage.removeItem(STORAGE_KEY)
        return next
      })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }, [user])

  useEffect(() => {
    if (authLoading) return
    void reload()
  }, [reload, authLoading])

  const select = useCallback((id: string) => {
    sessionStorage.setItem(STORAGE_KEY, id)
    setCurrentId(id)
  }, [])

  const create = useCallback(
    async (name: string, description: string, currency: string) => {
      const ws = await api.post<Workspace>('/api/v1/workspaces', {
        name,
        description,
        currency,
      })
      await reload()
      select(ws.id)
      return ws
    },
    [reload, select],
  )

  const current = useMemo(
    () => workspaces.find((w) => w.id === currentId) ?? null,
    [workspaces, currentId],
  )

  const value = useMemo<WorkspaceApi>(
    () => ({ workspaces, current, loading, error, select, reload, create }),
    [workspaces, current, loading, error, select, reload, create],
  )

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
}

export function useWorkspace(): WorkspaceApi {
  const ctx = useContext(WorkspaceContext)
  if (!ctx) throw new Error('useWorkspace must be used inside <WorkspaceProvider>')
  return ctx
}
