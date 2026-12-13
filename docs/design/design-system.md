---
name: "Rupiah Minimal"
description: "A calm, minimalistic dark-mode fintech design system with tonal surface layering, subtle gradients, and crisp tabular typography for personal expense tracking."
---

## Overview

Rupiah Minimal is a personal finance and expense-tracking design system built for clarity, quiet confidence, and effortless daily scanning. Designed around Indonesian Rupiah (`Rp`) cashflow—spanning manual entries, automated bank/e-wallet feeds, and LLM-drafted email/SMS transactions—it strips away heavy card borders and visual clutter in favor of generous whitespace, tonal depth, and subtle directional gradients.

The aesthetic pairs a **Minimalism** foundation with **Liquid Glass** translucency, **Tonal Layering**, and **Subtle Gradients**: deep obsidian-slate surfaces (`#12131A`) with soft ambient light washes sit beneath frosted, refractive glass containers (`backdrop-blur-xl`), crisp specular top-edge highlights, and periwinkle-mist (`#B7C4FF`) and warm amber (`#FFB873`) accents.

## Colors

The palette preserves the dark-mode polarity of the app while providing full light-mode contrast compliance. Deep neutral-obsidian surfaces prevent halation on OLED screens, while soft periwinkle-blue (`primary`) and warm amber (`tertiary`) serve as functional signals rather than decoration.

- **Primary (`#B7C4FF` in dark):** Used for active navigation states, primary CTAs, progress bar endpoints, and chart lines.
- **Tertiary (`#FFB873` in dark):** Reserved strictly for budget warnings (90%+ spent or forecasted over-budget) and pending review counts.
- **Surfaces:** Step outward from `surface` (`#12131A`) through `surface-container-low` (`#1A1B22`) and `surface-container` (`#1E1F26`) to `surface-container-high` (`#282A31`), enhanced with subtle 135-degree or top-to-bottom gradients.

```yaml
colors:
  light:
    primary: "#3253C1"
    on-primary: "#FFFFFF"
    primary-container: "#4E6CDC"
    on-primary-container: "#FFFBFF"
    secondary: "#525C88"
    on-secondary: "#FFFFFF"
    secondary-container: "#C2CDFF"
    on-secondary-container: "#4B5681"
    tertiary: "#884E00"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#AB6300"
    on-tertiary-container: "#FFFBFF"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#FBF8FF"
    on-background: "#1A1B22"
    surface: "#FBF8FF"
    surface-dim: "#DAD9E3"
    surface-bright: "#FBF8FF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F4F2FC"
    surface-container: "#EEEDF7"
    surface-container-high: "#E8E7F1"
    surface-container-highest: "#E2E1EB"
    on-surface: "#1A1B22"
    surface-variant: "#E1E1F2"
    on-surface-variant: "#444653"
    outline: "#747685"
    outline-variant: "#C4C5D5"
    inverse-surface: "#2F3037"
    inverse-on-surface: "#F1F0FA"
    inverse-primary: "#B7C4FF"
    shadow: "#000000"
    scrim: "#000000"
  dark:
    primary: "#B7C4FF"
    on-primary: "#002682"
    primary-container: "#6C89FA"
    on-primary-container: "#00134C"
    secondary: "#BAC4F6"
    on-secondary: "#232E56"
    secondary-container: "#3D4771"
    on-secondary-container: "#ACB6E7"
    tertiary: "#FFB873"
    on-tertiary: "#4B2800"
    tertiary-container: "#D07D17"
    on-tertiary-container: "#291400"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#12131A"
    on-background: "#E2E1EB"
    surface: "#12131A"
    surface-dim: "#12131A"
    surface-bright: "#383940"
    surface-container-lowest: "#0D0E14"
    surface-container-low: "#1A1B22"
    surface-container: "#1E1F26"
    surface-container-high: "#282A31"
    surface-container-highest: "#33343C"
    on-surface: "#E2E1EB"
    surface-variant: "#444653"
    on-surface-variant: "#C4C5D5"
    outline: "#8E909F"
    outline-variant: "#444653"
    inverse-surface: "#E2E1EB"
    inverse-on-surface: "#2F3037"
    inverse-primary: "#3555C4"
    shadow: "#000000"
    scrim: "#000000"
```

## Typography

**Mulish** brings geometric clarity and calm authority to hero numbers and screen titles, while **Instrument Sans** handles functional UI copy, transaction rows, and form labels with crisp legibility at small mobile sizes. **Source Code Pro** is reserved for masked LLM email/SMS raw snippets and reference tokens. All currency amounts, percentages, and dates use `tabular-nums` so columns align cleanly.

```yaml
typography:
  display-lg:
    fontFamily: "Mulish"
    fontSize: 40px
    fontWeight: 700
    lineHeight: 48px
    letterSpacing: -0.75px
  display-lg-mobile:
    fontFamily: "Mulish"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 38px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Mulish"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.35px
  headline-md:
    fontFamily: "Mulish"
    fontSize: 22px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.2px
  title-lg:
    fontFamily: "Instrument Sans"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.1px
  title-md:
    fontFamily: "Instrument Sans"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Instrument Sans"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  body-md:
    fontFamily: "Instrument Sans"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Instrument Sans"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.25px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

Mobile-first single-column fluid grid (`390px` viewport) with generous `20px` horizontal page margins and `20px`–`24px` vertical section gaps so every screen breathes. Built on a strict `4px`/`8px` spacing scale. Related rows inside a section share a unified tonal surface with delicate hairline dividers rather than individual boxed cards.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 24px
  section: 28px
  page-margin: 20px
```

## Elevation & Depth

Hierarchy relies on **Liquid Glass translucency**, **tonal surface shifts**, and **subtle directional gradients**. Cards and the floating capsule bottom navigation use frosted backdrop blur (`backdrop-blur-xl backdrop-saturate-150`), semi-translucent container fills, hairline translucent borders (`border-dark-on-surface/15`), and a delicate `1px` specular top-edge inner highlight (`inset 0 1px 0`) over soft ambient background washes. Progress bars and primary CTAs use smooth linear gradients (`from-dark-primary-container to-dark-primary`) with a subtle glass sheen.

## Shapes

Soft, approachable geometry balances the technical precision of financial figures. Cards and grouped list containers use `16px` (`md`) or `20px` (`lg`) corners; interactive pills, filter chips, and primary action buttons use `9999px` (`full`) for effortless thumb targeting; raw snippet blocks use `12px` (`DEFAULT`).

```yaml
rounded:
  sm: 6px
  DEFAULT: 12px
  md: 16px
  lg: 20px
  xl: 28px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp, quiet, and purposeful. Tap states and filter transitions respond within `120ms` so the interface feels immediate, while modal sheets and review cards enter with a gentle deceleration curve. Nothing loops or pulses.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 160ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Calm, transparent, and matter-of-fact. Explains what the system did (e.g., masked values before LLM parsing, auto-categorization rules) without jargon or hype.
- **Capitalisation:** Sentence case for headings, labels, and buttons (`Spent this month`, `Save transaction`, `Export CSV`).
- **Numbers & Currency:** Indonesian Rupiah formatted with `Rp` prefix and dot thousand separators (`Rp 4.312.500`, `−Rp 68.000`), always rendered with `tabular-nums`.
- **Actions:** Clear verb-led or outcome-led labels (`Confirm`, `Discard`, `Keep one`, `Keep both`, `Save transaction`, `Export CSV`).

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
