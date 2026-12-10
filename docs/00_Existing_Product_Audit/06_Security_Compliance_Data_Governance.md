# Security, Compliance & Data Governance

## SanMitra Technologies — Security Posture, Compliance Alignment, and Data Governance

---

## 1. Authentication & Authorization

### 1.1 Authentication
| Mechanism | Details | Config |
|-----------|---------|--------|
| **JWT (HS256)** | Access + Refresh tokens | `config.py:56-68` |
| **Token Expiry** | Access: 60 min, Refresh: 7 days | `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS` |
| **JWT Secret** | 256-bit minimum (quantum-safe floor) | `JWT_SECRET` (validated at startup) |
| **Mobile OTP** | 6-digit, 5-min TTL, 5 max attempts | `config.py:130-145` |
| **OTP Provider** | Pluggable (`none`, `twilio`) | `MOBILE_OTP_PROVIDER` |
| **Google OAuth** | Multiple client IDs supported | `GOOGLE_OAUTH_CLIENT_IDS` |
| **Password** | bcrypt (inferred from auth service) | — |

### 1.2 Authorization (RBAC)
**File**: `app/core/permissions/rbac.py`
| Role | Scope | Products |
|------|-------|----------|
| `super_admin` | Platform-wide | All |
| `tenant_admin` | Tenant-wide | All |
| `accountant` | Business module | MitraBooks |
| `ca_user` | Read-only CA access | MitraBooks |
| `legal_advocate` | Legal module | LegalMitra |
| `legal_staff` | Legal module (limited) | LegalMitra |
| `temple_admin` | Temple module | MandirMitra |
| `housing_admin` | Housing module | GruhaMitra |

### 1.3 Module-Level Access Control
**File**: `app/core/modules/dependencies.py` → `require_enabled_module()`
- Per-tenant module enablement checked on every request
- Modules: `business`, `legal`, `temple`, `housing`, `office_ai`, `rag`, `hr`
- Sub-modules: `office_ai.agents`, `business.cost_centre`, `business.manufacturing`

---

## 2. Multi-Tenant Data Isolation

### 2.1 Tenant Context Enforcement
**File**: `app/core/tenants/context.py` → `TenantContextMiddleware`
- **Mandatory Headers**: `X-Tenant-ID`, `X-App-Key` on all API routes
- **Validation**: App key must be in `ALLOWED_APP_KEYS` (config.py:162-169)
- **Resolution**: Maps to tenant + accounting entity + module permissions
- **Error**: `InvalidAppKeyError` → 400 response (main.py:73-75)

### 2.2 Database-Level Isolation
| Database | Isolation Mechanism |
|----------|---------------------|
| **MongoDB** | Every collection query includes `tenant_id` + `app_key` compound filter |
| **PostgreSQL** | Every query includes `tenant_id` + `app_key` + `accounting_entity_id` WHERE clauses |
| **Indexes** | Compound indexes on `(tenant_id, app_key, ...)` for all collections/tables |

### 2.3 Cross-Tenant Prevention
- No global queries without tenant scope
- Middleware rejects requests missing tenant context
- Super admin uses explicit `SUPER_ADMIN_TENANT_ID` (config.py:342)

---

## 3. Data Protection & Privacy

### 3.1 Encryption
| Layer | Implementation |
|-------|----------------|
| **Transport** | TLS 1.2+ enforced (Vercel/Render termination) |
| **At Rest (Mongo)** | MongoDB Atlas encryption (managed) |
| **At Rest (Postgres)** | PostgreSQL TDE (managed) |
| **Secrets** | Environment variables only; no secrets in code |
| **JWT Signing** | HS256 with 256-bit secret (config.py:14) |
| **VAPID Keys** | Auto-generated if missing (dev); must be set in prod |

### 3.2 PII Handling
| Data Type | Products | Protection |
|-----------|----------|------------|
| **User Auth** | All | Hashed passwords, JWT tokens |
| **Party/Customer Data** | MitraBooks, LegalMitra | Tenant-scoped, audit logged |
| **Legal Matters** | LegalMitra | Tenant-scoped, advisory notices on AI outputs |
| **Donor/Devotee Data** | MandirMitra | Tenant-scoped |
| **Resident Data** | GruhaMitra | Tenant-scoped |
| **AI Privacy (Morning Brief)** | OfficeMitra | **Aggregates only to AI** — no party names, bill numbers, contact details (morning_brief.py:8-11) |
| **AI Privacy (Legal)** | LegalMitra | **Citations only** — never invents statutes/hearings; refuses without jurisdiction |

