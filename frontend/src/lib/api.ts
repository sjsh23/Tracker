// Small client for the FastAPI backend (docs/api.md).

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')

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

export async function apiGet<T>(path: string, { timeoutMs = 15_000 } = {}): Promise<T> {
  if (!BASE_URL) {
    throw new ApiError(0, 'not_configured', 'VITE_API_BASE_URL is not set')
  }
  const response = await fetch(BASE_URL + path, { signal: AbortSignal.timeout(timeoutMs) })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ErrorBody | null
    throw new ApiError(
      response.status,
      body?.error?.code ?? 'error',
      body?.error?.message ?? response.statusText,
    )
  }
  return (await response.json()) as T
}
