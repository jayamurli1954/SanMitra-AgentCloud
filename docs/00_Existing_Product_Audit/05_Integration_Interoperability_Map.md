# Integration & Interoperability Map

## SanMitra Technologies — External Integrations, APIs, and Data Flows

---

## 1. External System Integrations

### 1.1 TallyPrime Integration (SSDV + MitraBooks)

| Aspect | Details |
|--------|---------|
| **Protocol** | XML-over-HTTP (Tally Prime Server) |
| **Port** | 9000 (default Tally HTTP port) |
| **Connector** | `SSDV/src/ssdv/connectors/tally_http.py` |
| **Ingestion** | `SSDV/src/ssdv/ingest/tally_daybook.py` — DayBook XML → voucher parsing → ledger posting |
| **Authentication** | None (local network trust) |
| **Data Flow** | Tally → HTTP GET `/DayBook` → XML parse → Voucher objects → `post_journal_entry` |
| **Idempotency** | Voucher number + date deduplication |
| **Direction** | One-way (Tally → SanMitra) |
| **Frequency** | Manual trigger or scheduled (SSDV) |
| **Status** | Production (SSDV standalone) |

**Key Functions** (`tally_http.py`):
- `tally_request()` — low-level XML POST
- `get_daybook()` — fetch DayBook for date range
- `get_stock_summary()`, `get_trial_balance()` — additional reports

**Key Functions** (`tally_daybook.py`):
- `parse_daybook_xml()` — XML → structured vouchers
- `ingest_daybook()` — parse + post to ledger with idempotency

---

### 1.2 Razorpay Payments

| Aspect | Details |
|--------|---------|
| **Integration** | Razorpay Checkout + Webhooks |
| **Config** | `config.py:324-330` |
| **Keys** | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` |
| **Scope** | `RAZORPAY_MERCHANT_SCOPE = "sanmitra_platform"` |
| **Account Owner** | `RAZORPAY_ACCOUNT_OWNER = "Sanmita Tech Solutions"` |
| **Payment Page Mapping** | `RAZORPAY_PAYMENT_PAGE_MAP_JSON` (JSON config) |
| **Products** | MandirMitra (donations), GruhaMitra (maintenance), MitraBooks (invoices) |
| **Webhook Events** | `payment.captured`, `payment.failed`, `refund.created` |
| **Status** | Production |

---

### 1.3 Email / SMTP

| Aspect | Details |
|--------|---------|
| **Protocol** | SMTP (STARTTLS/SSL) |
| **Config** | `config.py:120-127` |
| **Settings** | `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USERNAME`, `SMTP_PASSWORD` |
| **From** | `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME` |
| **TLS/SSL** | `SMTP_USE_TLS`, `SMTP_USE_SSL` |
| **Use Cases** | Auth emails (activation, reset), Morning Brief delivery, Alert notifications, Seva reminders |
| **Debug Mode** | `AUTH_EMAIL_DEBUG_RETURN_LINK` (dev only) |
| **Status** | Production |

---

### 1.4 SMS / WhatsApp (Twilio)

| Aspect | Details |
|--------|---------|
| **Provider** | Twilio |
| **Config** | `config.py:146-148` |
| **Settings** | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` |
| **OTP Provider** | `MOBILE_OTP_PROVIDER` (config.py:141) — supports `twilio` |
| **Template** | `MOBILE_OTP_MESSAGE_TEMPLATE` |
| **Use Cases** | Mobile OTP login, Seva reminders, Morning Brief WhatsApp delivery |
| **Status** | Production (configurable) |

---

### 1.5 Web Search (Tavily)

| Aspect | Details |
|--------|---------|
| **Provider** | Tavily API |
| **Config** | `config.py:319-322` |
| **Key** | `TAVILY_API_KEY` |
| **Enabled** | `ENABLE_WEB_SEARCH = true` |
| **Timeout** | `WEB_SEARCH_TIMEOUT_SECONDS = 5` |
| **Use Case** | LegalMitra hybrid research — live judgements, notifications, news |
| **Integration** | `app/modules/legal_compat/service.py` → `build_hybrid_legal_response()` |
| **Status** | Production (feature-flagged) |

---

### 1.6 Google OAuth

