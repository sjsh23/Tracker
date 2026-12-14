// Placeholder Home (step 3). The real Home is built in step 5 from GET /dashboard.

import { useEffect, useState } from 'react'

import { ApiError, apiGet } from './lib/api'
import { formatIdr, formatMonthTitle } from './lib/format'

type ServerState = 'checking' | 'waking' | 'online' | 'unreachable' | 'not_configured'

// Vercel starts the backend on demand: the first request after idle time (a cold
// start) takes a few seconds. Retry for a while before calling it unreachable.
const GIVE_UP_AFTER_MS = 30_000
const RETRY_EVERY_MS = 3_000

function useServerState(): ServerState {
  const [state, setState] = useState<ServerState>('checking')

  useEffect(() => {
    let cancelled = false
    let timer: number | undefined
    const started = Date.now()

    async function attempt() {
      try {
        await apiGet<{ status: string }>('/health', { timeoutMs: 10_000 })
        if (!cancelled) setState('online')
      } catch (error) {
        if (cancelled) return
        if (error instanceof ApiError && error.code === 'not_configured') {
          setState('not_configured')
        } else if (Date.now() - started > GIVE_UP_AFTER_MS) {
          setState('unreachable')
        } else {
          setState('waking')
          timer = window.setTimeout(attempt, RETRY_EVERY_MS)
        }
      }
    }

    attempt()
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [])

  return state
}

const STATUS: Record<ServerState, { text: string; dot: string }> = {
  checking: { text: 'Checking the server', dot: 'bg-dark-outline' },
  waking: { text: 'Waking the server', dot: 'bg-dark-tertiary' },
  online: { text: 'Server online', dot: 'bg-dark-primary' },
  unreachable: { text: 'Server unreachable', dot: 'bg-dark-error' },
  not_configured: { text: 'Server address not set', dot: 'bg-dark-error' },
}

export default function App() {
  const server = useServerState()
  const status = STATUS[server]

  return (
    <div className="relative mx-auto flex min-h-[100dvh] max-w-[480px] flex-col overflow-x-hidden pb-28">
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 mx-auto max-w-[480px] overflow-hidden">
        <div className="absolute -left-16 -top-20 h-72 w-72 rounded-full bg-dark-primary/15 blur-3xl" />
        <div className="absolute -right-20 top-64 h-64 w-64 rounded-full bg-dark-secondary-container/25 blur-3xl" />
      </div>

      <header className="relative z-10 flex items-center justify-between gap-gutter-md px-page-margin pb-gutter-md pt-gutter-xl">
        <span className="font-label text-label-lg text-dark-on-surface-variant">{formatMonthTitle()}</span>
      </header>

      <main className="relative z-10 flex flex-1 flex-col gap-gutter-xl px-page-margin">
        <section className="flex flex-col gap-gutter-md rounded-lg border border-dark-on-surface/15 bg-gradient-to-br from-dark-primary/15 via-dark-surface-container/55 to-dark-surface-container-low/45 p-gutter-xl shadow-[inset_0_1px_0_0_rgba(255,255,255,0.16),0_12px_32px_-10px_rgba(0,0,0,0.45)] backdrop-blur-xl backdrop-saturate-150">
          <span className="font-body text-body-md text-dark-on-surface-variant">Spent this month</span>
          <div className="flex items-baseline gap-gutter-sm">
            <span className="font-headline text-headline-md text-dark-on-surface-variant">Rp</span>
            <h1 className="font-display text-display-lg-mobile tabular-nums text-dark-on-surface">{formatIdr(0)}</h1>
          </div>
          <span className="font-body text-body-md text-dark-on-surface-variant">Nothing recorded yet</span>
        </section>

        <p role="status" className="flex items-center gap-gutter-sm font-body text-body-md text-dark-on-surface-variant">
          <span aria-hidden="true" className={`h-2 w-2 rounded-full ${status.dot}`} />
          {status.text}
        </p>
      </main>
    </div>
  )
}
