// The review queue's cards (docs/api.md section 7, docs/design/stitch/review.html):
// an LLM draft, a possible duplicate, and a failed message to fill in by hand. The
// edits live in the Review screen, per item id, so they survive collapsing a card and
// the reload after the sweep.

import {
  atTime,
  formatGap,
  formatIdr,
  formatRupiah,
  fromLocalInput,
  sourceNoun,
  toLocalInput,
  withArticle,
} from '../lib/format'
import type { Account, Category, Direction, ReviewItem } from '../lib/types'
import { Icon } from './Icon'
import { MaskedText, PlainText } from './MaskedText'
import { RuleHint, ruleMerchantOk } from './RuleHint'
import { Chip, Field, Glass, INPUT, Notice, PrimaryButton, SecondaryButton } from './ui'

// --- the edit model ----------------------------------------------------------

export type RowEdit = {
  /** The draft's id, or null for a row you fill in for a failed message. */
  draftId: string | null
  include: boolean
  direction: Direction
  amount: string // digits only
  merchant: string
  category_id: string | null
  /** The category the row came with, to tell whether you changed it. */
  original_category_id: string | null
  account_id: string
  occurred_at: string // datetime-local value, Jakarta time
}

export type CardEdit = { rows: RowEdit[]; saveRule: boolean }

export function initialEdit(item: ReviewItem): CardEdit {
  if (item.drafts.length > 0) {
    return {
      saveRule: true,
      rows: item.drafts.map((d) => ({
        draftId: d.id,
        include: true,
        direction: d.direction,
        amount: String(d.amount_idr),
        merchant: d.merchant ?? '',
        category_id: d.category?.id ?? null,
        original_category_id: d.category?.id ?? null,
        account_id: d.account.id,
        occurred_at: toLocalInput(d.occurred_at),
      })),
    }
  }
  return {
    saveRule: true,
    rows: [
      {
        draftId: null,
        include: true,
        direction: 'debit',
        amount: '',
        merchant: '',
        category_id: null,
        original_category_id: null,
        account_id: item.account?.id ?? '',
        occurred_at: toLocalInput(item.received_at),
      },
    ],
  }
}

function included(edit: CardEdit): RowEdit[] {
  return edit.rows.filter((r) => r.include)
}

export function editValid(edit: CardEdit): boolean {
  const rows = included(edit)
  return (
    rows.length > 0 &&
    rows.every((r) => Number(r.amount) > 0 && Boolean(r.account_id) && Boolean(r.occurred_at))
  )
}

/**
 * Offer "Next time..." when you changed a row's category and its merchant is long enough
 * for a rule. With save_rule the backend saves a rule for every confirmed row that has a
 * merchant and a category, so the hint is held back if any of those merchants is too
 * short: no rule shorter than 4 characters is ever saved from here.
 */
export function offerRule(edit: CardEdit): boolean {
  const rows = included(edit)
  const changed = rows.some(
    (r) => r.category_id !== null && r.category_id !== r.original_category_id && ruleMerchantOk(r.merchant),
  )
  const allLongEnough = rows.every(
    (r) => r.category_id === null || !r.merchant.trim() || ruleMerchantOk(r.merchant),
  )
  return changed && allLongEnough
}

export function confirmBody(edit: CardEdit) {
  const offered = offerRule(edit)
  return {
    transactions: included(edit).map((r) => ({
      ...(r.draftId ? { id: r.draftId } : {}),
      amount_idr: Number(r.amount),
      direction: r.direction,
      merchant: r.merchant.trim() || null,
      category_id: r.category_id,
      account_id: r.account_id,
      occurred_at: fromLocalInput(r.occurred_at),
    })),
    save_rule: offered && edit.saveRule,
  }
}

// --- sentences ----------------------------------------------------------------

/** "a BCA email", or "an email from bank@example.com" when no account matched. */
function messageNoun(item: ReviewItem): string {
  const noun = sourceNoun(item.source)
  if (item.account) return withArticle(`${item.account.name} ${noun}`)
  return item.sender ? `${withArticle(noun)} from ${item.sender}` : withArticle(noun)
}

