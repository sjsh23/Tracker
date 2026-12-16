// Client for the FastAPI backend (docs/api.md). Every call sends the Supabase session token.

import { supabase } from './supabase'

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')
const TIMEOUT_MS = 20_000

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

type ErrorBody = { error?: { code?: string; message?: string } }
type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE'

async function send(
  method: Method,
  path: string,
  body: unknown,
  token: string | undefined,
  timeoutMs: number,
) {
  return fetch(BASE_URL + path, {
    method,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(timeoutMs),
  })
}

async function request<T>(
  method: Method,
  path: string,
  body?: unknown,
  timeoutMs: number = TIMEOUT_MS,
): Promise<T> {
  if (!BASE_URL) throw new ApiError(0, 'not_configured', 'Server address not set')
  const { data } = await supabase.auth.getSession()
  let response = await send(method, path, body, data.session?.access_token, timeoutMs)
  if (response.status === 401) {
    // An iPhone PWA resumed after hours has an expired token: its refresh timer did
    // not run while it was suspended. Refresh once and retry before signing out.
    const refreshed = await supabase.auth.refreshSession()
    const token = refreshed.data.session?.access_token
    if (token) response = await send(method, path, body, token, timeoutMs)
    if (response.status === 401) {
      await supabase.auth.signOut()
      throw new ApiError(401, 'unauthorized', 'Please log in again')
    }
  }
  if (!response.ok) {
    const parsed = (await response.json().catch(() => null)) as ErrorBody | null
    const message =
      response.status === 403
        ? 'This account is not the owner'
        : (parsed?.error?.message ?? response.statusText)
    throw new ApiError(response.status, parsed?.error?.code ?? 'error', message)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  /** `timeoutMs` only for calls the server may work on longer (POST /sweep). */
  post: <T>(path: string, body?: unknown, timeoutMs?: number) =>
    request<T>('POST', path, body ?? {}, timeoutMs),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, body),
  delete: (path: string) => request<void>('DELETE', path),
}

/** Short user-facing text for any error from api calls. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof DOMException && error.name === 'TimeoutError') {
    return 'The server did not answer, try again'
  }
  return 'Could not reach the server'
}

/** True when the request gave up waiting: the server may still have done the work. */
export function isTimeout(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'TimeoutError'
}