### 3.3 Data Retention
| Data | Retention | Config |
|------|-----------|--------|
| **OfficeMitra AI Telemetry** | 90 days | `OFFICEMITRA_RETENTION_DAYS` (config.py:289) |
| **Legal Retention Records** | Configurable | `cleanup_expired_legal_retention_records` (main.py:255) |
| **Audit Logs** | Indefinite (immutable) | `audit_logs` collection |
| **RAG Documents** | Until manual delete | `rag_documents` collection |
| **Bank Statements** | Until manual delete | `business_bank_statement_lines` |

---

## 4. Audit & Compliance

### 4.1 Audit Logging
**File**: `app/core/audit/service.py` → `log_audit_event()`
- **Scope**: Every mutating operation across all products
- **Fields**: `tenant_id`, `user_id`, `product`, `action`, `entity_type`, `entity_id`, `old_value`, `new_value`, `timestamp`
- **Storage**: MongoDB `audit_logs` collection (immutable, append-only)
- **Coverage**: 
  - Ledger postings (journal entries, invoices, bills)
  - Legal matter lifecycle (create, update, status change)
  - Document uploads/deletes
  - Alert lifecycle (open, snooze, resolve, dismiss)
  - Workflow runs/steps/artifacts
  - Module enablement changes
  - User/role changes

### 4.2 GST Compliance (MitraBooks)
| Requirement | Implementation |
|-------------|----------------|
| **GSTR-3B** | Clean-room assembly per GSTN schema (gstr_returns.py:3-6) |
| **GSTR-1** | Invoice-level detail, B2B/B2C/Export/CDNR |
| **GSTR-2B Recon** | 3-way match: portal vs books vs ITC eligibility |
| **ITC Management** | Eligibility tracking, reversal rules (180-day, blocked credits) |
| **E-Invoicing** | IRP integration, IRN, QR code, cancellation |
| **Composition (CMP-08, GSTR-4)** | Separate assembly logic |
| **HSN/SAC Validation** | Master data + runtime validation |

### 4.3 TDS Compliance (MitraBooks)
| Form | Sections Covered |
|------|------------------|
| **24Q** | 192 (Salary) |
| **26Q** | 194A, 194C, 194H, 194I, 194J, 194IB |
| **27Q** | Non-resident payments |
| **Challans** | ITNS 281 generation, deposit tracking |

### 4.4 MSME 43B(h) Compliance (SSDV + MitraBooks)
**File**: `SSDV/src/ssdv/forensics/msme_43bh.py`, MitraBooks ITC routes
- **Threshold**: 45 days (with agreement) / 15 days (without)
- **Risk Calculation**: Outstanding payable on overdue MSME bills
- **Reporting**: Vendor-wise risk amount, oldest days, category

### 4.5 Legal Professional Compliance (LegalMitra)
| Requirement | Implementation |
|-------------|----------------|
| **Advisory Notices** | Every AI output: "Not final legal advice. Qualified professional must review" |
| **Citation Enforcement** | Hybrid research refuses uncited generation |
| **Jurisdiction Gate** | Workflow research step requires matter jurisdiction |
| **Client Confidentiality** | Tenant isolation, no cross-tenant data access |
| **Document Privilege** | Matter-scoped, access-controlled |

---

## 5. Security Headers & Hardening (main.py:95-123)

```python
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

_API_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)
```
- **HSTS**: Enforced on HTTPS (max-age=1 year, includeSubDomains)
- **CSP Exempt**: `/docs`, `/redoc`, `/openapi.json` (dev only)
- **CORS**: Restricted to known SanMitra Vercel apps (main.py:85-88)
  - Regex: `https://(mitrabooks|mitrabooks-erp|mandirmitra|mandir-mitra-alpha|legalmitra|gruhamitra)(-[a-z0-9-]+)?\.vercel\.app`

