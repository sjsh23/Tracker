// The review queue (docs/api.md section 7). Nothing counts until you confirm it.
// After the list loads, POST /sweep retries stale messages in the background; if it
// processed any, the list loads again. The open item is remembered by id, so new items
// landing above it (the queue is newest first) never switch the card under you.

import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'

import {
  ClosedRow,
  DuplicateBody,
  OpenCard,
  confirmBody,
  initialEdit,
  offerRule,
  type CardEdit,
} from '../components/ReviewCard'
import { ScreenHeader, ScreenMain } from '../components/Shell'
import { Glass, LIST, LoadState, Notice } from '../components/ui'
import { ApiError, api, errorText } from '../lib/api'
import { useReviewCount } from '../lib/reviewCount'
import type { Account, Category, ReviewItem, ReviewPage } from '../lib/types'
import { useApi } from '../lib/useApi'

const SWEEP_TIMEOUT_MS = 40_000 // the server's sweep budget is 30 s

type Action = 'confirm' | 'discard' | 'keep-one' | 'keep-both'

const DONE_TEXT: Record<Action, string> = {
  confirm: 'Confirmed',
  discard: 'Discarded',
  'keep-one': 'Kept one',
  'keep-both': 'Kept both',
}

export function Review() {
  const { data, error, loading, slow, reload } = useApi(
    () =>
      Promise.all([
        api.get<ReviewPage>('/review'),
        api.get<{ items: Account[] }>('/accounts'),
        api.get<{ items: Category[] }>('/categories'),
      ]),
    [],
  )
  const { set: setReviewCount } = useReviewCount()
  const [handled, setHandled] = useState<Set<string>>(() => new Set())
  const [openId, setOpenId] = useState<string | null>(null)
  const [edits, setEdits] = useState<Record<string, CardEdit>>({})
  const [busyId, setBusyId] = useState<string | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [notice, setNotice] = useState<string | null>(null)
  const swept = useRef(false)

  const page = data?.[0] ?? null
  const items: ReviewItem[] = page ? page.items.filter((i) => !handled.has(i.id)) : []
  const handledHere = page ? page.items.length - items.length : 0
  const total = page ? Math.max(0, page.counts.total - handledHere) : null
  // The open item by id; the first one when none is chosen or it is gone.
  const open = items.find((i) => i.id === openId) ?? items[0] ?? null
  const rest = items.filter((i) => i !== open)

  // Pin the open item's id as soon as there is one, so a reload that adds newer items
  // above it keeps the same card open.
  const openItemId = open?.id ?? null
  useEffect(() => {
    if (openItemId !== null && openItemId !== openId) setOpenId(openItemId)
  }, [openItemId, openId])

  useEffect(() => {
    if (total !== null) setReviewCount(total)
  }, [total, setReviewCount])

  // Once per visit, after the first successful load.
  useEffect(() => {
    if (!page || swept.current) return
    swept.current = true
    api
      .post<{ processed: number }>('/sweep', {}, SWEEP_TIMEOUT_MS)
      .then((result) => {
        if (result.processed > 0) reload()
      })
      .catch(() => {
        // A retry helper: nothing to act on if it fails.
      })
  }, [page, reload])

  const position = (item: ReviewItem) => `${items.indexOf(item) + 1} of ${items.length}`
  const editFor = (item: ReviewItem) => edits[item.id] ?? initialEdit(item)

  async function act(item: ReviewItem, action: Action) {
    setBusyId(item.id)
    setNotice(null)
    setErrors((e) => {
      const next = { ...e }
      delete next[item.id]
      return next
    })
    try {
      let ruleSaved = false
      if (action === 'confirm') {
        const edit = editFor(item)
        const result = await api.post<{ rules_saved: unknown[] }>(
          `/review/${item.id}/confirm`,
          confirmBody(edit),
        )
        ruleSaved = offerRule(edit) && result.rules_saved.length > 0
      } else {
        await api.post(`/review/${item.id}/${action}`)
      }
      // Open the next item in the list, or the one before when this was the last.
      const index = items.indexOf(item)
      const next = items[index + 1] ?? items[index - 1] ?? null
      setOpenId(next?.id ?? null)
      setHandled((h) => new Set(h).add(item.id))
      setNotice(ruleSaved ? `${DONE_TEXT[action]}, and the rule too` : DONE_TEXT[action])
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 409)) {
        setHandled((h) => new Set(h).add(item.id))
        setNotice('Already handled somewhere else')
        reload()
      } else {
        setErrors((e) => ({ ...e, [item.id]: errorText(err) }))
      }
    } finally {
      setBusyId(null)
    }
  }

  const actionsFor = (item: ReviewItem) => ({
    onConfirm: () => act(item, 'confirm'),
    onDiscard: () => act(item, 'discard'),
    onKeepOne: () => act(item, 'keep-one'),
    onKeepBoth: () => act(item, 'keep-both'),
  })

  return (
    <>
      <ScreenHeader>
        <div className="flex flex-col gap-gutter-xs">
          <h1 className="font-headline text-headline-lg text-dark-on-surface">Review</h1>
          {total !== null ? (
            <p className="font-body text-body-md text-dark-on-surface-variant">
              {total > 0 ? `${total} to check. Nothing is saved until you confirm.` : 'Nothing to check.'}
            </p>
          ) : null}
        </div>
      </ScreenHeader>
      <ScreenMain>
        <LoadState loading={loading && !data} slow={slow} error={data ? null : error} onRetry={reload} />
        {notice ? <Notice>{notice}</Notice> : null}

        {data && open ? (
          <OpenCard
            key={open.id}
            item={open}
            position={position(open)}
            edit={editFor(open)}
            onEdit={(next) => setEdits((e) => ({ ...e, [open.id]: next }))}
            accounts={data[1].items}
            categories={data[2].items}
            busy={busyId === open.id}
            error={errors[open.id] ?? null}
            actions={actionsFor(open)}
          />
        ) : null}

        {rest.length > 0 ? (
          <section aria-label="More to check" className={LIST}>
            {rest.map((item) =>
              item.kind === 'possible_duplicate' ? (
                <div key={item.id} className="p-gutter-xl">
                  <DuplicateBody
                    item={item}
                    position={position(item)}
                    busy={busyId === item.id}
                    error={errors[item.id] ?? null}
                    actions={actionsFor(item)}
                  />
                </div>
              ) : (
                <ClosedRow
                  key={item.id}
                  item={item}
                  position={position(item)}
                  onOpen={() => setOpenId(item.id)}
                />
              ),
            )}
          </section>
        ) : null}

        {data && items.length === 0 ? (
          <Glass className="flex flex-col gap-gutter-md p-gutter-xl">
            <p className="font-body text-body-lg text-dark-on-surface-variant">
              New receipts show up here when they need a look.
            </p>
            <Link to="/transactions" className="font-label text-label-md text-dark-primary">
              See Activity
            </Link>
          </Glass>
        ) : null}
      </ScreenMain>
    </>
  )
}
