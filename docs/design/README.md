# Design: Rupiah Minimal (dark)

The approved look is the Stitch export in `stitch/`. Build the frontend to match it.

| File | What it is |
| --- | --- |
| `stitch/home.html` | Home dashboard (route `/`) |
| `stitch/activity.html` | Transactions list with search and filters (route `/transactions`) |
| `stitch/review.html` | Review queue with the masked LLM text (route `/review`) |
| `stitch/add_transaction.html` | Add transaction, Expense or Income (route `/add`) |
| `stitch/insights.html` | Insights, P2 only (route `/insights`) |
| `design-system.md` | Rupiah Minimal rules: colours, type scale, spacing, glass surfaces |
| `tailwind-theme.js` | The Tailwind theme from the Stitch export, as a module to spread into `frontend/tailwind.config.js` |
| `tokens.css` | The same colours and fonts as CSS variables, plus the component classes used in the canvas mock (glass, chips, buttons, tab bar) |

The Stitch files load Tailwind and fonts from CDNs and are reference only: open them in a browser to see each screen, then rebuild them as React components with the local Tailwind setup.

Interactive mock-up of all five screens (clickable): https://claude.ai/artifact/6mJ1ZgirgjDXeyQr1VJBar

## Rules to keep

- Dark mode only: `class="dark"` on `<html>`. Ignore the `light-*` colours unless a light theme is added later.
- Fonts: Mulish for numbers and titles, Instrument Sans for body text, Source Code Pro only for the masked LLM text.
- Money: `Rp` prefix, dot thousands separator, no decimals (`Rp 4.312.500`), tabular numbers.
- Primary (periwinkle `#B7C4FF`) marks the main action and the current tab; tertiary (apricot `#FFB873`) marks things that need attention (review count, near-limit budget, forecast overspend). Never red for debits.
- One filled gradient button per screen.
- Floating pill tab bar: Home, Activity, Add, Review, Insights.
- Every interactive element has a visible `:focus-visible` outline and a pressed state; touch targets at least 44px.

## Behaviour decided during design

- Transactions search filters the list as you type (merchant, category, account, source).
- Review: Confirm saves the draft with your edits; Discard drops it; a possible duplicate offers Keep one or Keep both.
- Insights: Useful and Dismiss only toggle a pressed state and store feedback; no "sent" message.
- The masked text block in Review shows exactly what the LLM received, placeholders highlighted.
