# Design

## Surface

Public website + API console at `/` (`app/static/site.html`), with `/explorer` kept as the Field Atlas tool.

## Visual world

Market ledger meets a bold print poster: cool mineral-paper ground with a fine dot grid, black ink rules, vermilion red headlines and actions, acid-lime highlights on dark panels, and a black ticker tape. Self-hosted Bricolage Grotesque (display/UI) + Azeret Mono (labels, data, code).

## Tokens

- Paper: `#e9f0e5` (body), `#dfe8db`, `#d2dfcd`, raised `#f6faf2`
- Ink: `#0e130f`, dark code/well `#0b100c`, soft `#1b231d`
- Text: muted `#4e5c53`, faint `#5e6b62`; on dark: paper `#e9f0e5`, secondary `#b8bead`
- Accent: vermilion `#c92b12`, bright on dark `#ff6b4a`
- Highlight: acid lime `#d8ff3e`
- Rules: `rgba(14, 19, 15, .18)` / `.55`; dark rules `rgba(242, 240, 230, .2)`
- Radii: 2–3px (sharp ledger cuts), no soft shadows

## Type

- Display: Bricolage Grotesque variable, 700–800, -0.04em tracking, clamp up to 6rem
- UI/body: Bricolage Grotesque 400–600
- Data/labels/code: Azeret Mono
- Fonts are self-hosted in `app/static/fonts/` and served from `/static/fonts/`.

## Composition & motion

- Hero: oversized editorial headline + facts strip left; Key Forge form panel right, black header bar.
- Full-bleed black live tape below hero.
- Key-type ledger rows (active row lime with ink bar) beside a dark ink detail panel.
- Split playground: paper request panel + black response terminal.
- Coverage ledger with giant vermilion counts, alternating lime/ink chips.
- Motion: fast 150–180ms text/background/solid state swaps; toast; smooth anchor scroll; reduced-motion respected.

## Components & states

Buttons are square-cornered, black outline; primary is solid vermilion or lime on dark. Inputs are paper white with 1.5px ink borders and a red focus ring. Status is a bordered rectangular mono tag, not a pill. Hover, active, focus-visible, disabled/loading, inline error, empty response, online/offline status and positive/negative tape states are all styled.