| Aspect | Details |
|--------|---------|
| **Config** | `config.py:107-111` |
| **Client IDs** | `GOOGLE_OAUTH_CLIENT_IDS` (comma-separated) |
| **Use Case** | User authentication across all products |
| **Redirect** | `AUTH_PUBLIC_BASE_URL` |
| **Status** | Production |

---

### 1.7 Web Push Notifications (VAPID)

| Aspect | Details |
|--------|---------|
| **Config** | `config.py:64-66` |
| **Keys** | `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` |
| **Auto-Generation** | Dev mode: auto-generates if missing (config.py:422-444) |
| **Use Case** | Browser push notifications (Morning Brief, alerts) |
| **Status** | Production |

---

## 2. Internal Product-to-Product Integrations

### 2.1 MitraBooks → OfficeMitra (Canonical Business Snapshot)

| Aspect | Details |
|--------|---------|
| **Pattern** | Source Adapter (software-agnostic) |
| **Adapter** | `app/modules/office_ai/agents/sources/mitrabooks.py` |
| **Interface** | `build_raw_snapshot(tenant_id, session, as_of, accounting_entity_id)` |
| **Output** | `BusinessSnapshot` (canonical schema in `snapshot.py`) |
| **Data Sources** | `get_business_dashboard`, `allocation_service.list_open_items`, `get_gst_profile` |
| **Direction** | MitraBooks (live) → OfficeMitra agents |
| **Key Fields** | cash_and_bank, income_fytd, expense_fytd, gst_payable, gst_registration_type, receivables[], payables[] |
| **Status** | Production |

### 2.2 LegalMitra → MitraBooks (Ledger Posting)

| Aspect | Details |
|--------|---------|
| **Feature Flag** | `LEGALMITRA_MITRABOOKS_POSTING_ENABLED` (config.py:252-255, default `false`) |
| **Trigger** | Legal billing (Stage 6) — invoice generation posts to MitraBooks |
| **Direction** | LegalMitra → MitraBooks ledger |
| **Status** | Planned/Configurable (disabled by default) |

### 2.3 MandirMitra/GruhaMitra → MitraBooks (Ledger Posting)

| Aspect | Details |
|--------|---------|
| **Pattern** | Cross-DB compensating transaction |
| **Flow** | MongoDB (donation/collection) → PostgreSQL (journal entry) |
| **Rollback** | On PG failure: delete MongoDB document |
| **Files** | `temple/service.py`, `housing/service.py` |
| **Account Resolution** | By account code (configurable defaults) |
| **Idempotency** | `idempotency_key` on journal entry (e.g., `donation:{id}`, `seva:{id}`) |
| **Status** | Production |

### 2.4 SSDV → MitraBooks (MIS Snapshot)

| Aspect | Details |
|--------|---------|
| **Pattern** | Shared compute logic (deterministic) |
| **Shared** | `MisSnapshot` (SSDV) ↔ `Financial Health` / `Cash Flow Forecast` (MitraBooks) |
| **Morning Brief** | Uses SSDV's `MisSnapshot` via OfficeMitra canonical snapshot |
| **Key Metrics** | DSO, DIO, DPO, CCC, Working Capital, Ratios (identical formulas) |
| **Status** | Production (logic parity) |

---

## 3. API Surface & Contracts

### 3.1 Public API Base Paths

| Product | Base Path | Auth |
|---------|-----------|------|
| MitraBooks | `/api/v1/business/` | JWT + Tenant Context |
| LegalMitra | `/api/v1/legal/` | JWT + Tenant Context |
| MandirMitra | `/api/v1/temple/` | JWT + Tenant Context |
| GruhaMitra | `/api/v1/housing/` | JWT + Tenant Context |
| OfficeMitra | `/api/v1/office_ai/` | JWT + Tenant Context |
| Platform | `/api/v1/auth/`, `/api/v1/tenants/` | JWT |

### 3.2 Tenant Context Headers (Required)

| Header | Description | Example |
|--------|-------------|---------|
| `X-Tenant-ID` | Tenant UUID | `tenant_abc123` |
| `X-App-Key` | Product identifier | `mitrabooks`, `legalmitra`, `mandirmitra`, `gruhamitra`, `officemitra` |

### 3.3 Key API Endpoints (Representative)