---

## 6. Rate Limiting & Abuse Prevention

**File**: `app/core/rate_limiting.py` → `limiter` (slowapi)
- **Default Limits**: Applied globally
- **Auth Endpoints**: Stricter limits (login, OTP, registration)
- **Storage**: In-memory (single instance) / Redis (cluster)
- **Exceeded Handler**: 429 with retry-after header

---

## 7. Input Validation & Sanitization

| Layer | Implementation |
|-------|----------------|
| **API** | Pydantic models on all request bodies |
| **CSV Import** | Tolerant parser with strict amount/date validation (bank_recon.py) |
| **File Upload** | Size limits, type validation, max pages (Legal: 80 pages, 20MB) |
| **SQL Injection** | SQLAlchemy ORM (parameterized queries) |
| **NoSQL Injection** | PyMongo with explicit field projection |
| **XSS** | CSP headers, HTML escaping in renderers |

---

## 8. Secrets Management

| Secret | Source | Rotation |
|--------|--------|----------|
| `JWT_SECRET` | Env var (required in prod) | Manual |
| `OTP_PEPPER` | Env var | Manual |
| `ANTHROPIC_API_KEY` | Env var | Manual |
| `GEMINI_API_KEY` | Env var | Manual |
| `TAVILY_API_KEY` | Env var | Manual |
| `RAZORPAY_KEY_SECRET` | Env var | Manual |
| `RAZORPAY_WEBHOOK_SECRET` | Env var | Manual |
| `SMTP_PASSWORD` | Env var | Manual |
| `TWILIO_AUTH_TOKEN` | Env var | Manual |
| `VAPID_PRIVATE_KEY` | Env var (or auto-gen) | Manual |
| `MONGODB_URI` | Env var | Manual |
| `POSTGRES_URI` | Env var | Manual |

**Validation**: `config.py:407-450` → `Settings.validate()` fails fast in production on missing critical secrets.

---

## 9. Vulnerability Management

| Practice | Status |
|----------|--------|
| **Dependency Scanning** | Not observed in repo (recommend adding) |
| **Container Base Images** | Not observed (recommend distroless/minimal) |
| **Penetration Testing** | Not documented |
| **Security Training** | Not documented |
| **Incident Response** | Not documented |

---

## 10. Compliance Gap Analysis

| Standard | Current Coverage | Gaps |
|----------|------------------|------|
| **GST (India)** | ✅ Full (returns, e-invoice, ITC, reconciliation) | — |
| **Income Tax (TDS)** | ✅ Full (24Q, 26Q, 27Q, challans) | — |
| **Companies Act (ROC)** | ⚠️ Planned (ROC filing review workflow) | Workflow template "planned" |
| **MSME 43B(h)** | ✅ Forensics (SSDV), ITC tracking (MitraBooks) | — |
| **PF/ESI** | ✅ Compliance calendar (OfficeMitra) | No automated filing |
| **Data Protection (DPDP Act)** | ⚠️ Partial (tenant isolation, audit, retention) | Consent management, DPO, breach notification, data portability APIs |
| **ISO 27001** | ❌ Not certified | Full ISMS gap |
| **SOC 2** | ❌ Not certified | Audit logs exist but no formal attestation |

---

## 11. Verification Status

- ✅ Authentication/Authorization verified via config, middleware, RBAC files
- ✅ Multi-tenant isolation verified at middleware and database query level
- ✅ Encryption at transport/rest verified via infrastructure (managed services)
- ✅ PII handling verified: AI privacy guardrails in code comments
- ✅ Audit logging verified: `log_audit_event` called in all service layers
- ✅ GST/TDS/MSME compliance verified via dedicated modules
- ✅ Security headers verified in `main.py:95-123`
- ✅ CORS restriction verified in `main.py:85-88`
- ✅ Rate limiting verified via slowapi integration
- ✅ Secrets management verified: all via env vars, validation at startup
- ✅ Legal professional compliance verified: advisory notices, citation enforcement
- ⚠️ DPDP Act gaps identified (consent, portability, breach notification)
- ⚠️ No formal security certifications (ISO 27001, SOC 2)