// Edit one transaction (opened from Activity or Home). Save sends only the changed
// fields; Delete asks for a second tap first, because it can't be undone.

import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { Icon } from '../components/Icon'
import { ScreenHeader, ScreenMain } from '../components/Shell'
import { TransactionForm, type FormValues } from '../components/TransactionForm'
import { LoadState, Notice, PrimaryButton, SecondaryButton } from '../components/ui'
import { api, errorText } from '../lib/api'
import { fromLocalInput, toLocalInput } from '../lib/format'
import { useReviewCount } from '../lib/reviewCount'
import type { Account, Category, RuleSaved, TransactionDetail } from '../lib/types'
import { useApi } from '../lib/useApi'

const CONFIRM_RESET_MS = 5000

function toValues(tx: TransactionDetail): FormValues {
  return {
    direction: tx.direction,
    amount: String(tx.amount_idr),
    merchant: tx.merchant ?? '',
    category_id: tx.category?.id ?? null,
    account_id: tx.account.id,
    occurred_at: toLocalInput(tx.occurred_at),
    note: tx.note ?? '',
  }
}

/** Only the fields that changed, in the API's shape (docs/api.md, PATCH /transactions). */
function changes(before: FormValues, after: FormValues): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  if (after.direction !== before.direction) out.direction = after.direction
  if (after.amount !== before.amount) out.amount_idr = Number(after.amount)
  if (after.merchant.trim() !== before.merchant.trim()) out.merchant = after.merchant.trim() || null
  if (after.category_id !== before.category_id) out.category_id = after.category_id
  if (after.account_id !== before.account_id) out.account_id = after.account_id
  if (after.occurred_at !== before.occurred_at) out.occurred_at = fromLocalInput(after.occurred_at)
  if (after.note.trim() !== before.note.trim()) out.note = after.note.trim() || null
  return out
}

export function EditTransaction() {
  const { id = '' } = useParams()
  const { data, error, loading, slow, reload } = useApi(
    () =>
      Promise.all([
        api.get<TransactionDetail>(`/transactions/${id}`),
        api.get<{ items: Account[] }>('/accounts'),
        api.get<{ items: Category[] }>('/categories'),
      ]),
    [id],
  )

  return (
    <>
      <ScreenHeader>
        <div className="flex items-center gap-gutter-sm">
          <Link
            to="/transactions"
            aria-label="Back to transactions"
            className="inline-flex h-11 w-11 items-center justify-center rounded-full text-dark-on-surface-variant hover:text-dark-on-surface"
          >
            <Icon name="back" />
          </Link>
          <h1 className="font-headline text-headline-md text-dark-on-surface">Edit transaction</h1>
        </div>
      </ScreenHeader>
      <ScreenMain>
        <LoadState loading={loading && !data} slow={slow} error={error} onRetry={reload} />
        {data ? (
          <EditForm key={data[0].updated_at} tx={data[0]} accounts={data[1].items} categories={data[2].items} />
        ) : null}
      </ScreenMain>
    </>
  )
}

function EditForm({
  tx,
  accounts,
  categories,
}: {
  tx: TransactionDetail
  accounts: Account[]
  categories: Category[]
}) {
  const navigate = useNavigate()
  const { refresh: refreshReviewCount } = useReviewCount()
  const initial = toValues(tx)
  const [values, setValues] = useState(initial)
  const [saveRule, setSaveRule] = useState(true)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null)
  const [confirming, setConfirming] = useState(false)
  const confirmTimer = useRef<number | undefined>(undefined)
  const locked = tx.is_transfer && tx.transfer_peer_id !== null

  useEffect(() => () => window.clearTimeout(confirmTimer.current), [])

  const diff = changes(initial, values)
  const categoryName = categories.find((c) => c.id === values.category_id)?.name
  const offerRule = 'category_id' in diff && Boolean(values.merchant.trim()) && Boolean(categoryName)
  const valid = Number(values.amount) > 0 && Boolean(values.occurred_at)

  async function save() {
    setBusy(true)
    setMessage(null)
    try {
      const result = await api.patch<{ rule_saved: RuleSaved }>(`/transactions/${tx.id}`, {
        ...diff,
        save_rule: offerRule && saveRule,
      })
      refreshReviewCount()
      navigate('/transactions', {
        state: { saved: result.rule_saved ? 'Saved, and the rule too' : 'Saved' },
      })
    } catch (err) {
      setMessage({ text: errorText(err), error: true })
      setBusy(false)
    }
  }

  function askDelete() {
    setConfirming(true)
    window.clearTimeout(confirmTimer.current)
    confirmTimer.current = window.setTimeout(() => setConfirming(false), CONFIRM_RESET_MS)
  }

  async function reallyDelete() {
    window.clearTimeout(confirmTimer.current)
    setBusy(true)
    setMessage(null)
    try {
      await api.delete(`/transactions/${tx.id}`)
      refreshReviewCount()
      navigate('/transactions', { replace: true })
    } catch (err) {
      setMessage({ text: errorText(err), error: true })
      setBusy(false)
      setConfirming(false)
    }
  }

  return (
    <div className="flex flex-col gap-gutter-xl pb-gutter-xl">
      {locked ? (
        <Notice>
          Part of a transfer: amount, type and account are locked until the transfer is undone.
        </Notice>
      ) : null}
      <TransactionForm
        values={values}
        onChange={setValues}
        accounts={accounts}
        categories={categories}
        locked={locked}
      >
        {offerRule ? (
          <label className="flex min-h-[44px] items-start gap-gutter-md font-body text-body-md text-dark-on-surface-variant">
            <input
              type="checkbox"
              checked={saveRule}
              onChange={(e) => setSaveRule(e.target.checked)}
              className="mt-0.5 h-5 w-5 accent-dark-primary"
            />
            <span>
              Next time, {values.merchant.trim()} is filed under {categoryName} automatically.
            </span>
          </label>
        ) : null}
      </TransactionForm>

      {message ? <Notice tone={message.error ? 'error' : 'muted'}>{message.text}</Notice> : null}

      <PrimaryButton
        onClick={save}
        disabled={busy || !valid || Object.keys(diff).length === 0}
        className="w-full"
      >
        Save changes
      </PrimaryButton>

      {confirming ? (
        <div className="flex items-center gap-gutter-sm" role="group" aria-label="Confirm delete">
          <SecondaryButton danger onClick={reallyDelete} disabled={busy} className="flex-1">
            <Icon name="trash" className="h-5 w-5" />
            Tap again to delete
          </SecondaryButton>
          <SecondaryButton onClick={() => setConfirming(false)} disabled={busy}>
            Cancel
          </SecondaryButton>
        </div>
      ) : (
        <SecondaryButton onClick={askDelete} disabled={busy}>
          <Icon name="trash" className="h-5 w-5" />
          Delete
        </SecondaryButton>
      )}
    </div>
  )
}