#### MitraBooks (`/api/v1/business/`)
```
POST   /vouchers                    # Create voucher
POST   /sales-invoices              # Create sales invoice
POST   /purchase-bills              # Create purchase bill
POST   /allocations                 # Allocate payment
GET    /dashboard                   # Business dashboard (P&L, cash, AR/AP)
GET    /gst-returns/gstr3b          # GSTR-3B for period
GET    /gst-returns/gstr1           # GSTR-1 for period
POST   /gstr2b-recon                # GSTR-2B reconciliation
POST   /bank-recon/import           # Import bank statement CSV
GET    /bank-recon/matches          # Get suggested matches
POST   /bank-recon/matches          # Confirm match
GET    /reports/trial-balance       # Trial balance
GET    /reports/pl                  # Profit & Loss
GET    /financial-health            # CFO-Insight KPIs + charts
GET    /cash-flow-forecast          # Runway projection
```

#### LegalMitra (`/api/v1/legal/`)
```
POST   /clients                     # Create client
POST   /matters                     # Create matter
POST   /matters/{id}/documents      # Upload document
GET    /matters/{id}/brief          # Matter intelligence brief
POST   /proactive/alerts/refresh    # Refresh practice alerts
GET    /proactive/alerts            # List alerts
POST   /proactive/morning-brief     # Generate legal morning brief
POST   /workflows/runs              # Start workflow run
POST   /workflows/runs/{id}/steps/{step}/complete  # Complete step
GET    /workflows/catalog           # List workflow templates
POST   /research                    # Hybrid legal research
```

#### OfficeMitra (`/api/v1/office_ai/`)
```
GET    /agents/configs              # List agent configs
POST   /agents/configs              # Create agent config
POST   /agents/run                  # Manual agent run
GET    /agents/runs                 # Run history
GET    /snapshot                    # Canonical business snapshot
```

#### MandirMitra (`/api/v1/temple/`)
```
POST   /donations                   # Record donation
POST   /seva-collections            # Record seva collection
GET    /donations                   # List donations
GET    /seva-collections            # List seva collections
```

#### GruhaMitra (`/api/v1/housing/`)
```
POST   /maintenance-bills           # Create maintenance bill
POST   /maintenance-collections     # Record collection
GET    /maintenance-bills           # List bills
GET    /maintenance-collections     # List collections
```

---

## 4. Data Exchange Formats

### 4.1 Canonical Business Snapshot (OfficeMitra)
**File**: `app/modules/office_ai/agents/snapshot.py`
```python
BusinessSnapshot = {
    "source": "mitrabooks",           # Source system identifier
    "source_label": "MitraBooks (live)",
    "as_of": "2025-01-15",           # ISO date
    "financial_year_start": "2024-04-01",
    "cash_and_bank": "1250000.00",   # String decimal
    "income_fytd": "4500000.00",
    "expense_fytd": "3200000.00",
    "gst_payable": "180000.00",
    "gst_registration_type": "regular",  # regular | composition | None
    "receivables": [                  # Open AR items
        {"party": "ABC Corp", "document_no": "INV-001", "document_date": "2025-01-10", "due_date": "2025-02-09", "outstanding": "50000.00"}
    ],
    "payables": [                     # Open AP items
        {"party": "XYZ Ltd", "document_no": "BILL-001", "document_date": "2025-01-05", "due_date": "2025-02-04", "outstanding": "75000.00"}
    ]
}
```

### 4.2 GSTN Offline Utility JSON (GSTR-3B)
**File**: `app/modules/business/gst_returns.py` → `assemble_gstr3b()` output
- Matches GSTN offline utility schema exactly
- Tables: 3.1 (Outward supplies), 4 (ITC), 5 (Nil/Exempt), 6.1 (Inward supplies)

### 4.3 Bank Statement CSV (Import)
**Supported Formats** (`bank_recon.py:47-57`):
- Multi-column: Date, Description, Ref, Withdrawal, Deposit, Balance
- Single-column with Dr/Cr indicator
- Single signed amount column (negative = withdrawal)
- Date formats: ISO, DD/MM/YYYY, DD-MM-YYYY, DD-MMM-YYYY, etc.

