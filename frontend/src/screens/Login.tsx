// Login with Supabase email and password. No design file exists for it, so it follows
// the Rupiah Minimal rules: one glass card, one filled button.

import { useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'

import { Field, Glass, INPUT, Notice, PrimaryButton } from '../components/ui'
import { useAuth } from '../lib/auth'
import { supabaseConfigured } from '../lib/supabase'

export function Login() {
  const { session, signIn } = useAuth()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const from = (location.state as { from?: string } | null)?.from ?? '/'

  if (session) return <Navigate to={from} replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    const problem = await signIn(email.trim(), password)
    if (problem) {
      setError(problem)
      setBusy(false)
    }
  }

  return (
    <div className="relative mx-auto flex min-h-[100dvh] max-w-[480px] flex-col justify-center overflow-hidden px-page-margin">
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 mx-auto max-w-[480px] overflow-hidden">
        <div className="absolute -left-16 -top-20 h-72 w-72 rounded-full bg-dark-primary/15 blur-3xl" />
        <div className="absolute -right-20 top-64 h-64 w-64 rounded-full bg-dark-secondary-container/25 blur-3xl" />
      </div>
      <Glass variant="hero" className="relative z-10 p-gutter-xl">
        <form onSubmit={submit} className="flex flex-col gap-gutter-lg">
          <h1 className="font-headline text-headline-lg text-dark-on-surface">Log in</h1>
          <Field label="Email">
            <input
              type="email"
              autoComplete="email"
              inputMode="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={INPUT}
            />
          </Field>
          <Field label="Password">
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={INPUT}
            />
          </Field>
          {!supabaseConfigured ? <Notice tone="error">Login is not set up on this server</Notice> : null}
          {error ? <Notice tone="error">{error}</Notice> : null}
          <PrimaryButton type="submit" disabled={busy || !supabaseConfigured} className="w-full">
            {busy ? 'Logging in' : 'Log in'}
          </PrimaryButton>
        </form>
      </Glass>
    </div>
  )
}
