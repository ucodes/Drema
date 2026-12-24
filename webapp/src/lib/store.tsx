import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react'
import { api } from './api'
import type { Child, Home, Me } from './types'

interface Ctx {
  me: Me | null
  child: Child | null
  home: Home | null
  error: string | null
  loading: boolean
  now: number
  refresh: () => Promise<void>
  refreshMe: () => Promise<void>
  switchChild: (id: number) => Promise<void>
  toast: (text: string) => void
  toastText: string | null
}

const AppCtx = createContext<Ctx | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [home, setHome] = useState<Home | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [now, setNow] = useState(Date.now())
  const [toastText, setToast] = useState<string | null>(null)

  const child = me?.children.find((c) => c.id === me.active_child_id) || me?.children[0] || null

  const refreshMe = useCallback(async () => {
    try {
      const m = await api<Me>('/me')
      setMe(m)
      setError(null)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [])

  const refresh = useCallback(async () => {
    if (!child) return
    try {
      setHome(await api<Home>(`/children/${child.id}/home`))
    } catch (e) {
      setError((e as Error).message)
    }
  }, [child?.id])

  const switchChild = useCallback(async (id: number) => {
    await api('/me/active-child', { body: { child_id: id } })
    setHome(null)
    await refreshMe()
  }, [refreshMe])

  const toast = useCallback((text: string) => {
    setToast(text)
    window.setTimeout(() => setToast(null), 2600)
  }, [])

  useEffect(() => {
    refreshMe()
  }, [refreshMe])

  useEffect(() => {
    refresh()
    const t = window.setInterval(refresh, 60000)
    return () => window.clearInterval(t)
  }, [refresh])

  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 20000)
    const onVis = () => {
      if (document.visibilityState === 'visible') {
        setNow(Date.now())
        refresh()
      }
    }
    document.addEventListener('visibilitychange', onVis)
    return () => {
      window.clearInterval(t)
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [refresh])

  return (
    <AppCtx.Provider value={{ me, child, home, error, loading, now, refresh, refreshMe, switchChild, toast, toastText }}>
      {children}
    </AppCtx.Provider>
  )
}

export function useApp(): Ctx {
  const c = useContext(AppCtx)
  if (!c) throw new Error('AppProvider missing')
  return c
}
