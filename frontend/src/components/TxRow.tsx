// One row of a transaction list: a transaction, or a linked transfer pair shown as one row.
// Tapping it opens the edit screen (a transfer opens its debit side).

import { Link } from 'react-router'

import { formatRupiah, formatSigned, initials, SOURCE_LABEL, timeOrDay } from '../lib/format'
import type { ListItem } from '../lib/types'
import { Avatar, Badge } from './ui'

const ROW =
  'flex min-h-[64px] items-center justify-between gap-gutter-md px-gutter-lg py-gutter-lg ' +
  'transition-colors duration-state-change hover:bg-dark-on-surface/5 active:bg-dark-on-surface/10'

/** detail='account' (Activity): source badge, account on the right. detail='when' (Home):
 * no badge, "GoPay, 12:41" on the right. */
export function TxRow({ item, detail }: { item: ListItem; detail: 'account' | 'when' }) {
  if (item.kind === 'transfer') {
    return (
      <Link to={`/transactions/${item.debit_id}`} className={ROW}>
        <div className="flex min-w-0 items-center gap-gutter-md">
          <Avatar text="TF" muted />
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="truncate font-title text-title-md text-dark-on-surface">
              {item.from_account.name} to {item.to_account.name}
            </span>
            <div className="flex items-center gap-gutter-sm">
              <span className="font-body text-body-md text-dark-on-surface-variant">Not counted</span>
              <Badge>Transfer</Badge>
            </div>
          </div>
        </div>
        <div className="flex shrink-0 flex-col items-end">
          <span className="font-title text-title-md tabular-nums text-dark-on-surface-variant">
            {formatRupiah(item.amount_idr)}
          </span>
          <span className="font-body text-body-md text-dark-on-surface-variant">Own accounts</span>
        </div>
      </Link>
    )
  }
  return (
    <Link to={`/transactions/${item.id}`} className={ROW}>
      <div className="flex min-w-0 items-center gap-gutter-md">
        <Avatar text={initials(item.merchant)} />
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate font-title text-title-md text-dark-on-surface">
            {item.merchant ?? 'No merchant'}
          </span>
          <div className="flex items-center gap-gutter-sm">
            <span className="truncate font-body text-body-md text-dark-on-surface-variant">
              {item.category?.name ?? 'Uncategorized'}
            </span>
            {detail === 'account' ? (
              <Badge primary={item.source === 'llm'}>{SOURCE_LABEL[item.source]}</Badge>
            ) : null}
          </div>
        </div>
      </div>
      <div className="flex shrink-0 flex-col items-end">
        <span className="font-title text-title-md tabular-nums text-dark-on-surface">
          {formatSigned(item.amount_idr, item.direction)}
        </span>
        <span className="font-body text-body-md tabular-nums text-dark-on-surface-variant">
          {detail === 'when' ? `${item.account.name}, ${timeOrDay(item.occurred_at)}` : item.account.name}
        </span>
      </div>
    </Link>
  )
}
