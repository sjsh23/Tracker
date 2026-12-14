// Home (docs/design/stitch/home.html): this month at a glance, from GET /dashboard.

import { Link } from 'react-router'

import { ScreenHeader, ScreenMain } from '../components/Shell'
import { TxRow } from '../components/TxRow'
import { Bar, Glass, LIST, LoadState } from '../components/ui'
import { Icon } from '../components/Icon'
import { api } from '../lib/api'
import { formatIdr, formatMonthTitle, formatRupiah } from '../lib/format'
import { useReviewCount } from '../lib/reviewCount'
import type { Dashboard, ReviewCounts } from '../lib/types'
import { useApi } from '../lib/useApi'

// The hero bar turns apricot from 90% (docs/design/design-system.md); category bars
// follow the API's near_limit (from 80%).
const HERO_WARN_PCT = 90

function reviewSummary(review: ReviewCounts): string {
  const parts = []
  if (review.llm_drafts) parts.push(`${review.llm_drafts} drafted by the LLM`)
  if (review.possible_duplicates) {
    const n = review.possible_duplicates
    parts.push(`${n} possible duplicate${n === 1 ? '' : 's'}`)
  }
  if (review.failed) parts.push(`${review.failed} to fill in`)
  return parts.join(', ')
}

export function Home() {
  const { set: setReviewCount } = useReviewCount()
  const { data, error, loading, slow, reload } = useApi(async () => {
    const dashboard = await api.get<Dashboard>('/dashboard')
    setReviewCount(dashboard.review.total)
    return dashboard
  }, [])

  return (
    <>
      <ScreenHeader>
        <span className="font-label text-label-lg text-dark-on-surface-variant">
          {formatMonthTitle()}
        </span>
      </ScreenHeader>
      <ScreenMain>
        <LoadState loading={loading && !data} slow={slow} error={error} onRetry={reload} />
        {data ? <HomeContent data={data} /> : null}
      </ScreenMain>
    </>
  )
}

function HomeContent({ data }: { data: Dashboard }) {
  const pct = data.budget_used_pct
  const recent = data.recent.slice(0, 3)
  return (
    <>
      <Glass variant="hero" className="flex flex-col gap-gutter-md p-gutter-xl">
        <span className="font-body text-body-md text-dark-on-surface-variant">Spent this month</span>
        <div className="flex items-baseline gap-gutter-sm">
          <span className="font-headline text-headline-md text-dark-on-surface-variant">Rp</span>
          <h1 className="font-display text-display-lg-mobile tabular-nums text-dark-on-surface">
            {formatIdr(data.spent_idr)}
          </h1>
        </div>
        {pct !== null ? <Bar pct={pct} warn={pct >= HERO_WARN_PCT} faint /> : null}
        <div className="flex items-center justify-between gap-gutter-sm font-body text-body-md tabular-nums text-dark-on-surface-variant">
          <span>
            {pct !== null
              ? `${pct}% of ${formatRupiah(data.budget_total_idr)} budget`
              : 'No budget this month'}
          </span>
          <span>
            {data.days_left} {data.days_left === 1 ? 'day' : 'days'} left
          </span>
        </div>
      </Glass>

      {data.review.total > 0 ? (
        <Link
          to="/review"
          className="flex min-h-[64px] items-center justify-between gap-gutter-lg rounded-lg border border-dark-tertiary/30 bg-gradient-to-r from-dark-tertiary-container/20 via-dark-surface-container/55 to-dark-surface-container-low/45 px-gutter-xl py-gutter-lg shadow-[inset_0_1px_0_0_rgba(255,255,255,0.14),0_8px_24px_-8px_rgba(0,0,0,0.4)] backdrop-blur-xl transition-opacity duration-state-change hover:opacity-90 active:opacity-80"
        >
          <div className="flex items-center gap-gutter-lg">
            <span className="font-headline text-headline-md tabular-nums text-dark-tertiary">
              {data.review.total}
            </span>
            <div className="flex flex-col gap-0.5">
              <h2 className="font-title text-title-md text-dark-on-surface">waiting for review</h2>
              <p className="font-body text-body-md text-dark-on-surface-variant">
                {reviewSummary(data.review)}
              </p>
            </div>
          </div>
          <Icon name="chevron" className="h-5 w-5 text-dark-on-surface-variant" />
        </Link>
      ) : null}

      {data.by_category.length > 0 ? (
        <Glass className="flex flex-col gap-gutter-lg p-gutter-xl">
          <header className="flex items-baseline justify-between gap-gutter-sm">
            <h2 className="font-title text-title-lg text-dark-on-surface">By category</h2>
            <span className="font-label text-label-md text-dark-on-surface-variant">
              Spent of budget
            </span>
          </header>
          <div className="flex flex-col gap-gutter-lg">
            {data.by_category.map((row) => (
              <div key={row.category?.id ?? 'none'} className="flex flex-col gap-gutter-xs">
                <div className="flex items-baseline justify-between gap-gutter-sm">
                  <span className="font-label text-label-lg text-dark-on-surface">
                    {row.category?.name ?? 'Uncategorized'}
                  </span>
                  <span className="font-body text-body-md tabular-nums text-dark-on-surface">
                    {formatRupiah(row.spent_idr)}
                    {row.budget_idr !== null ? (
                      <span className="text-dark-on-surface-variant"> of {formatIdr(row.budget_idr)}</span>
                    ) : null}
                  </span>
                </div>
                {row.used_pct !== null ? <Bar pct={row.used_pct} warn={row.near_limit} /> : null}
              </div>
            ))}
          </div>
        </Glass>
      ) : null}

      <section className="flex flex-col gap-gutter-md">
        <div className="flex items-baseline justify-between gap-gutter-sm">
          <h2 className="font-title text-title-lg text-dark-on-surface">Recent</h2>
          <Link
            to="/transactions"
            className="font-label text-label-lg text-dark-primary transition-opacity duration-state-change hover:opacity-80"
          >
            See all
          </Link>
        </div>
        {recent.length > 0 ? (
          <div className={LIST}>
            {recent.map((item) => (
              <TxRow key={item.id} item={item} detail="when" />
            ))}
          </div>
        ) : (
          <p className="font-body text-body-md text-dark-on-surface-variant">Nothing recorded yet</p>
        )}
      </section>
    </>
  )
}
