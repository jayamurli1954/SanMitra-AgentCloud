# Phase 3F.4.1 — Operational Readiness Correction Matrix (`OP-R01`–`OP-R09`)

- **Branch:** `phase3f/production-operational-readiness` (draft **PR #33**, unmerged)
- **Date:** 14 December 2026
- **Allowed Status Labels:** `Verified`, `Partially verified`, `Documentation verified only`, `Blocked pending external staging`, `Not tested`

| ID | Requirement | Key Finding / Evidence | Updated Doc(s) | Status |
|---|---|---|---|---|
| **OP-R01** | Managed Supabase PostgreSQL compatibility (`0001`–`0010`) | Audited all role/privilege/`SECURITY DEFINER`/`FORCE RLS`/`pgcrypto`/Supavisor requirements. None of `0001`–`0010` execute `CREATE ROLE`; all 5 custom roles must be provisioned separately. Supavisor `6543` requires `SET LOCAL` only; migrations require direct connection. | `22` | **Documentation verified only** |
| **OP-R02** | Managed backup coverage | Supabase Pro (`$25/mo`) includes physical backups (7d daily, Postgres `15.8.1.079+`); PITR add-on `~$100/mo`; Storage objects excluded (acceptable while `raw_file_retained: false`); project deletion wipes all backups immediately. | `22` | **Documentation verified only** |
| **OP-R03** | Local synthetic backup & restore drill | Plain `pg_dump` as `agentcloud_migrator` **failed closed** (`FORCE RLS` on `agent_entitlements`). `pg_dump --schema-only` **succeeded** (`208,338 B`, `0.53s`, `9 FORCE RLS`, `13 _finite CHECK`, `27 SECURITY DEFINER`, `0 CREATE ROLE`). Full data restore blocked because `backend/.env` intentionally lacks `postgres` superuser; no `gpg`/`openssl`/`7z` on `PATH`. | `23`, `19` | **Partially verified** |
| **OP-R04** | Complete backend hosting region & processing residency | **Render has NO India region** (closest is `singapore`). Using Render `singapore` + Supabase `ap-south-1` means **financial data is processed outside India** even when stored in Mumbai. Explicitly distinguished storage residency vs processing residency. | `16`, `18` | **Documentation verified only** |
| **OP-R05** | Transport security (`verify-full`, hostname validation, CA) | Updated `19`: `sslmode=require` alone is insufficient for server identity verification; production must use `sslmode=verify-full` + trusted CA (`sslrootcert`), HTTPS-only, strict CORS, CSP, `no-store`, and dev-auth disabled. | `19` | **Documentation verified only** |
| **OP-R06** | `MAX_CONCURRENT_PARSES` configurability | Confirmed hardcoded `MAX_CONCURRENT_PARSES = 2` in `backend/app/ingestion/isolated_parser.py:20` (not env-configurable). Corrected docs `16`/`19` and documented `containers × workers × 2` formula. | `24`, `16`, `19` | **Verified** |
| **OP-R07** | Local parser resource measurements | Measured baseline `14.18 MB`, FastAPI idle `77.52 MB`, `1,000-row` peak `109.00 MB` (`633.4 ms` parse / `1,680.2 ms` w/ spawn), `4.8 MiB` near-limit peak `112.82 MB` (`2,363.5 ms`), timeout `408` (`522.5 ms`, `0` orphans), overload `[408,408,503,503]`. Combined floor `~304 MB` → `512 MB` tight; `2 GB+` pilot floor. Linux re-test still required in staging. | `24` | **Verified** (Windows dev only) |
| **OP-R08** | Residual gate classification reconciliation | Reconciled all gates (`SF-P01`–`04`, `BA-P01`–`05`, `FI-P01`–`03`, `C-01`–`06`, `PI-R01`–`02`, `DI-P01`–`03`, `FE-P01`–`03`, `WR-B03`, `WR-D01`–`02`, `WD-07`–`08`, `ED-F01`, `IS-03`–`05`, `SR-07`, `RI-MVP-01`, `OPS-01`–`07`) without silently downgrading any mandatory MVP requirement. | `21` | **Documentation verified only** |
| **OP-R09** | Infrastructure cost comparison correction | Separated upfront commitment vs monthly promo vs renewal price vs `18% GST` + FX + contingency across Options A (existing SanMitra infra), B (Render Standard + Supabase Pro), and C (Hostinger India KVM 2 + Supabase Pro), with measurable scaling triggers rather than customer-count thresholds. | `20` | **Documentation verified only** |


---

## Supplementary Architecture Review (`26`–`28`, 15 December 2026)

| Deliverable | Key Verified Conclusion | Status |
|---|---|---|
| `26_Phase_3F4_Existing_SanMitra_Infrastructure_Reuse_Assessment.md` | Same-service Render reuse (`Option A`) is **incompatible** (`plan: starter` `512 MB`, `fastapi 0.109.1` vs `0.165.2`, `SQLAlchemy 2.0.25` vs `2.1.10`, `HS256` vs asymmetric JWKS). Recommends **Option B** (separate AgentCloud service in existing Render account). | Documentation verified only |
| `27_Phase_3F4_Unified_Deployment_Options_and_Cost_Comparison.md` | Compares Options A/B/C/D incl. upfront vs renewal, Vercel Hobby commercial-use prohibition, and `agentcloud.sanmitratech.in` structure. | Documentation verified only |
| `28_Phase_3F4_Cross_Product_Integration_Architecture.md` | Post-MVP read-only, consent-gated, tenant-mapped connector architecture for MitraBooks, SSDV, GruhaMitra, MandirMitra, and LegalMitra (Excel upload preserved). | Documentation verified only |

- **Verified OCI Mumbai & Vercel Hobby Update (15 December 2026):** Existing OCI VM `instance-20260729-1637` (`VM.Standard.E2.1.Micro`, `1 GB`, `x86_64`, `Ubuntu 22.04`, `ap-mumbai-1`, `Always Free`, `nextrade-vcn` free) solves both `$0` backend compute and India processing residency (`OP-R04`). Existing Vercel account confirmed **`Hobby`** (personal only — must use Cloudflare Pages or same-VM Caddy `$0` for commercial customers).

- **Confirmed OCI Mumbai Decision (`29`–`32`, 15 December 2026):** `OPS-D01` confirmed as **OCI Mumbai (`instance-20260729-1637`, `VM.Standard.E2.1.Micro`, `1/8 OCPU` burstable baseline, `1 GB` RAM, `x86_64`, `Ubuntu 22.04`, Always Free)**. Stack: Python 3.11 `venv` + `systemd` + **Caddy** (Docker reserved for future Ampere A1 Flex expansion). Two account items still pending Founder confirmation: (1) Free Tier vs PAYG, (2) exclusive dedication to AgentCloud.
