// Add a transaction by hand (POST /transactions). As you type the merchant, the category
// is suggested from your merchant rules; picking a chip yourself always wins.

import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'

import { Icon } from '../components/Icon'
import { RuleHint, ruleMerchantOk } from '../components/RuleHint'
import { ScreenHeader, ScreenMain } from '../components/Shell'
import { TransactionForm, type FormValues } from '../components/TransactionForm'
import { LoadState, Notice, PrimaryButton } from '../components/ui'
import { api, errorText, isTimeout } from '../lib/api'
import { fromLocalInput, toLocalInput } from '../lib/format'
import type { Account, Category, RuleSaved, Suggestion } from '../lib/types'
import { useApi } from '../lib/useApi'

const LAST_ACCOUNT_KEY = 'tracker.lastAccountId'
const SUGGEST_DELAY_MS = 300
const SUGGEST_MIN_LENGTH = 2

function lastAccountId(): string | null {
  try {
    return window.localStorage.getItem(LAST_ACCOUNT_KEY)
  } catch {
    return null
  }
}

function rememberAccount(id: string) {
  try {
    window.localStorage.setItem(LAST_ACCOUNT_KEY, id)
  } catch {
    // Private mode or storage full: the default is only a convenience.
  }
}

export function Add() {
  const navigate = useNavigate()
  const { data, error, loading, slow, reload } = useApi(
    () =>
      Promise.all([
        api.get<{ items: Account[] }>('/accounts'),
        api.get<{ items: Category[] }>('/categories'),
      ]),
    [],
  )

  function close() {
    // history.state.idx is react-router's position: 0 means Add was opened directly.
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (idx > 0) navigate(-1)
    else navigate('/', { replace: true })
  }

  return (
    <>
      <ScreenHeader>
        <div className="flex items-center gap-gutter-sm">
          <button
            type="button"
            onClick={close}
            aria-label="Close"
            className="inline-flex h-11 w-11 items-center justify-center rounded-full text-dark-on-surface-variant hover:text-dark-on-surface active:scale-[0.97]"
          >
            <Icon name="close" />
          </button>
          <h1 className="font-headline text-headline-md text-dark-on-surface">Add transaction</h1>
        </div>
      </ScreenHeader>
      <ScreenMain>
        <LoadState loading={loading && !data} slow={slow} error={error} onRetry={reload} />
        {data ? <AddForm accounts={data[0].items} categories={data[1].items} /> : null}
      </ScreenMain>
    </>
  )
}

function AddForm({ accounts, categories }: { accounts: Account[]; categories: Category[] }) {
  const navigate = useNavigate()
  const [values, setValues] = useState<FormValues>(() => {
    const remembered = lastAccountId()
    return {
      direction: 'debit',
      amount: '',
      merchant: '',
      category_id: null,
      account_id: accounts.some((a) => a.id === remembered) ? remembered! : (accounts[0]?.id ?? ''),
      occurred_at: toLocalInput(new Date().toISOString()),
      note: '',
    }
  })
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null)
  const [pickedByHand, setPickedByHand] = useState(false)
  const [saveRule, setSaveRule] = useState(true)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const pickedRef = useRef(false)
  pickedRef.current = pickedByHand

  // Ask for a category suggestion 300 ms after the last keystroke in Merchant. An
  // answer for an older merchant is dropped (the cleanup marks it stale).
  const merchant = values.merchant.trim()
  useEffect(() => {
    if (merchant.length < SUGGEST_MIN_LENGTH) {
      setSuggestion(null)
      return
    }
    let live = true
    const timer = window.setTimeout(() => {
      api
        .get<Suggestion>(`/categories/suggest?merchant=${encodeURIComponent(merchant)}`)
        .then((answer) => {
          if (!live) return
          setSuggestion(answer)
          if (!pickedRef.current) {
            setValues((v) => ({ ...v, category_id: answer.category?.id ?? null }))
          }
        })
        .catch(() => {
          // A suggestion is optional; you can still pick the category yourself.
        })
    }, SUGGEST_DELAY_MS)
    return () => {
      live = false
      window.clearTimeout(timer)
    }
  }, [merchant])

  function change(next: FormValues) {
    if (next.category_id !== values.category_id) setPickedByHand(true)
    setValues(next)
  }

  const categoryName = categories.find((c) => c.id === values.category_id)?.name ?? null
  // docs/api.md section 6: offer the rule when no rule exists, or it points elsewhere.
  // The suggestion must be for the merchant as typed now, not an older one.
  const suggestionCurrent = suggestion !== null && suggestion.merchant.trim() === merchant
  const offerRule =
    ruleMerchantOk(merchant) &&
    categoryName !== null &&
    (!suggestionCurrent || suggestion.rule === null || suggestion.category?.id !== values.category_id)
  const valid = Number(values.amount) > 0 && Boolean(values.account_id) && Boolean(values.occurred_at)

  async function save() {
    setBusy(true)
    setMessage(null)
    try {
      const result = await api.post<{ rule_saved: RuleSaved }>('/transactions', {
        direction: values.direction,
        amount_idr: Number(values.amount),
        account_id: values.account_id,
        merchant: merchant || null,
        category_id: values.category_id,
        occurred_at: fromLocalInput(values.occurred_at),
        note: values.note.trim() || null,
        save_rule: offerRule && saveRule,
      })
      rememberAccount(values.account_id)
      navigate('/transactions', {
        replace: true,
        state: { saved: result.rule_saved ? 'Saved, and the rule too' : 'Saved' },
      })
    } catch (err) {
      setMessage(
        isTimeout(err)
          ? 'The server did not answer. It may have saved this: check Activity before trying again.'
          : errorText(err),
      )
      setBusy(false)
    }
  }

  if (accounts.length === 0) {
    return <Notice>No accounts are set up yet, so there is nothing to add to.</Notice>
  }

  return (
    <div className="flex flex-col gap-gutter-xl pb-gutter-xl">
      <TransactionForm values={values} onChange={change} accounts={accounts} categories={categories}>
        {offerRule ? (
          <RuleHint checked={saveRule} onChange={setSaveRule} merchant={merchant} category={categoryName} />
        ) : null}
      </TransactionForm>

      {message ? <Notice tone="error">{message}</Notice> : null}

      <PrimaryButton onClick={save} disabled={busy || !valid} className="w-full">
        Save transaction
      </PrimaryButton>
    </div>
  )
}