/** "From a BCA email at 10:22" */
export function fromLine(item: ReviewItem): string {
  return `From ${messageNoun(item)} ${atTime(item.received_at)}`
}

const PLURAL: Record<string, string> = {
  email: 'emails',
  SMS: 'SMS messages',
  screenshot: 'screenshots',
  'manual entry': 'manual entries',
}

/** "Same amount from a BCA email and an SMS, 40 s apart" */
export function duplicateSentence(item: ReviewItem): string | null {
  const dup = item.duplicate_of
  if (!dup) return null
  const gap = `${formatGap(dup.seconds_apart)} apart`
  if (dup.source === 'manual') return `Same amount as a manual entry, ${gap}`
  const noun = sourceNoun(item.source)
  if (dup.source === item.source) {
    const who = item.account ? `${item.account.name} ` : ''
    return `Two ${who}${PLURAL[noun]} with the same amount, ${gap}`
  }
  const mine = withArticle(item.account ? `${item.account.name} ${noun}` : noun)
  return `Same amount from ${mine} and ${withArticle(sourceNoun(dup.source))}, ${gap}`
}

/** "Tokopedia, Rp 245.000" for the first draft, plus "and 1 more". */
export function draftSummary(item: ReviewItem): string {
  const first = item.drafts[0]
  if (!first) return item.account?.name ?? item.sender ?? 'Unknown sender'
  const name = first.merchant ?? first.account.name
  const more = item.drafts.length > 1 ? `, and ${item.drafts.length - 1} more` : ''
  return `${name}, ${formatRupiah(first.amount_idr)}${more}`
}

const FAILURE_TEXT: Record<NonNullable<ReviewItem['failure_reason']>, string> = {
  mask_blocked: 'Not sent to the LLM: a number in it could not be masked.',
  retries_exhausted: 'The LLM did not answer after 3 tries.',
  llm_failed: "The LLM's answer could not be used.",
  not_parsed: 'This message has not been read yet.',
}

// --- pieces ---------------------------------------------------------------------

function CardHeader({ title, subtitle, position }: { title: string; subtitle: string; position: string }) {
  return (
    <header className="flex items-start justify-between gap-gutter-sm">
      <div className="flex min-w-0 flex-col gap-0.5">
        <h2 className="font-title text-title-lg text-dark-on-surface">{title}</h2>
        <p className="break-words font-body text-body-md tabular-nums text-dark-on-surface-variant">
          {subtitle}
        </p>
      </div>
      <span className="shrink-0 font-label text-label-md tabular-nums text-dark-on-surface-variant">
        {position}
      </span>
    </header>
  )
}

