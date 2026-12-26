# Design

## Surface

Public website + API console at `/` (`app/static/site.html`). Field Atlas explorer stays at `/explorer`.

## Visual world

Quiet institutional fintech: porcelain mineral-paper ground, deep pine ink, a dark pine Key Forge panel, brass accent for links/emphasis and muted green/red for market states. Editorial Instrument Serif headlines with italic emphasis, Geist UI and Geist Mono code. Calm whitespace, hairline dividers, restrained radii (9–16px), soft elevation only on the forge and code blocks. No bright neon, no sticker-like borders, no emoji.

## Tokens

- Ground: `#f4f5f1`, gradient to `#f7f8f5` at top, surface `#fdfdfa`, surface-2 `#f0f2ed`
- Ink: `#10231b`, soft `#22372c`, muted `#5d6b63`, faint `#738078`
- Line: `#d9dfd8`, strong `#bac6bd`
- Pine: `#123a2b`, deep `#0b241a`, soft `#e6eee8`
- Accent brass: `#a96428`, bright on dark `#d8aa6d`
- States: green `#1b7a50`, red `#b23a2a`
- Radius: inputs/buttons 9–10px, panels 16–20px; shadow `0 1px 2px`, `0 24px 60px -24px`

## Type

- Display: Instrument Serif 400 (+ italic accent), tracking ≥ -0.02em, clamp max 5.85rem
- UI/body: Geist 300–600
- Code/data: Geist Mono
- Fonts self-hosted in `app/static/fonts/`, served from `/static/fonts/`.

## Composition & motion

- Hero: left editorial headline/description/actions/facts; right elevated dark pine Key Forge card.
- Light live tape strip aligned to wrap.
- Access ledger rows + surface detail panel; Playground split paper request + dark pine response terminal.
- Coverage as three editorial ledger rows with deep pine counts; uniform query chips.
- Quickstart two-column steps + dark code window.
- Motion: 150–180ms background/border/color transitions, button press offset, toast, anchor scroll; reduced-motion respected.

## Components & states

- Primary button: solid pine with warm off-white text; secondary: surface with hairline border; ghost text link.
- Dark form controls inside forge with brass focus rings; light controls elsewhere.
- Status uses dot + text (no loud pills); readable focus-visible outlines; inline error, disabled/loading, empty response, key result state.
