// The transaction fields, shared by Edit (step 5b) and Add (step 5c):
// Expense or Income, amount, merchant, category, account, date and time, note.

import type { ReactNode } from 'react'

import { formatIdr } from '../lib/format'
import type { Account, Category, Direction } from '../lib/types'
import { Chip, Field, INPUT } from './ui'

export type FormValues = {
  direction: Direction
  amount: string // digits only
  merchant: string
  category_id: string | null
  account_id: string
  occurred_at: string // datetime-local value, Jakarta time
  note: string
}

export function TransactionForm({
  values,
  onChange,
  accounts,
  categories,
  locked = false,
  children,
}: {
  values: FormValues
  onChange: (next: FormValues) => void
  accounts: Account[]
  categories: Category[]
  /** Amount, direction and account can't change while a row is part of a transfer. */
  locked?: boolean
  children?: ReactNode
}) {
  const set = <K extends keyof FormValues>(key: K, value: FormValues[K]) =>
    onChange({ ...values, [key]: value })

  return (
    <div className="flex flex-col gap-gutter-xl">
      <div className="flex gap-gutter-sm" role="group" aria-label="Type">
        <Chip pressed={values.direction === 'debit'} onClick={() => !locked && set('direction', 'debit')}>
          Expense
        </Chip>
        <Chip pressed={values.direction === 'credit'} onClick={() => !locked && set('direction', 'credit')}>
          Income
        </Chip>
      </div>

      <Field label="Amount">
        <div className="flex items-baseline gap-gutter-sm">
          <span className="font-headline text-headline-md text-dark-on-surface-variant">Rp</span>
          <input
            inputMode="numeric"
            autoComplete="off"
            disabled={locked}
            value={values.amount ? formatIdr(Number(values.amount)) : ''}
            onChange={(e) => set('amount', e.target.value.replace(/\D/g, '').replace(/^0+/, ''))}
            placeholder="0"
            className="w-full bg-transparent font-display text-display-lg-mobile tabular-nums text-dark-on-surface placeholder:text-dark-outline focus:outline-none disabled:opacity-60"
          />
        </div>
      </Field>

      <Field label="Merchant">
        <input
          value={values.merchant}
          onChange={(e) => set('merchant', e.target.value)}
          maxLength={200}
          autoComplete="off"
          className={INPUT}
        />
      </Field>

      <div className="flex flex-col gap-gutter-xs">
        <span className="font-label text-label-md text-dark-on-surface-variant">Category</span>
        <div className="flex flex-wrap gap-gutter-sm" role="group" aria-label="Category">
          {categories.map((c) => (
            <Chip
              key={c.id}
              pressed={values.category_id === c.id}
              onClick={() => set('category_id', values.category_id === c.id ? null : c.id)}
            >
              {c.name}
            </Chip>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-gutter-xs">
        <span className="font-label text-label-md text-dark-on-surface-variant">Account</span>
        <div className="flex flex-wrap gap-gutter-sm" role="group" aria-label="Account">
          {accounts.map((a) => (
            <Chip
              key={a.id}
              pressed={values.account_id === a.id}
              onClick={() => !locked && set('account_id', a.id)}
            >
              {a.name}
            </Chip>
          ))}
        </div>
      </div>

      <Field label="Date and time">
        <input
          type="datetime-local"
          value={values.occurred_at}
          onChange={(e) => set('occurred_at', e.target.value)}
          className={INPUT}
        />
      </Field>

      <Field label="Note">
        <input
          value={values.note}
          onChange={(e) => set('note', e.target.value)}
          maxLength={1000}
          className={INPUT}
        />
      </Field>

      {children}
    </div>
  )
}
