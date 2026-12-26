# Design

## Surface

Public website + API console at `/` (`app/static/site.html`), with `/explorer` kept as the Field Atlas tool.

## Visual world

Editorial finance meets a night data desk: deep ink-green ground, warm paper text, marigold as the single action/highlight ink, mint for live/positive states and vermilion for negative/errors.

## Tokens

- Ground: `#06100d` (body, subtle 32px ruled-paper grid), `#040b09` (terminal/well)
- Panels: `#0b1a15`, `#10241d`, `#153027`
- Ink: `#f2eedf`, soft `#d5d8c9`, muted `#a3b3a8`, faint `#74877b`
- Accent: marigold `#ffb43a` (primary action, keys, links), ink on accent `#1c1303`
- State: mint `#64e4b0`, vermilion `#ff6040`, blue `#8cbfff`
- Rules: `rgba(242, 238, 223, .12)` / `.24`
- Radii: 14px panel, 8px controls, mono chips 5px

## Type

- Display: Iowan Old Style / Palatino / Georgia serif stack, 600 weight, tight tracking, max ~6rem
- UI/body: Avenir Next / Segoe UI / system sans
- Data, labels, code, controls: system mono with tabular numerals

## Composition & motion

- Hero is two unequal columns: editorial thesis + facts on the left, interactive Key Forge panel on the right.
- Live NEPSE index tape runs edge-to-edge below the hero.
- Sections alternate density: type ledger, split playground, coverage ledger rows, three-step quickstart.
- One signature interaction: type selection in the ledger drives the Key Forge; forged key auto-attaches to the live playground.
- Motion is lightweight: 160–180ms color/border transitions, toast, smooth anchor scroll; reduced-motion respected.

## Components

- `.btn` / `.btn-primary` / `.btn-ghost`; 44–50px min height; solid accent primary
- `.forge` with mono method tag, preset select, scope/rate/expiry ledger, generated key field, curl/env snippets
- `.type-row` interactive preset ledger rows; active row uses `aria-pressed`
- `.play-panel` paired request/response terminal with status dot and live JSON

## States

Hover, active, focus-visible marigold ring, disabled/loading buttons, inline error alert, empty playground state, live/offline API status, positive/negative index tape.
