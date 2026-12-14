// Load data from the API for a screen: { data, error, loading, slow, reload }.
// `slow` turns true after 3 s, for the "Waking the server" hint after a cold start.

import { useCallback, useEffect, useRef, useState } from 'react'

import { errorText } from './api'

export function useApi<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [slow, setSlow] = useState(false)
  const [tick, setTick] = useState(0)
  const loadRef = useRef(load)
  loadRef.current = load

  useEffect(() => {
    let live = true
    setLoading(true)
    setError(null)
    const timer = window.setTimeout(() => live && setSlow(true), 3000)
    loadRef
      .current()
      .then((value) => live && setData(value))
      .catch((err) => live && setError(errorText(err)))
      .finally(() => {
        window.clearTimeout(timer)
        if (live) {
          setLoading(false)
          setSlow(false)
        }
      })
    return () => {
      live = false
      window.clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])

  const reload = useCallback(() => setTick((n) => n + 1), [])
  return { data, error, loading, slow, reload }
}
