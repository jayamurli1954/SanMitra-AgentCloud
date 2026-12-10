# Solo Founder Strategy — Revised for a Live SaaS Portfolio

## SanMitra Technologies — One-Person Execution Across Five Shipped Products

> **Supersedes** the earlier version of this document, which wrongly assumed the SaaS products were API-only and that SSDV was the only shippable product. All five products have live frontends, public pricing, registration/login, and Razorpay billing. The constraint is **attention and support load**, not missing UI.

---

## 1. What You Actually Have

| Asset | State | Evidence |
|---|---|---|
| **MitraBooks ERP** | Live SaaS, PWA, pricing from free to ₹2,999/mo | `frontend/mitrabooks-erp/`, live site, `app/core/billing/` |
| **LegalMitra** | Live workspace, free/₹399/₹899 tiers | `frontend/legalmitra/`, `D:\website\LegalMitra\frontend`, live site |
| **GruhaMitra** | Live society portal, web + desktop + Android | `frontend/gruhamitra/`, `D:\website\GruhaMitra\{web,desktop,android}` |
| **MandirMitra** | Live temple portal, public payment pages | `frontend/mandir-public/`, `frontend/src`, live portal link |
| **OfficeMitra** | Web shell + standalone desktop vault + SSDV Streamlit | `frontend/officemitra/`, `SSDV/src/ssdv/officemitra/app.py` |
| **Virtual CFO / Morning Brief** | Embedded in MitraBooks/OfficeMitra | `financial_health.py`, `cash_flow_forecast.py`, `morning_brief.py` |
| **SSDV** | Standalone CA forensic toolkit | `D:\SSDV\` |
| **Platform** | Multi-tenant backend, Razorpay billing, i18n, PWA | 596 backend tests, 65 SSDV tests, 15 CI workflows |

**This is not a pre-product company.** It is a shipped multi-product SaaS business with a solo operator. The strategy problem is focus and leverage, not capability.

---

## 2. The Real Solo Constraint

You can build. The audit confirms that. What you cannot do is simultaneously:

- acquire customers for five products,
- onboard and support all of them,
- keep five frontends and backends healthy,
- and build AgentCloud.

So the operating model is:

> **One product as the revenue beachhead. The other products become upsells or dormant assets. AgentCloud accretes only from the beachhead's paying usage.**

### The three taxes to manage

| Tax | Symptom | Control |
|---|---|---|
| **Attention** | Five products, no deep progress on any | Freeze four; one beachhead per quarter |
| **Support** | WhatsApp questions, onboarding calls, bug reports | Docs, office hours, annual prepay, in-product help |
| **Bus factor** | Only you can fix production | Runbooks, backups, managed services, boring deploys |

---

## 3. Choose the Beachhead by Traction, Not by Guesswork

Do **not** pick a product because it is technically interesting. Pick the one with the shortest path from current usage to recurring revenue.

### 3.1 Pull these numbers first (2–3 days)

| Metric | Source | Why |
|---|---|---|
| Paid tenants per product | Razorpay dashboard / `billing` collection | Revenue reality |
| MRR and plan mix | Razorpay + pricing config | Which tier sells |
| Signups per product (last 90 days) | Vercel analytics / Mongo `users`/`tenants` | Demand signal |
| Activation rate (signup → first invoice/donation/matter/case) | Product data | Funnel health |
| Trial → paid conversion | Billing records | Willingness to pay |
| Churn / failed renewals | Razorpay + subscription status | Retention risk |
| Support minutes per customer per week | WhatsApp/email logs | Solo sustainability |
| Traffic and demo requests | Vercel/website analytics | Acquisition channel |

If analytics are thin, reconstruct from Razorpay, Mongo counts, and support history. Do not skip this step; a wrong beachhead costs a quarter.

### 3.2 Decision matrix

| If the data says… | Beachhead | Why | First 90-day motion |
|---|---|---|---|
| **MitraBooks has the most paid users or trials** | **MitraBooks + Virtual CFO/OfficeMitra upsell** | It anchors the suite; CA and SME buyers already pay | Improve activation to first invoice; upsell Morning Brief/CFO; CA partner offer |
| **LegalMitra has the highest ARPU or growth** | **LegalMitra** | Professional buyers pay more; AI research is differentiated | Convert free tier → ₹399/₹899; template marketplace; compliance tracker |
| **MandirMitra has the strongest inbound** | **MandirMitra** | Niche, low competition, 80G/seva pain | 80G receipt flow, WhatsApp donation links, trustee demo |
| **GruhaMitra has the strongest inbound** | **GruhaMitra** | Recurring maintenance, committee handover pain | WhatsApp billing, defaulter automation, AGM report pack |
| **OfficeMitra/SSDV has the strongest CA pull** | **OfficeMitra + SSDV** | CAs are a channel, not just a segment | CA partner program, forensic reports, client MIS packs |
| **No clear winner** | **MitraBooks (default)** | Broadest market, published pricing, suite anchor | 4-week activation sprint; measure before committing |

**Default rule if data is ambiguous**: MitraBooks is the anchor because it has the broadest pricing ladder, the CA channel, and the most adjacent upsells. But confirm with the numbers before freezing the others.

---

## 4. The One-Product Rule (90 Days)

### Weeks 1–2 — Measure and freeze
- [ ] Pull the §3.1 metrics into one sheet.
- [ ] Pick the beachhead; write a one-paragraph "why this one" decision.
- [ ] Freeze the other products: no feature work, only critical fixes.
- [ ] Define the single activation event that predicts retention (first invoice posted, first donation receipted, first matter created, first maintenance bill collected).

### Weeks 3–4 — Fix activation, not acquisition
- [ ] Walk the signup → activation path yourself on production.
- [ ] Remove or automate the top three drop-off points.
- [ ] Add in-product guidance for the activation event.
- [ ] Publish one short Loom and one help article per drop-off.
- [ ] Do **not** add new features outside the activation path.

### Weeks 5–8 — Convert and support
- [ ] 20 conversations with active users and trial users.
- [ ] Offer annual prepay with a discount to reduce churn and support frequency.
- [ ] Turn repeated questions into docs or in-product help.
- [ ] Measure support minutes per customer; if > 60/week, fix docs before adding customers.
- [ ] Target: improved trial → paid conversion, not raw signups.

### Weeks 9–12 — Decide
- [ ] If conversion improved and support is sustainable: scale acquisition for the beachhead.
- [ ] If conversion did not improve: change the offer or segment, not the product.
- [ ] If a second product is clearly pulling demand: make it the next quarter's beachhead.
- [ ] Only now consider AgentCloud platform work (see §5).

---

## 5. AgentCloud: Accretion from Paying Usage

Do not build a platform in search of tenants. Add platform capability only when the beachhead's paying customers need it.

### Stage 0 — Use the existing platform (now)
You already have the primitives most "agent platforms" lack:
- multi-tenant context and app-key routing,
- Razorpay billing and entitlements,
- canonical Business Snapshot,
- agent runtime and Morning Brief,
- deterministic compute + AI narration guardrails,
- 596 backend tests and CI.

**Action**: instrument agent usage and expose Morning Brief/CFO as an upsell on the beachhead. No new platform build.

### Stage 1 — Package the agent value (60–120 days)
- Turn the beachhead's best agent into a named, priced add-on.
- Examples: "Morning Brief" for MitraBooks, "Matter Brief + alerts" for LegalMitra, "80G receipt + donation digest" for MandirMitra.
- Deliver via the existing PWA + WhatsApp/email. No new frontend.

### Stage 2 — Extract shared compute only when touched (on demand)
- Merge `MisSnapshot` ↔ `financial_health.py`, `CashForecast` ↔ `cash_flow_forecast.py` only when a second product needs the same formula.
- Each extraction: 2–5 days, golden-file tests, no big-bang rewrite.

### Stage 3 — Connector/agent expansion (only with demand)
- Add a connector or custom agent when a paying customer funds it.
- Tally is already covered; Zoho/QuickBooks only on paid request.

### Stage 4 — Platform (only at 20+ paying tenants and repeated demand)
- SDK, marketplace, sandbox, AI gateway, visual workflow builder.
- These are scale problems. Building them early is the classic solo-founder trap.

---

## 6. Leverage Stack (No Hires)

| Lever | Use it for | Tools |
|---|---|---|
| **AI coding agents** | Features, tests, refactors, docs, migrations | Claude Code / equivalent against the repo |
| **Existing test suite** | Regression safety for every change | 596 backend + 65 SSDV + Playwright; run CI before deploy |
| **Managed billing** | Subscriptions, payment pages, webhooks | Existing Razorpay integration |
| **Managed ops** | Errors, uptime, logs | Sentry free tier, UptimeRobot/Better Stack |
| **No-code ops UI** | Internal admin tasks not worth a frontend | Appsmith/Retool free tier |
| **Docs-as-support** | Deflect repeat questions | Notion/Outline + Loom + in-product help |
| **Async sales** | Demos without calendar overhead | Pre-recorded Loom, WhatsApp, Google Forms |

**Spend rule**: if a tool costs < ₹5,000/month and saves > 2 hours/week, buy it.

---

## 7. Support and Operations for One Person

### Support model
- **Tier 0**: docs, Loom, FAQ, in-product help.
- **Tier 1**: WhatsApp group / office hours twice a week.
- **Tier 2**: you, by appointment.
- **SLA**: best effort, business hours. Do not promise 24/7 solo.
- **Annual prepay**: reduces churn and support frequency.

### Minimal observability (1–2 days)
- Add `structlog` JSON logs + request IDs (not found in app code today).
- Add Sentry for exceptions.
- Add uptime checks on `/health` and `/ready`.
- One daily digest email to yourself: errors, failed workers, new signups.
- Defer Prometheus/Grafana/OpenTelemetry until a customer pays for SLA.

### Bus-factor checklist
- [ ] Code in GitHub, tagged releases.
- [ ] `DEPLOY.md` covering Render + Vercel + DB restore.
- [ ] Secrets in a password manager.
- [ ] Weekly encrypted DB export.
- [ ] One-page recovery runbook.
- [ ] Emergency contact with account access.

---

## 8. Metrics and Gates

### Weekly dashboard
| Metric | Target by day 90 |
|---|---|
| Beachhead paid customers | +3 or +20% |
| Beachhead trial → paid conversion | Improve by 5–10 points |
| Activation rate | Improve by 10 points |
| Support minutes/customer/week | < 60 |
| MRR | Growing, not flat |
| Commits outside beachhead | 0 |

### Gates
| Gate | Condition | Action |
|---|---|---|
| **G1 — Beachhead chosen** | Metrics pulled and decision written | Freeze others |
| **G2 — Activation fixed** | Drop-offs removed, docs published | Scale acquisition |
| **G3 — Support sustainable** | < 1h/customer/week | Add customers |
| **G4 — Agent add-on validated** | 3+ paying upgrades | Package next agent |
| **G5 — Platform justified** | 20+ tenants, repeated connector/agent requests | Build Stage 4 |
| **G6 — Contractor trigger** | Support/delivery > 15h/week for 8 weeks and MRR covers cost | Consider a contractor, not an FTE |

---

## 9. What NOT to Do

1. **Don't run five product roadmaps at once.** Freeze four.
2. **Don't build AgentCloud before the beachhead funds it.**
3. **Don't rebuild frontends that already ship.** Improve activation and UX, not architecture.
4. **Don't add features during measurement.** Fix drop-offs only.
5. **Don't promise 24/7 support.** Docs, office hours, prepay.
6. **Don't chase enterprise.** Long cycles, SSO/security questionnaires; not solo-friendly yet.
7. **Don't confuse signups with revenue.** Weekly metric is paid conversion and MRR.
8. **Don't skip the traction audit.** A wrong beachhead costs a quarter.
9. **Don't big-bang merge SSDV and unified compute.** Extract per module when touched.
10. **Don't build marketplace/SDK/sandbox until 20+ tenants ask for them.**

---

## 10. Revised Investment View

| Item | Year 1 (solo) |
|---|---|
| Tools and subscriptions | ₹0.6–1.2L |
| Infrastructure (Render/Vercel/Atlas/Postgres) | ₹0.8–1.8L |
| AI coding/API usage | ₹0.6–1.5L |
| Marketing (landing, content, ads optional) | ₹0.3–1.0L |
| Legal/accounting/compliance | ₹0.3–0.6L |
| **Total** | **₹2.6–6.1L** |

Funded by product revenue. No external capital required for the 90-day plan.

---

## 11. Assumptions and Calibration

- The five products are live and billable, as confirmed by the sites and `billing` code.
- You can commit ≥ 20 productive hours/week.
- Razorpay and product data can produce the §3.1 metrics within 2–3 days.
- GruhaMitra/MandirMitra host binding may need a Vercel check; the apps and routes exist.
- If the data clearly favors a non-MitraBooks product, override the default.

**What I still need from you to make this concrete**: paid tenants/MRR by product, signups last 90 days, trial→paid conversion, and support hours per week. With those four numbers I can name the beachhead and write the exact 90-day sprint.

---

## 12. Verification Status

- ✅ Frontend presence and multi-product routing verified in `frontend/` and `frontend/vercel.json`
- ✅ Live sites verified for MitraBooks and LegalMitra; GruhaMitra/MandirMitra hosts returned the corporate site at fetch time and need a Vercel binding check
- ✅ Billing verified in `app/core/billing/{service,router,pricing}.py`
- ✅ Tests and CI verified: 596 unified tests, 65 SSDV tests, 15 workflows, Playwright e2e
- ✅ i18n verified in `frontend/src/i18n/`
- ⚠️ Traction metrics (MRR, conversions, churn, support load) not available to this audit
- ⚠️ Frontend UX quality and production offline behavior not measured

---

*Bottom line: you already have the products, the frontends, the billing, and the tests. The next move is not to build more — it is to pick the one product the market is already pulling, fix its activation funnel, and let paying usage fund AgentCloud one capability at a time.*