function RowFields({
  row,
  onChange,
  accounts,
  categories,
  disabled,
}: {
  row: RowEdit
  onChange: (next: RowEdit) => void
  accounts: Account[]
  categories: Category[]
  disabled: boolean
}) {
  const set = <K extends keyof RowEdit>(key: K, value: RowEdit[K]) => onChange({ ...row, [key]: value })
  return (
    <fieldset disabled={disabled} className="flex flex-col gap-gutter-md">
      <div className="flex gap-gutter-sm" role="group" aria-label="Type">
        <Chip pressed={row.direction === 'debit'} onClick={() => set('direction', 'debit')}>
          Expense
        </Chip>
        <Chip pressed={row.direction === 'credit'} onClick={() => set('direction', 'credit')}>
          Income
        </Chip>
      </div>
      <div className="grid grid-cols-2 gap-gutter-md">
        <Field label="Amount">
          <div className="flex min-h-[44px] items-center gap-gutter-xs rounded border border-dark-outline-variant/40 bg-dark-surface-container-low px-gutter-md focus-within:border-dark-primary">
            <span className="font-title text-title-md text-dark-on-surface-variant">Rp</span>
            <input
              inputMode="numeric"
              autoComplete="off"
              value={row.amount ? formatIdr(Number(row.amount)) : ''}
              onChange={(e) => set('amount', e.target.value.replace(/\D/g, '').replace(/^0+/, ''))}
              placeholder="0"
              className="w-full min-w-0 bg-transparent py-gutter-sm font-title text-title-md tabular-nums text-dark-on-surface placeholder:text-dark-outline focus:outline-none"
            />
          </div>
        </Field>
        <Field label="Merchant">
          <input
            value={row.merchant}
            onChange={(e) => set('merchant', e.target.value)}
            maxLength={200}
            autoComplete="off"
            className={INPUT}
          />
        </Field>
        <Field label="Category">
          <select
            value={row.category_id ?? ''}
            onChange={(e) => set('category_id', e.target.value || null)}
            className={INPUT}
          >
            <option value="">No category</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Account">
          <select value={row.account_id} onChange={(e) => set('account_id', e.target.value)} className={INPUT}>
            {row.account_id === '' ? <option value="">Pick one</option> : null}
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Field label="Date and time">
        <input
          type="datetime-local"
          value={row.occurred_at}
          onChange={(e) => set('occurred_at', e.target.value)}
          className={INPUT}
        />
      </Field>
    </fieldset>
  )
}

// --- the open card ----------------------------------------------------------------

export type CardActions = {
  onConfirm: () => void
  onDiscard: () => void
  onKeepOne: () => void
  onKeepBoth: () => void
}

export function OpenCard({
  item,
  position,
  edit,
  onEdit,
  accounts,
  categories,
  busy,
  error,
  actions,
}: {
  item: ReviewItem
  position: string
  edit: CardEdit
  onEdit: (next: CardEdit) => void
  accounts: Account[]
  categories: Category[]
  busy: boolean
  error: string | null
  actions: CardActions
}) {
  if (item.kind === 'possible_duplicate') {
    return (
      <Glass as="div" className="p-gutter-xl">
        <DuplicateBody item={item} position={position} busy={busy} error={error} actions={actions} />
      </Glass>
    )
  }

  const failed = item.kind === 'failed'
  const several = edit.rows.length > 1
  const setRow = (i: number, row: RowEdit) =>
    onEdit({ ...edit, rows: edit.rows.map((r, j) => (j === i ? row : r)) })
  const rule = offerRule(edit)
  const ruleRow = included(edit).filter((r) => r.category_id && r.merchant.trim())
  const ruleCategory = ruleRow.length === 1 ? categories.find((c) => c.id === ruleRow[0].category_id)?.name : null
  const dup = duplicateSentence(item)
  const anyIncluded = included(edit).length > 0

  return (
    <Glass as="div" className="flex flex-col gap-gutter-lg p-gutter-xl">
      <CardHeader
        title={failed ? "Couldn't read this message" : 'Drafted by the LLM'}
        subtitle={fromLine(item)}
        position={position}
      />

      {failed ? (
        <div className="flex flex-col gap-gutter-sm">
          {item.failure_reason ? <Notice>{FAILURE_TEXT[item.failure_reason]}</Notice> : null}
          {item.body ? (
            <>
              <span className="font-body text-body-md text-dark-on-surface-variant">
                Original message, shown only to you and not sent to the LLM
              </span>
              <PlainText text={item.body} />
            </>
          ) : null}
        </div>
      ) : item.llm ? (
        <div className="flex flex-col gap-gutter-sm">
          <div className="flex items-center gap-gutter-xs text-dark-on-surface-variant">
            <Icon name="lock" className="h-5 w-5" />
            <span className="font-body text-body-md">
              What the LLM saw, with {item.llm.masked_count}{' '}
              {item.llm.masked_count === 1 ? 'value' : 'values'} masked
            </span>
          </div>
          <MaskedText text={item.llm.masked_text} />
        </div>
      ) : null}

      {edit.rows.map((row, i) => (
        <div key={row.draftId ?? i} className="flex flex-col gap-gutter-md">
          {several ? (
            <div className="flex items-center justify-between gap-gutter-sm">
              <span className="font-label text-label-md tabular-nums text-dark-on-surface-variant">
                {i + 1} of {edit.rows.length} in this message
              </span>
              <Chip pressed={!row.include} onClick={() => setRow(i, { ...row, include: !row.include })}>
                Leave out
              </Chip>
            </div>
          ) : null}
          {row.include ? (
            <RowFields
              row={row}
              onChange={(next) => setRow(i, next)}
              accounts={accounts}
              categories={categories}
              disabled={busy}
            />
          ) : null}
        </div>
      ))}

      {several && !anyIncluded ? <Notice>To drop all of them, use Discard.</Notice> : null}

      {rule ? (
        <RuleHint
          checked={edit.saveRule}
          onChange={(saveRule) => onEdit({ ...edit, saveRule })}
          merchant={ruleRow.length === 1 ? ruleRow[0].merchant : null}
          category={ruleCategory ?? null}
        />
      ) : null}

      {dup ? (
        <Notice>
          {dup}. Keep one drops this draft and keeps {item.duplicate_of?.transaction.merchant ?? 'the existing row'}.
        </Notice>
      ) : null}

      {error ? <Notice tone="error">{error}</Notice> : null}

      <footer className="grid grid-cols-3 gap-gutter-md">
        <PrimaryButton
          onClick={actions.onConfirm}
          disabled={busy || !editValid(edit)}
          className="col-span-2"
        >
          Confirm
        </PrimaryButton>
        {dup ? (
          <SecondaryButton onClick={actions.onKeepOne} disabled={busy}>
            Keep one
          </SecondaryButton>
        ) : (
          <SecondaryButton onClick={actions.onDiscard} disabled={busy}>
            Discard
          </SecondaryButton>
        )}
      </footer>
    </Glass>
  )
}

