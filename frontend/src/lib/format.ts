// Money is whole rupiah. Shown with dot thousands separators and no decimals.

const groups = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 })

/** 4312500 -> "4.312.500" */
export function formatIdr(amount: number): string {
  return groups.format(amount)
}

/** 4312500 -> "Rp 4.312.500" */
export function formatRupiah(amount: number): string {
  return `Rp ${formatIdr(amount)}`
}

const monthTitle = new Intl.DateTimeFormat('en-GB', {
  month: 'long',
  year: 'numeric',
  timeZone: 'Asia/Jakarta',
})

/** "December 2026", in Jakarta time. */
export function formatMonthTitle(date: Date = new Date()): string {
  return monthTitle.format(date)
}
