// Building blocks of the Rupiah Minimal design (docs/design/), with the class lists of
// the Stitch export, dark mode only. Every interactive element has a pressed state and
// a visible focus ring (index.css), and touch targets of at least 44 px.

import type { ReactNode, SelectHTMLAttributes } from 'react'

const GLASS =
  'rounded-lg backdrop-blur-xl backdrop-saturate-150 border border-dark-on-surface/15 ' +
  'shadow-[inset_0_1px_0_0_rgba(255,255,255,0.14),0_10px_28px_-10px_rgba(0,0,0,0.4)]'

const SURFACES = {
  card: 'bg-gradient-to-b from-dark-surface-container/55 to-dark-surface-container-low/45',
  hero:
    'bg-gradient-to-br from-dark-primary/15 via-dark-surface-container/55 ' +
    'to-dark-surface-container-low/45 shadow-[inset_0_1px_0_0_rgba(255,255,255,0.16),0_12px_32px_-10px_rgba(0,0,0,0.45)]',
  warn:
    'bg-gradient-to-r from-dark-tertiary-container/20 via-dark-surface-container/55 ' +
    'to-dark-surface-container-low/45 border-dark-tertiary/30',
}

export function Glass({
  children,
  variant = 'card',
  className = '',
  as: Tag = 'section',
}: {
  children: ReactNode
  variant?: keyof typeof SURFACES
  className?: string
  as?: 'section' | 'div'
}) {
  return <Tag className={`${GLASS} ${SURFACES[variant]} ${className}`}>{children}</Tag>
}

/** The divided list inside a glass card (Recent, Activity days). */
export const LIST = `${GLASS} ${SURFACES.card} divide-y divide-dark-on-surface/10`

export function Avatar({ text, muted = false }: { text: string; muted?: boolean }) {
  return (
    <div
      aria-hidden="true"
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-dark-surface-container-high to-dark-surface-container-highest"
    >
      <span
        className={`font-label text-label-md ${muted ? 'text-dark-on-surface-variant' : 'text-dark-on-surface'}`}
      >
        {text}
      </span>
    </div>
  )
}

export function Badge({ children, primary = false }: { children: ReactNode; primary?: boolean }) {
  return (
    <span
      className={`inline-flex items-center rounded-full bg-dark-surface-container-high px-gutter-sm py-0.5 font-label text-label-sm ${primary ? 'text-dark-primary' : 'text-dark-on-surface-variant'}`}
    >
      {children}
    </span>
  )
}

/** Progress bar: primary, or apricot (tertiary) when it needs attention. */
export function Bar({ pct, warn = false, faint = false }: { pct: number; warn?: boolean; faint?: boolean }) {
  const width = Math.max(0, Math.min(100, pct))
  return (
    <div
      className={`h-1.5 w-full overflow-hidden rounded-full ${faint ? 'bg-dark-surface-container-highest/70' : 'bg-dark-surface-container-highest'}`}
    >
      <div
        className={`h-full rounded-full bg-gradient-to-r ${warn ? 'from-dark-tertiary-container to-dark-tertiary' : 'from-dark-primary-container to-dark-primary'}`}
        style={{ width: `${width}%` }}
      />
    </div>
  )
}

const CHIP =
  'inline-flex min-h-[44px] items-center rounded-full px-gutter-lg py-gutter-sm font-label text-label-md ' +
  'backdrop-blur-md transition-colors duration-state-change active:scale-[0.98]'
const CHIP_OFF =
  'bg-dark-surface-container/50 border border-dark-on-surface/15 shadow-[inset_0_1px_0_0_rgba(255,255,255,0.1)] ' +
  'text-dark-on-surface-variant hover:text-dark-on-surface'
const CHIP_ON =
  'bg-gradient-to-r from-dark-primary/25 to-dark-secondary-container/40 border border-dark-primary/60 ' +
  'shadow-[inset_0_1px_0_0_rgba(255,255,255,0.2)] text-dark-primary'

export function chipClass(pressed: boolean): string {
  return `${CHIP} ${pressed ? CHIP_ON : CHIP_OFF}`
}

export function Chip({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button type="button" aria-pressed={pressed} onClick={onClick} className={chipClass(pressed)}>
      {children}
    </button>
  )
}

/** A native select styled as a chip: the iPhone shows its own wheel picker. */
export function SelectChip({
  pressed,
  label,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { pressed: boolean; label: string }) {
  return (
    <select
      aria-label={label}
      className={`${chipClass(pressed)} appearance-none pr-gutter-lg`}
      {...props}
    >
      {children}
    </select>
  )
}

export function PrimaryButton({
  children,
  disabled,
  type = 'button',
  onClick,
  className = '',
}: {
  children: ReactNode
  disabled?: boolean
  type?: 'button' | 'submit'
  onClick?: () => void
  className?: string
}) {
  return (
    <button
      type={type}
      disabled={disabled}
      onClick={onClick}
      className={`inline-flex min-h-[48px] items-center justify-center rounded-full bg-gradient-to-r from-dark-primary to-dark-primary-container px-gutter-xl py-gutter-md font-label text-label-lg text-dark-on-primary shadow-[inset_0_1px_0_0_rgba(255,255,255,0.35),0_8px_20px_-4px_rgba(108,137,250,0.35)] transition duration-state-change hover:opacity-90 active:scale-[0.98] disabled:opacity-50 ${className}`}
    >
      {children}
    </button>
  )
}

export function SecondaryButton({
  children,
  onClick,
  danger = false,
  disabled,
  className = '',
}: {
  children: ReactNode
  onClick: () => void
  danger?: boolean
  disabled?: boolean
  className?: string
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex min-h-[44px] items-center justify-center gap-gutter-sm rounded-full border px-gutter-lg py-gutter-sm font-label text-label-md backdrop-blur-xl transition-colors duration-state-change active:scale-[0.98] disabled:opacity-50 ${danger ? 'border-dark-error/50 bg-dark-error/10 text-dark-error' : 'border-dark-on-surface/15 bg-dark-surface-container-high/55 text-dark-on-surface hover:bg-dark-surface-container-high/80'} ${className}`}
    >
      {children}
    </button>
  )
}

export const INPUT =
  'w-full min-h-[44px] rounded border border-dark-outline-variant/40 bg-dark-surface-container-low ' +
  'px-gutter-md py-gutter-sm font-body text-body-lg text-dark-on-surface placeholder:text-dark-outline ' +
  'focus:border-dark-primary focus:outline-none'

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-gutter-xs">
      <span className="font-label text-label-md text-dark-on-surface-variant">{label}</span>
      {children}
    </label>
  )
}

export function Notice({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'error' }) {
  return (
    <p
      role={tone === 'error' ? 'alert' : 'status'}
      className={`font-body text-body-md ${tone === 'error' ? 'text-dark-error' : 'text-dark-on-surface-variant'}`}
    >
      {children}
    </p>
  )
}

/** Loading, waking and error states shared by every screen. */
export function LoadState({
  loading,
  slow,
  error,
  onRetry,
}: {
  loading: boolean
  slow: boolean
  error: string | null
  onRetry: () => void
}) {
  if (error) {
    return (
      <div className="flex flex-col items-start gap-gutter-md">
        <Notice tone="error">{error}</Notice>
        <SecondaryButton onClick={onRetry}>Try again</SecondaryButton>
      </div>
    )
  }
  if (loading) return <Notice>{slow ? 'Waking the server' : 'Loading'}</Notice>
  return null
}