### 4.4 Tally XML (DayBook)
**Structure** (`tally_daybook.py`):
```xml
<DAYBOOK>
  <VOUCHER VCHTYPE="Receipt" VCHNUMBER="123" DATE="20250115">
    <LEDGERENTRIES.LIST>
      <LEDGERNAME>Cash</LEDGERNAME>
      <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
      <AMOUNT>-50000</AMOUNT>
    </LEDGERENTRIES.LIST>
    <LEDGERENTRIES.LIST>
      <LEDGERNAME>Sales</LEDGERNAME>
      <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
      <AMOUNT>50000</AMOUNT>
    </LEDGERENTRIES.LIST>
  </VOUCHER>
</DAYBOOK>
```

---

## 5. Webhook / Callback Endpoints

| Endpoint | Product | Events | Auth |
|----------|---------|--------|------|
| `/api/v1/webhooks/razorpay` | Platform | Payment captured/failed, refund | Razorpay signature |
| `/api/v1/webhooks/tally` | MitraBooks | Not implemented (pull-based) | N/A |
| `/api/v1/office_ai/agents/delivery/status` | OfficeMitra | WhatsApp/Email delivery receipts | JWT |

---

## 6. File Storage & Attachments

| Product | Storage | Max Size | Types |
|---------|---------|----------|-------|
| LegalMitra Documents | MongoDB GridFS / Local FS | 20 MB (config: `LEGAL_OFFICIAL_FORM_MAX_UPLOAD_MB`) | PDF, DOC, Images |
| MitraBooks Attachments | MongoDB / Local FS | Configurable | Invoices, Bills, Receipts |
| MandirMitra | MongoDB | Default | Donation receipts |
| GruhaMitra | MongoDB | 10 MB (config: `HOUSING_JOURNAL_ATTACHMENT_MAX_UPLOAD_MB`) | Maintenance receipts |

---

## 7. Frontend, PWA & Deployment Surface

| Aspect | Details | Evidence |
|---|---|---|
| **Multi-product PWA** | Five sub-apps: mitrabooks-erp, legalmitra, gruhamitra, mandir-public, officemitra | `frontend/` |
| **Host routing** | Per-host redirects/rewrites for each product domain | `frontend/vercel.json` |
| **API proxy** | `/api/*` from Vercel → Render backend | `frontend/vercel.json` |
| **PWA offline** | Service worker + registration | `frontend/service-worker.js`, `sw-register.js` |
| **i18n** | i18next/react-i18next | `frontend/src/i18n/` |
| **Billing** | Razorpay payment pages, webhook, entitlement probe | `app/core/billing/{service,router,pricing}.py` |
| **Auth UI** | Login, registration, Google OAuth, password reset | `frontend/src/pages/Login.js`, auth routes |
| **E2E** | Playwright cross-product flows | `frontend/e2e/`, `global-e2e-playwright.yml` |
| **Separate product repos** | LegalMitra, GruhaMitra, MandirMitra frontends/backends | `D:\website\*` |

### 7.1 Live Host Map

| Product | Host | Routed sub-app |
|---|---|---|
| MitraBooks | `www.mitrabooks.sanmitratech.in` | `/mitrabooks-erp/` |
| LegalMitra | `www.legalmitra.sanmitratech.in` | `/legalmitra/` |
| GruhaMitra | `www.gruhamitra.sanmitratech.in` | `/gruhamitra/` |
| MandirMitra | `www.mandirmitra.sanmitratech.in` | `/mandir-public/` → `/pay` and temple workspace |
| OfficeMitra | `officemitra.sanmitratech.in` | `/officemitra/` |

---

## 8. Verification Status

- ✅ All external integrations identified via `config.py` and source inspection
- ✅ Frontend sub-apps, PWA, i18n, and host routing verified in `frontend/` and `frontend/vercel.json`
- ✅ Billing surface verified in `app/core/billing/`
- ✅ Tests and CI verified: 596 + 65 test files, 15 workflows
- ✅ TallyPrime integration verified in SSDV (connector + ingestion)
- ✅ Razorpay config verified with all required keys
- ✅ Email/SMS/WhitesApp delivery channels verified in OfficeMitra agents
- ✅ Internal product integrations verified: snapshot adapter, ledger posting, compensating transactions
- ✅ API surface mapped from router files and route registrations
- ✅ Canonical Business Snapshot schema verified in `snapshot.py`
- ✅ GSTN JSON schema verified in `gst_returns.py` (clean-room implementation)
- ✅ Bank CSV format support verified in `bank_recon.py`
- ✅ Tally XML structure verified in `tally_daybook.py`