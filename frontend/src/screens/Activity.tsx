// Activity (docs/design/stitch/activity.html): every confirmed transaction of a month,
// searched as you type, filtered by month, account and category, grouped by day.

import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router'

import { Icon } from '../components/Icon'
import { ScreenHeader, ScreenMain } from '../components/Shell'
import { TxRow } from '../components/TxRow'
import { LIST, LoadState, Notice, SecondaryButton, SelectChip } from '../components/ui'
import { api, errorText } from '../lib/api'
import { dayHeader, formatRupiah, jakartaDate, monthLabel, recentMonths } from '../lib/format'
import type { Account, Category, DayTotal, ListItem, TransactionPage } from '../lib/types'
import { useApi } from '../lib/useApi'

const PAGE_SIZE = 20
const SEARCH_DELAY_MS = 300

type Filters = { month: string; account: string; category: string; q: string }

function query(filters: Filters, cursor: string | null): string {
  const params = new URLSearchParams({ month: filters.month, limit: String(PAGE_SIZE) })
  if (filters.account) params.set('account_id', filters.account)
  if (filters.category) params.set('category_id', filters.category)
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (cursor) params.set('cursor', cursor)
  return `/transactions?${params}`
}

function dayTotalText(total: DayTotal | undefined): string {
  if (!total) return ''
  if (total.spent_idr > 0) return `−${formatRupiah(total.spent_idr)}`
  if (total.income_idr > 0) return `+${formatRupiah(total.income_idr)}`
  return formatRupiah(0)
}

export function Activity() {
  const months = useMemo(() => recentMonths(12), [])
  // "Saved" after an edit, passed by the edit screen when it returns here.
  const saved = (useLocation().state as { saved?: string } | null)?.saved
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState<Filters>({
    month: months[0],
    account: '',
    category: '',
    q: '',
  })
  const [items, setItems] = useState<ListItem[]>([])
  const [totals, setTotals] = useState<Record<string, DayTotal>>({})
  const [cursor, setCursor] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [slow, setSlow] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const generation = useRef(0)
  const sentinel = useRef<HTMLDivElement>(null)

  const options = useApi(
    () => Promise.all([api.get<{ items: Account[] }>('/accounts'), api.get<{ items: Category[] }>('/categories')]),
    [],
  )
  const [accounts, categories] = options.data ?? [{ items: [] }, { items: [] }]

  // Search as you type, after a short pause.
  useEffect(() => {
    const timer = window.setTimeout(
      () => setFilters((f) => (f.q === search ? f : { ...f, q: search })),
      SEARCH_DELAY_MS,
    )
    return () => window.clearTimeout(timer)
  }, [search])

  async function loadPage(from: string | null, fresh: boolean) {
    const mine = ++generation.current
    setLoading(true)
    setError(null)
    const timer = window.setTimeout(() => setSlow(true), 3000)
    try {
      const page = await api.get<TransactionPage>(query(filters, from))
      if (mine !== generation.current) return // a newer search replaced this one
      setItems((old) => (fresh ? page.items : [...old, ...page.items]))
      setTotals((old) => {
        const next = fresh ? {} : { ...old }
        for (const total of page.day_totals) next[total.date] = total
        return next
      })
      setCursor(page.next_cursor)
    } catch (err) {
      if (mine === generation.current) setError(errorText(err))
    } finally {
      window.clearTimeout(timer)
      if (mine === generation.current) {
        setLoading(false)
        setSlow(false)
      }
    }
  }

  // A new filter or search starts again from the first page.
  useEffect(() => {
    loadPage(null, true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters, attempt])

  // Load the next page when the end of the list comes into view.
  useEffect(() => {
    const node = sentinel.current
    if (!node || !cursor || loading) return
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) loadPage(cursor, false)
    })
    observer.observe(node)
    return () => observer.disconnect()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cursor, loading])

  const days = useMemo(() => {
    const groups: { date: string; items: ListItem[] }[] = []
    for (const item of items) {
      const date = jakartaDate(new Date(item.occurred_at))
      const last = groups[groups.length - 1]
      if (last && last.date === date) last.items.push(item)
      else groups.push({ date, items: [item] })
    }
    return groups
  }, [items])

  const filtered = Boolean(filters.q.trim() || filters.account || filters.category)

  return (
    <>
      <ScreenHeader>
        <h1 className="font-headline text-headline-lg text-dark-on-surface">Transactions</h1>
      </ScreenHeader>
      <ScreenMain>
        {saved ? <Notice>{saved}</Notice> : null}
        <section className="flex flex-col gap-gutter-md">
          <label className="relative flex items-center">
            <span className="sr-only">Search transactions</span>
            <Icon
              name="search"
              className="pointer-events-none absolute left-gutter-lg z-10 h-5 w-5 text-dark-on-surface-variant"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search merchant or note"
              enterKeyHint="search"
              className="min-h-[44px] w-full rounded-full border border-dark-on-surface/15 bg-dark-surface-container/50 py-gutter-md pl-11 pr-gutter-lg font-body text-body-md text-dark-on-surface shadow-[inset_0_1px_0_0_rgba(255,255,255,0.12)] backdrop-blur-xl placeholder:text-dark-outline focus:border-dark-primary focus:outline-none"
            />
          </label>
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <SelectChip
              label="Month"
              pressed
              value={filters.month}
              onChange={(e) => setFilters((f) => ({ ...f, month: e.target.value }))}
            >
              {months.map((m) => (
                <option key={m} value={m}>
                  {monthLabel(m)}
                </option>
              ))}
            </SelectChip>
            <SelectChip
              label="Account"
              pressed={Boolean(filters.account)}
              value={filters.account}
              onChange={(e) => setFilters((f) => ({ ...f, account: e.target.value }))}
            >
              <option value="">All accounts</option>
              {accounts.items.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </SelectChip>
            <SelectChip
              label="Category"
              pressed={Boolean(filters.category)}
              value={filters.category}
              onChange={(e) => setFilters((f) => ({ ...f, category: e.target.value }))}
            >
              <option value="">Category</option>
              {categories.items.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </SelectChip>
          </div>
        </section>

        {days.map((day) => (
          <section key={day.date} className="flex flex-col gap-gutter-sm">
            <div className="flex items-baseline justify-between gap-gutter-sm px-gutter-xs font-label text-label-md text-dark-on-surface-variant">
              <h2>{dayHeader(day.date)}</h2>
              <span className="tabular-nums">{dayTotalText(totals[day.date])}</span>
            </div>
            <div className={LIST}>
              {day.items.map((item) => (
                <TxRow key={item.id} item={item} detail="account" />
              ))}
            </div>
          </section>
        ))}

        <LoadState
          loading={loading}
          slow={slow}
          error={error}
          onRetry={() => (items.length ? loadPage(cursor, false) : setAttempt((n) => n + 1))}
        />
        {!loading && !error && items.length === 0 ? (
          <p className="font-body text-body-md text-dark-on-surface-variant">
            {filtered ? 'No transactions match' : 'Nothing recorded this month'}
          </p>
        ) : null}
        {cursor && !loading && !error ? (
          <div ref={sentinel} className="flex justify-center">
            <SecondaryButton onClick={() => loadPage(cursor, false)}>Load more</SecondaryButton>
          </div>
        ) : null}
      </ScreenMain>
    </>
  )
}
