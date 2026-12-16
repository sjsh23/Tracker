// The "Next time, X is filed under Y automatically." checkbox, shared by Add, Edit and
// Review. Ticking it sends save_rule: true, which saves a merchant rule.

/**
 * Rules match as case-insensitive substrings of the merchant, so a short pattern catches
 * far too much ("ok" would file Tokopedia). Below this length no rule is offered.
 */
export const RULE_MIN_LENGTH = 4

export function ruleMerchantOk(merchant: string): boolean {
  return merchant.trim().length >= RULE_MIN_LENGTH
}

export function RuleHint({
  checked,
  onChange,
  merchant,
  category,
}: {
  checked: boolean
  onChange: (checked: boolean) => void
  /** Null for the review card that confirms several rows at once. */
  merchant: string | null
  category: string | null
}) {
  return (
    <label className="flex min-h-[44px] items-start gap-gutter-md font-body text-body-md text-dark-on-surface-variant">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 h-5 w-5 shrink-0 accent-dark-primary"
      />
      <span>
        {merchant && category
          ? `Next time, ${merchant.trim()} is filed under ${category} automatically.`
          : 'Next time, these merchants are filed under their categories automatically.'}
      </span>
    </label>
  )
}