/** A possible duplicate: the same card on top or in the list (as in the design). */
export function DuplicateBody({
  item,
  position,
  busy,
  error,
  actions,
}: {
  item: ReviewItem
  position: string
  busy: boolean
  error: string | null
  actions: Pick<CardActions, 'onKeepOne' | 'onKeepBoth'>
}) {
  return (
    <article className="flex flex-col gap-gutter-md">
      <CardHeader title="Possible duplicate" subtitle={draftSummary(item)} position={position} />
      <p className="text-pretty font-body text-body-md text-dark-on-surface-variant">
        {duplicateSentence(item) ?? fromLine(item)}
      </p>
      {error ? <Notice tone="error">{error}</Notice> : null}
      <footer className="grid grid-cols-2 gap-gutter-md">
        <SecondaryButton onClick={actions.onKeepOne} disabled={busy}>
          Keep one
        </SecondaryButton>
        <SecondaryButton onClick={actions.onKeepBoth} disabled={busy}>
          Keep both
        </SecondaryButton>
      </footer>
    </article>
  )
}

/** A closed LLM draft or failed item in the list: one row that opens it. */
export function ClosedRow({
  item,
  position,
  onOpen,
}: {
  item: ReviewItem
  position: string
  onOpen: () => void
}) {
  const label = item.kind === 'failed' ? "Couldn't read" : 'Drafted by the LLM'
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex min-h-[44px] w-full items-center justify-between gap-gutter-md px-gutter-xl py-gutter-lg text-left transition-colors duration-state-change hover:bg-dark-surface-container-high/40 active:bg-dark-surface-container-high/60"
    >
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="font-title text-title-md tabular-nums text-dark-on-surface">{draftSummary(item)}</span>
        <span className="break-words font-body text-body-md text-dark-on-surface-variant">
          {label} from {messageNoun(item)} {atTime(item.received_at)}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-gutter-xs text-dark-on-surface-variant">
        <span className="font-label text-label-md tabular-nums">{position}</span>
        <Icon name="chevron" className="h-5 w-5" />
      </div>
    </button>
  )
}
