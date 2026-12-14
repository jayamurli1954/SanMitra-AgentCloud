# Phase 3F.3 — Responsive, Accessibility and Screenshot Evidence (`FE-P03`)

## 1. Responsive Viewport Sweep (Verified Live in Browser)
| Width | Screenshot | Verification Result |
|---|---|---|
| **`1440×900`** | `screenshots_3f3/02_dashboard_1440.png` | **PASS** — Full sidebar, KPI grid, readable tables & SVGs |
| **`1024×768`** | `screenshots_3f3/06_responsive_1024.png` | **PASS** — `body` width `1008.67px`, sidebar visible |
| **`768×1024`** | `screenshots_3f3/07_responsive_768.png` | **PASS** — `body` width `752.67px`, clean two-to-one stacking |
| **`360×800`** | `screenshots_3f3/08_responsive_360.png` | **PASS** — Mobile `Menu` button visible, `html`/`body`/`header`/`main` widths `344.67px <= 360px`, **zero horizontal overflow** |

## 2. Production Auth Lockout & Workflow Screenshots
- `screenshots_3f3/01_prod_auth_lockout_1440.png` — Default production build without `#jwt-input`.
- `screenshots_3f3/03_payables_aged_creditors_1440.png` — Aged payables (>1y & >3y) & overdue table.
- `screenshots_3f3/04_business_brief_ri_mvp_01_1440.png` — 12-section Business Brief, missing GST `"Not provided"`.
- `screenshots_3f3/05_pending_entitlement_banner_1440.png` — `"Activation pending"` banner, no `"Access revoked"`.

## 3. Accessibility Notes
- Semantic landmarks, `aria-current="page"`, `role="alert"` / `role="status"`, visible `:focus-visible` outlines, WCAG AA contrast-adjusted palette, SVG charts paired with HTML table fallbacks.
- Full assistive-technology screen-reader audit remains recommended prior to commercial launch.


---

## Final `BA-F06` Mobile Menu, Accessibility & Contrast Addendum

- **Keyboard Focus (`1440×900`):** Pressing `Tab` x3 focused `Risk Indicators` (`.nav-item`) with visible `2px solid #2f6e5f` focus outline (`15_keyboard_focus_ring_1440.png`).
- **Computed WCAG 2.1 Contrast Ratios (from live CSS custom properties):**
  - Body text (`#173247`) on canvas (`#f4f7f7`): **`12.31:1`** (AA/AAA Pass)
  - Main heading (`#102b3f`) on white card (`#ffffff`): **`14.59:1`** (AA/AAA Pass)
  - Primary button text (`#ffffff`) on teal (`#2f6e5f`): **`5.97:1`** (AA Pass)
  - Muted text (`#4b5e68`) on white card: **`6.77:1`** (AA Pass)
  - Caption text (`#63757e`) on white card: **`4.80:1`** (AA Pass ≥ `4.5:1`)
- **Mobile Menu (`360×800`):** Opens/closes drawer and navigates to `Receivables` (`14_mobile_menu_open_360.png`).
- **New Findings Logged:** `BA-GAP-02` (mobile `Menu` button omits `aria-expanded`); `BA-GAP-03` (`#/receivables` expands `html`/`body`/`main` to `670px` on `360×800` viewport).
- **Updated Screenshots:** Total `16` PNGs archived (`01`–`16`) in `screenshots_3f3/`.
