# ChurnBrief UI Design System (`DESIGN-UI.md`)

ChurnBrief uses an analytical **Operate** interface built for clarity, fast numerical scanning, accessible contrast, and strict statistical honesty. Every design choice serves retention analysts and managers reviewing model outputs without visual noise.

## 1. Visual Direction & Color Tokens

ChurnBrief uses a crisp light-first daylight palette suited to sustained financial and analytical table reading. Contrast meets WCAG AA (4.5:1 body text, 3:1 large text and interactive borders).

| Token | Value | Role |
|---|---|---|
| `--bg-canvas` | `#f8fafc` | Page ground behind cards and tables |
| `--bg-surface` | `#ffffff` | Primary card, table, and chart surface |
| `--bg-chrome` | `#f1f5f9` | Sidebar, table headers, muted summary panels |
| `--bg-hover` | `#eef2f7` | Interactive row and nav hover fill |
| `--border-subtle` | `#e2e8f0` | Hairline dividers and table gridlines |
| `--border-strong` | `#cbd5e1` | Card borders, inputs, and secondary buttons |
| `--ink-primary` | `#0f172a` | Headings, primary metrics, customer IDs |
| `--ink-secondary` | `#334155` | Table body text, chart axis labels |
| `--ink-muted` | `#475569` | Secondary labels, disclaimers, footnotes (high contrast >= 7:1 on white) |
| `--accent-primary` | `#1e40af` | Primary buttons, active navigation state, focus rings, calibration curve |
| `--accent-primary-hover` | `#1e3a8a` | Primary button hover state |
| `--accent-soft` | `#eff6ff` | Active nav background and selected filter fill |

**Explicit non-goals:** No gradient text, no glassmorphism, no purple-to-blue decorative gradients, no nested cards, and no decorative glow shadows. Elevation is declared once via `1px solid var(--border-strong)` (`--border-subtle` for internal dividers).

## 2. Fixed Risk Tier Semantic System

Risk tier is **always computed on read by the API** and rendered with both its fixed semantic color token and explicit visible text (`High`, `Medium`, `Low`). Color is never the sole indicator.

| Tier | Text | Fill | Border | Visible Label |
|---|---|---|---|---|
| `high` | `#991b1b` | `#fef2f2` | `#fca5a5` | `High` |
| `medium` | `#92400e` | `#fffbeb` | `#fcd34d` | `Medium` |
| `low` | `#166534` | `#f0fdf4` | `#86efac` | `Low` |

## 3. Typography & Tabular Numerals

- **Font families (offline-safe, zero external network font requests):**
  - UI Sans: `system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`
  - Monospace (customer IDs, model SHA-256 prefixes, log-odds): `ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace`
- **Scale (fixed `rem` steps, no fluid clamp headings):**
  - Page title (`h1`): `1.5rem` (`24px`), weight `600`, tracking `-0.02em`, line-height `1.25`
  - Section title (`h2`): `1.0625rem` (`17px`), weight `600`, tracking `-0.015em`
  - KPI figure: `1.625rem` (`26px`), weight `600`, `tabular-nums`, tracking `-0.02em`
  - Card/Table body: `0.875rem` (`14px`), line-height `1.5`
  - Helper/Meta caption: `0.75rem` (`12px`), line-height `1.45`
- **Numeric alignment:** All probabilities, percentages, currency values (`Annualized revenue exposure`), customer counts, and SHAP log-odds contributions use `font-variant-numeric: tabular-nums` and right-alignment inside data table columns.
- **Line length:** Prose blocks (limitations, model notes, empty states) are capped at `65ch–75ch`.

## 4. Spacing, Radii, Focus & Motion

- **Layout geometry:** `8px` spacing rhythm (`16px` compact card padding, `24px` section gap). Cards use `10px` radius; form controls and buttons use `6px` radius; tier and evidence pills use `9999px` (`px-2 py-0.5`).
- **Focus rings & browser chrome:** All interactive controls render a crisp `:focus-visible` outline (`2px solid #1e40af`, `outline-offset: 2px`). Selection highlights use `#dbeafe` with `#0f172a` ink.
- **Motion:** Functional `150ms` transitions for hover, drawer, and focus states only. `@media (prefers-reduced-motion: reduce)` zeroes all transitions and animations. No page-load staggered reveal animations.
- **Icons:** Inline uniform `1.5px`-stroke vector SVGs (`aria-hidden="true"` when paired with visible labels). No emoji or inconsistent unicode glyphs in navigation or status controls.

## 5. Chart Palette & Honest Explanations

- **Histogram & contract exposure:** `#1e40af` (primary cobalt) and `#334155` (slate), with threshold reference lines (`0.25` Medium, `0.50` High) labeled cleanly.
- **Calibration curve:** Solid `#1e40af` line for observed bin churn rate vs. predicted probability, plotted against a dashed `#64748b` `y = x` ideal calibration diagonal, plus bin counts in tooltips.
- **SHAP horizontal bars (`Customer` & `Model`):**
  - Positive SHAP (raw log-odds contribution pushing predicted churn risk **up**): `#b91c1c`
  - Negative SHAP (raw log-odds contribution pushing predicted churn risk **down**): `#0f766e`
  - Global importance (`mean(|SHAP|)`): `#1e40af`
  - Labels read `"Pushes risk up"` / `"Pushes risk down"` alongside `"log-odds contribution"`, **never** `"percentage points"`.

## 6. Evidence Labels & Disclaimers (`apps/web/src/lib/labels.ts`)

Every evidence tag, exposure footnote, and limitation comes from `apps/web/src/lib/labels.ts`:

- Model outputs, probabilities, risk counts, and SHAP: **Predicted**
- Revenue exposure card & chart: **Annualized revenue exposure** (`P(churn) * MonthlyCharges * 12`) — explicitly distinguished from profit or causal loss
- Assumed scenario parameters (M2/M3 controls): **Assumed, not measured** and **Calculated scenario**
- Multi-batch lookup on customer profile: **Appearances across uploaded batches** (never "timeline" or "behavior history")
- Model page limitations: static 7,043-customer snapshot, no timestamps/temporal split, calibrated probability disclaimer, and non-causal SHAP explanation note.

## 7. Responsive Desktop & Mobile Rules

- **Desktop (`>= 1024px`):** Fixed `240px` left navigation rail (`Dashboard`, `Customers`, `Batches`, `Campaigns`, `Model Info`) paired with a sticky `56px` utility bar showing active role badge (`analyst` / `manager`), user email, API readiness pill, and `Sign out` action. KPIs sit in a `4`-column grid; primary charts sit in `12`-column asymmetric splits (`7 + 5` or `6 + 6`).
- **Tablet & Mobile (`< 1024px`, tested at `390x844`):** Sidebar collapses behind an explicit `Menu` button in the top bar (no clipped sidebar), KPI grids stack cleanly to `1` or `2` columns, filter controls wrap cleanly with `44px`-tall touch targets, and data tables sit inside `overflow-x-auto` containers so the document never suffers horizontal page overflow.

## 8. Required Component States

Every data-driven panel handles four distinct states without raw JSON stack traces:

1. **Loading:** Structural neutral skeleton blocks preserving panel height.
2. **Empty:** Explanatory message and concrete next action (e.g., running `load-demo` or clearing active search filters).
3. **API Error / Unauthenticated:** `401` redirects immediately to `/login` preserving intent; `4xx/5xx` renders the sanitized `error.message` from the API envelope with a retry trigger.
4. **Unavailable / Model Mismatch:** `503` readiness or `MODEL_VERSION_MISMATCH` shows an inline operational warning banner identifying the required vs. loaded model version.
