// Display helpers. Money is whole rupiah, shown with dot thousands separators and no
// decimals (Rp 4.312.500). Dates and times are always in Jakarta time.

import type { Direction, MessageSource, Source } from './types'

const TZ = 'Asia/Jakarta'
const groups = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 })

/** 4312500 -> "4.312.500" */
export function formatIdr(amount: number): string {
  return groups.format(amount)
}

/** 4312500 -> "Rp 4.312.500" */
export function formatRupiah(amount: number): string {
  return `Rp ${formatIdr(amount)}`
}

/** Debits "−Rp 68.000" (a real minus sign), credits "+Rp 68.000", transfers unsigned. */
export function formatSigned(amount: number, direction: Direction | null): string {
  if (direction === 'debit') return `−${formatRupiah(amount)}`
  if (direction === 'credit') return `+${formatRupiah(amount)}`
  return formatRupiah(amount)
}

const monthTitle = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric', timeZone: TZ })
const monthName = new Intl.DateTimeFormat('en-GB', { month: 'long', timeZone: TZ })
const dayMonth = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', timeZone: TZ })
const weekday = new Intl.DateTimeFormat('en-GB', { weekday: 'long', timeZone: TZ })
const clock = new Intl.DateTimeFormat('en-GB', {
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
  timeZone: TZ,
})
const isoDay = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  timeZone: TZ,
})

/** "December 2026", in Jakarta time. */
export function formatMonthTitle(date: Date = new Date()): string {
  return monthTitle.format(date)
}

/** "2026-12" -> "December" (or "December 2025" when not this year). */
export function monthLabel(month: string, today: Date = new Date()): string {
  const date = new Date(`${month}-15T12:00:00+07:00`)
  return month.slice(0, 4) === jakartaDate(today).slice(0, 4)
    ? monthName.format(date)
    : monthTitle.format(date)
}

/** The Jakarta calendar date "YYYY-MM-DD" of a moment. */
export function jakartaDate(date: Date): string {
  return isoDay.format(date)
}

/** "YYYY-MM" of the current Jakarta month, and the months before it. */
export function recentMonths(count: number, today: Date = new Date()): string[] {
  const [year, month] = jakartaDate(today).split('-').map(Number)
  return Array.from({ length: count }, (_, i) => {
    const total = year * 12 + (month - 1) - i
    return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, '0')}`
  })
}

function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(`${a}T00:00:00Z`) - Date.parse(`${b}T00:00:00Z`)) / 86_400_000)
}

/** "2026-12-12" -> "Today, 12 December", "Yesterday, 11 December" or "Thursday, 10 December". */
export function dayHeader(date: string, today: Date = new Date()): string {
  const day = new Date(`${date}T12:00:00+07:00`)
  const ago = daysBetween(jakartaDate(today), date)
  const prefix = ago === 0 ? 'Today' : ago === 1 ? 'Yesterday' : weekday.format(day)
  return `${prefix}, ${dayMonth.format(day)}`
}

/** Home's recent rows: "12:41" today, "yesterday", else "10 December". */
export function timeOrDay(iso: string, today: Date = new Date()): string {
  const moment = new Date(iso)
  const ago = daysBetween(jakartaDate(today), jakartaDate(moment))
  if (ago === 0) return clock.format(moment)
  if (ago === 1) return 'yesterday'
  return dayMonth.format(moment)
}

/** "GrabFood" -> "GR", "Kopi Kenangan" -> "KK". */
export function initials(text: string | null): string {
  const words = (text ?? '').trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return '?'
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase()
  return (words[0][0] + words[1][0]).toUpperCase()
}

export const SOURCE_LABEL: Record<Source, string> = { regex: 'Auto', llm: 'LLM', manual: 'Manual' }

/** A datetime-local input value ("2026-12-12T10:22") in Jakarta time, and back. */
export function toLocalInput(iso: string): string {
  const moment = new Date(iso)
  return `${jakartaDate(moment)}T${clock.format(moment)}`
}

export function fromLocalInput(value: string): string {
  return `${value}:00+07:00`
}

/** Message sources as they read in a sentence: "an email", "an SMS". */
const SOURCE_NOUN: Record<MessageSource, string> = {
  email: 'email',
  sms: 'SMS',
  screenshot: 'screenshot',
  manual: 'manual entry',
}

export function sourceNoun(source: MessageSource): string {
  return SOURCE_NOUN[source]
}

/** "an email", "an SMS", "a screenshot", "a manual entry". */
export function withArticle(word: string): string {
  return `${/^[aeiou]|^SMS/i.test(word) ? 'an' : 'a'} ${word}`
}

/** A gap between two messages: "40 s", "12 min", "3 h", "2 days". */
export function formatGap(seconds: number): string {
  if (seconds < 60) return `${seconds} s`
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`
  if (seconds < 86_400) return `${Math.round(seconds / 3600)} h`
  const days = Math.round(seconds / 86_400)
  return days === 1 ? '1 day' : `${days} days`
}

/** "at 10:22" today, "yesterday at 10:22", else "on 10 December at 10:22". */
export function atTime(iso: string, today: Date = new Date()): string {
  const moment = new Date(iso)
  const ago = daysBetween(jakartaDate(today), jakartaDate(moment))
  const time = clock.format(moment)
  if (ago === 0) return `at ${time}`
  if (ago === 1) return `yesterday at ${time}`
  return `on ${dayMonth.format(moment)} at ${time}`
}
