// Shapes of the backend's answers (docs/api.md). Money is whole rupiah, always > 0.

export type Direction = 'debit' | 'credit'
export type Source = 'regex' | 'llm' | 'manual'

export type AccountRef = { id: string; name: string; type: string }
export type CategoryRef = { id: string; name: string }

export type Account = AccountRef & { sender_match: string | null; created_at: string }
export type Category = CategoryRef & { parent_id: string | null; created_at: string }

export type Transaction = {
  id: string
  amount_idr: number
  direction: Direction
  merchant: string | null
  occurred_at: string
  account: AccountRef
  category: CategoryRef | null
  status: 'confirmed' | 'review'
  source: Source
  is_transfer: boolean
  transfer_peer_id: string | null
  transfer_fee_for_id: string | null
  note: string | null
  raw_message_id: string | null
  created_at: string
  updated_at: string
}

export type TransactionDetail = Transaction & {
  transfer_peer: Transaction | null
  fee: Transaction | null
}

export type TransferItem = {
  kind: 'transfer'
  id: string
  debit_id: string
  credit_id: string
  from_account: AccountRef
  to_account: AccountRef
  amount_idr: number
  fee_idr: number
  occurred_at: string
}

export type ListItem = (Transaction & { kind: 'transaction' }) | TransferItem

export type DayTotal = { date: string; spent_idr: number; income_idr: number }

export type TransactionPage = {
  items: ListItem[]
  day_totals: DayTotal[]
  next_cursor: string | null
}

export type ReviewCounts = {
  total: number
  llm_drafts: number
  possible_duplicates: number
  failed: number
}

export type CategorySpend = {
  category: CategoryRef | null
  spent_idr: number
  budget_idr: number | null
  used_pct: number | null
  near_limit: boolean
}

export type Dashboard = {
  month: string
  days_in_month: number
  days_left: number
  spent_idr: number
  income_idr: number
  budget_total_idr: number
  budget_used_pct: number | null
  review: ReviewCounts
  by_category: CategorySpend[]
  by_account: { account: AccountRef; out_idr: number; in_idr: number }[]
  daily: { date: string; spent_idr: number }[]
  recent: ListItem[]
}

export type RuleSaved = { id: string; pattern: string; category: CategoryRef } | null

export type Suggestion = {
  merchant: string
  rule: { id: string; pattern: string } | null
  category: CategoryRef | null
}

export type MessageSource = 'email' | 'sms' | 'screenshot' | 'manual'

export type ReviewDraft = {
  id: string
  amount_idr: number
  direction: Direction
  merchant: string | null
  category: CategoryRef | null
  account: AccountRef
  occurred_at: string
  status: 'review'
  source: Source
}

export type ReviewItem = {
  id: string
  kind: 'llm_draft' | 'possible_duplicate' | 'failed'
  source: MessageSource
  sender: string | null
  account: AccountRef | null
  received_at: string
  drafts: ReviewDraft[]
  llm: {
    provider: string
    model: string
    mask_check: string
    masked_text: string
    masked_count: number
  } | null
  duplicate_of: {
    transaction: { id: string; amount_idr: number; merchant: string | null; occurred_at: string }
    source: MessageSource
    same_sender: boolean
    seconds_apart: number
  } | null
  body: string | null
  failure_reason: 'mask_blocked' | 'retries_exhausted' | 'llm_failed' | 'not_parsed' | null
}

export type ReviewPage = { counts: ReviewCounts; items: ReviewItem[] }
