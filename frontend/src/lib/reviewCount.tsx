// The review count for the tab badge, from GET /dashboard. Screens call refresh()
// after anything that can change it (edits, deletes, review actions).

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

import { api } from './api'
import type { Dashboard } from './types'

type ReviewCount = { count: number | null; refresh: () => void; set: (n: number) => void }

const Context = createContext<ReviewCount>({ count: null, refresh: () => {}, set: () => {} })

export function ReviewCountProvider({ children }: { children: ReactNode }) {
  const [count, setCount] = useState<number | null>(null)
  const refresh = useCallback(() => {
    api
      .get<Dashboard>('/dashboard?recent_limit=1')
      .then((d) => setCount(d.review.total))
      .catch(() => {})
  }, [])
  useEffect(refresh, [refresh])
  return <Context.Provider value={{ count, refresh, set: setCount }}>{children}</Context.Provider>
}

export function useReviewCount(): ReviewCount {
  return useContext(Context)
}
