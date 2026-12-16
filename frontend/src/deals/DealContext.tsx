import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, api } from '../lib/api'
import type { Deal } from '../lib/types'
import { useWorkspace } from '../workspace/WorkspaceContext'

interface DealApi {
  deals: Deal[]
  current: Deal | null
  loading: boolean
  error: string | null
  select: (id: string) => void
  reload: () => Promise<void>
  create: (payload: Partial<Deal>) => Promise<Deal>
  update: (id: string, payload: Partial<Deal>) => Promise<Deal>
  remove: (id: string) => Promise<void>
}

const DealContext = createContext<DealApi | null>(null)
const STORAGE_KEY = 'ma_deal'

export function DealProvider({ children }: { children: ReactNode }) {
  const { current: workspace, loading: wsLoading } = useWorkspace()
  const [deals, setDeals] = useState<Deal[]>([])
  const [currentId, setCurrentId] = useState<string | null>(() => sessionStorage.getItem(STORAGE_KEY))
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(async () => {
    if (!workspace) {
      setDeals([])
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      const list = await api.get<Deal[]>('/api/v1/deals', { workspace_id: workspace.id })
      setDeals(list)
      setError(null)
      setCurrentId((prev) => {
        const valid = prev && list.some((d) => d.id === prev)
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
  }, [workspace])

  useEffect(() => {
    if (wsLoading) return
    void reload()
  }, [reload, wsLoading])

  const select = useCallback((id: string) => {
    sessionStorage.setItem(STORAGE_KEY, id)
    setCurrentId(id)
  }, [])

  const create = useCallback(
    async (payload: Partial<Deal>) => {
      if (!workspace) throw new Error('Select a workspace before creating a deal')
      const deal = await api.post<Deal>('/api/v1/deals', { ...payload, workspace_id: workspace.id })
      await reload()
      select(deal.id)
      return deal
    },
    [workspace, reload, select],
  )

  const update = useCallback(
    async (id: string, payload: Partial<Deal>) => {
      const deal = await api.patch<Deal>(`/api/v1/deals/${id}`, payload)
      await reload()
      return deal
    },
    [reload],
  )

  const remove = useCallback(
    async (id: string) => {
      await api.del(`/api/v1/deals/${id}`)
      await reload()
    },
    [reload],
  )

  const current = useMemo(() => deals.find((d) => d.id === currentId) ?? null, [deals, currentId])

  const value = useMemo<DealApi>(
    () => ({ deals, current, loading, error, select, reload, create, update, remove }),
    [deals, current, loading, error, select, reload, create, update, remove],
  )

  return <DealContext.Provider value={value}>{children}</DealContext.Provider>
}

export function useDeals(): DealApi {
  const ctx = useContext(DealContext)
  if (!ctx) throw new Error('useDeals must be used inside <DealProvider>')
  return ctx
}
