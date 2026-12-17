# Phase 3F.4 — Infrastructure Contingency Decision Report (`OCI-F03`)

- **Status:** `Proposed — Decision Report for Independent Review & Founder Authorization`
- **Date:** 17 December 2026
- **Additional Expenditure Approved:** `₹0` (no paid infra, no PAYG upgrade, no Ampere provisioning, no VM termination)
- **Phase 3F.4.2A Status:** **`Blocked`** (`OCI-F03`: `500 InternalError — Out of host capacity.` on `instance-20260729-1637` in `ap-mumbai-1` `AD-1`)

> **Evidence Discipline:** Every claim below is labeled **`Verified (Repo)`**, **`Verified (Official Provider Docs)`**, **`Inferred`**, or **`Open / Unverified`**. Actual OCI Ampere A1 Flex host capacity in `ap-mumbai-1` is **not** claimed without empirical verification.

---

## 1. Executive Summary & Decision Posture

1. **Preserve `instance-20260729-1637` (`VM.Standard.E2.1.Micro`, `Stopped`):** Do **not** terminate it to free quota or switch shapes.
2. **48-Hour Recovery Window (Proposed, Not Repeated Start Spam):** Allow up to 48 hours for Oracle Free Tier support / community inquiry and a single authorized off-peak check before making a formal hosting switch.
3. **Recommended Parallel Path:**
   - **Track A (Infrastructure):** Investigate **OCI Always Free `VM.Standard.A1.Flex`** (`ARM64`, up to `2 OCPUs / 12 GB RAM` under current official Always Free limits) as the **first zero-cost cloud alternative**, subject to empirical capacity & ARM64 dependency verification.
   - **Track B (Development):** Immediately run **local synthetic staging** on the Founder's Windows 16 GB laptop (`₹0`) so CFO Agent MVP (target `10 Jan 2027`) and residual local acceptance gates (`SF-P01`–`04`, `BA-P01`, `BA-P03`, `BA-P04` deterministic) continue without delay.
4. **Paid Fallbacks (Contingency Only, Separate Founder Approval):** **Hostinger India KVM VPS (Mumbai)** or **AWS Lightsail (Mumbai `ap-south-1`)** if Oracle Always Free capacity in Mumbai proves unreliable for the `20 Jan 2027` pilot / `1 Feb 2027` commercial launch.

---

## 2. Option-by-Option Feasibility & Risk Assessment

### Option 1 — Recover Existing OCI `VM.Standard.E2.1.Micro` (`instance-20260729-1637`)
- **CPU, RAM, Storage:** `1/8 OCPU` burstable (`VM.Standard.E2.1.Micro`), `1 GB` RAM, existing paravirtualized boot volume (`UEFI_64`), `x86_64` (`Verified (Repo / OCI Console)`).
- **Pricing, Taxes, Renewals, Commercial Use:** `₹0 / $0` Always Free Tier (no PAYG). Official OCI Always Free terms permit small workloads/commercial prototypes without time-limited trial restrictions, **with zero SLA / uptime guarantee** and subject to OCI idle-instance reclaim rules (`Verified (Official Provider Docs)`).
- **Indian Data Processing & Residency (`OP-R04`):** `India West (Mumbai)` (`ap-mumbai-1`, `AD-1`) — compute & boot disk in India (`Verified`).
- **App & Dependency Compatibility:** Native `x86_64` Ubuntu 22.04 — matches all `backend/requirements.txt` and `frontend/package.json` targets, though `1 GB` RAM is tight against `~304 MB` measured AgentCloud peak + PostgreSQL + Caddy (`Verified (Repo)`).
- **Security & Operational Risks:** `OCI-F01` (`TCP 22` open to `0.0.0.0/0`), `OCI-F02` (`Run Command` unverified), `OCI-F03` (blocked on `Out of host capacity.` in `AD-1`), plus long-term 1 GB OOM/uptime risk for commercial workloads.
- **Migration Effort:** Zero migration if it starts; still requires Stage 2B.2 SSH key recovery + Phase 3F.4.2B hardening.
- **Scalability:** None on `E2.1.Micro` (`1 GB` fixed); scaling requires shape change or paid tier.
- **Backup & Recovery:** Manual `pg_dump` + OCI boot volume backups (Always Free limits apply; untested).

### Option 2 — Oracle Free Tier Support / Community Inquiry
- **CPU, RAM, Storage:** N/A (support channel for Option 1).
- **Pricing, Taxes, Renewals, Commercial Use:** `₹0`. Note: **Always Free Tier accounts do not include paid Oracle Support SRs**; inquiries go through **Oracle Cloud Customer Connect / Community Forums** or account billing/tier verification (`Inferred / Official Docs`).
- **Indian Residency / Compatibility / Scalability / Backups:** Same as Option 1 (`ap-mumbai-1`).
- **Security & Operational Risks:** **Low probability of rapid resolution** for `AD-1` `E2.1.Micro` `Out of host capacity.` within 48 hours; do **not** share OCIDs, `opc-request-id`s, or private keys publicly on forums (sanitize everything).
- **Migration Effort:** Zero; diagnostic only.

### Option 3 — OCI Always Free `VM.Standard.A1.Flex` (Ampere `ARM64`) *(First Zero-Cost Alternative)*
- **CPU, RAM, Storage:** Official Always Free pool is **up to `2 OCPUs` and `12 GB RAM`** (`1,500 OCPU-hours` + `9,000 GB-hours/month`, reduced from legacy 4 OCPU / 24 GB) plus Always Free Block Volume (up to 200 GB total per tenancy) (`Verified (Official Provider Docs)`). *Must be provisioned in Home Region (`ap-mumbai-1`) to remain Always Free.*
- **Pricing, Taxes, Renewals, Commercial Use:** `₹0 / $0` within Always Free allowance in `ap-mumbai-1` (Home Region); commercial prototypes/small production permitted under Always Free terms, **no SLA**, and **subject to OCI 7-day idle reclaim policy** (if 95th percentile CPU, network, and memory are all `<20%` over 7 days) (`Verified (Official Provider Docs)`).
- **Indian Data Processing & Residency (`OP-R04`):** `India West (Mumbai)` (`ap-mumbai-1`) — India residency preserved (`Verified`).
- **App & Dependency Compatibility (`B5 Preliminary ARM64 Audit — Verified 17 Dec 2026`):**
  - **`backend/requirements.lock` (`31` pinned packages) & `backend/requirements-dev.lock` (`61` pinned packages):** Audited every direct & transitive package against PyPI for Python 3.11 `linux_aarch64` (`cp311`/`abi3`) and `none-any` wheels plus SHA-256 lockfile hashes:
    - **Missing `aarch64` / `any` wheels on PyPI:** **`0`** (`cffi==2.1.1`, `cryptography==51.0.1`, `psycopg==3.3.10`, `psycopg-binary==3.3.10`, `pydantic-core==2.50.5`, `pyjwt==2.15.1`, `fastapi==0.165.2`, `sqlalchemy==2.1.10`, `uvicorn==0.56.0`, `openpyxl==3.1.5`, `defusedxml==0.7.1`, `anyio==4.16.0` all present).
    - **Missing SHA-256 hashes in lockfiles:** **`0`** (`requirements.lock` and `requirements-dev.lock` already include the `aarch64` wheel hashes).
  - **`frontend/package-lock.json` (`71` entries):** Already locks `@rolldown/binding-linux-arm64-gnu`, `@typescript/typescript-linux-arm64`, and `lightningcss-linux-arm64-gnu`; built `dist/` assets are static and arch-independent.
  - **Distinction:** Preliminary wheel & lockfile hash availability is **`Verified`**, while **actual ARM64 Linux runtime acceptance** (live `pytest`, `uvicorn`, and `multiprocessing("spawn")` XLSX parser execution on `aarch64`) remains **`Pending`** until tested on an `ARM64` Linux host/container.
- **Security & Operational Risks:**
  - **Quota & Catalog (`Verified 17 Dec 2026` in `ap-mumbai-1` `AD-1`):** `standard-a1-core-count` (`2` available / `0` used), `standard-a1-memory-count` (`12` GB available / `0` used), `total-storage-gb` (`153` GB available / `47` GB used by `instance-20260729-1637`), `VM.Standard.A1.Flex` (`3.0 GHz Ampere® Altra™`), and `Canonical-Ubuntu-22.04-aarch64-2026.11.05-0` are all present.
  - **Physical Host Capacity (`Unverified`):** Quota availability does **not** prove physical host capacity in `ap-mumbai-1` `AD-1` until provisioning is separately authorized.
  - Idle reclaim policy requires active health/workload telemetry or accepting reclaim risk (`OP-R04`).
- **Migration Effort:** Low–Moderate (provision fresh Ubuntu 22.04 ARM64 VM in `nextrade-vcn` or dedicated subnet, harden via Phase 3F.4.2B runbook, verify ARM64 wheels). **Do not terminate `E2.1.Micro` first.**
- **Scalability:** High headroom (`12 GB RAM` vs `1 GB` — easily supports future Finance Intelligence Workforce).
- **Backup & Recovery:** Same `pg_dump` + encrypted off-box backup + OCI boot volume backup plan (`OP-R03`).

### Option 4 — Existing SanMitra Infrastructure Reuse (`D:\sanmitra_unified-Next` / `D:\SSDV`)
- **CPU, RAM, Storage:** Existing Render Starter service (`sanmitra-unified-next-staging-sg`): **`512 MB` RAM, `<1 CPU`, 1 worker** (`Verified (Repo: 26_...)`). `D:\SSDV` is a desktop Streamlit app (not cloud hosting).
- **Pricing, Taxes, Renewals, Commercial Use:** Potentially `₹0` incremental if co-hosted, **but operationally unsafe**; Vercel account confirmed **`Hobby` (`$0`, personal only — prohibits commercial SaaS)** (`Verified (Repo: 26_...)`).
- **Indian Data Processing & Residency (`OP-R04`):** Render service is in **`singapore`** — **violates India data processing residency** (`Verified (Repo: 26_...)`).
- **App & Dependency Compatibility:** **INCOMPATIBLE** for co-hosting (`fastapi 0.109.1` vs `0.165.2`, `SQLAlchemy 2.0.25` vs `2.1.10`, `HS256` vs `JWKS RS256/ES256`, `~304 MB` AgentCloud peak + `unified-Next` background workers inside `512 MB` = severe OOM risk to MitraBooks/LegalMitra/GruhaMitra/MandirMitra) (`Verified (Repo: 26_...)`).
- **Security & Operational Risks:** Cross-product blast radius & auth boundary risk — **Rejected for co-hosting** (`26_...`).
- **Migration / Scalability / Backups:** N/A (only DNS `sanmitratech.in` or separate Render account billing/admin reuse is relevant, not the `singapore` Starter container).

### Option 5 — Local Synthetic Staging (Founder's Windows Laptop — `16 GB` RAM)
- **CPU, RAM, Storage:** Windows workstation, `16 GB` total RAM, existing local Python 3.11 + Node + PostgreSQL (`Verified (Repo / Local Env)`).
- **Pricing, Taxes, Renewals, Commercial Use:** **`₹0`**; **not** for external customer pilot or commercial hosting (`Verified`).
- **Indian Data Processing & Residency:** Local India workstation (synthetic data only; **never** real customer data).
- **App & Dependency Compatibility:** `100%` verified (`158` backend, `10/10` frontend, `21/21` Phase 2 tests passing on `main`).
- **Security & Operational Risks:** Not internet-reachable, no live TLS/reverse-proxy/systemd/Linux `ufw` validation (`BA-P04` proxy, `IS-03`–`05`, `OPS-01`–`07` remain open until cloud staging).
- **Migration Effort:** Zero — **immediate Track B engine** while `OCI-F03` is resolved.
- **Scalability / Backups:** Local dev/test only; enables full `pg_dump`/restore rehearsal (`OP-R03` local portion).

### Option 6 — Hostinger India KVM VPS (Mumbai) *(Paid Contingency)*
- **CPU, RAM, Storage (`Verified (Official Provider Docs)`):**
  - **KVM 1:** `1` vCPU (AMD EPYC), `4 GB` RAM, `50 GB` NVMe, `4 TB` bandwidth.
  - **KVM 2:** `2` vCPU (AMD EPYC), `8 GB` RAM, `100 GB` NVMe, `8 TB` bandwidth.
- **Pricing, Taxes, Renewals, Commercial Use (`Verified (Official Provider Docs)`):**
  - **KVM 1:** `~₹599/mo` promo (24-mo upfront term) → **`~₹999/mo` standard renewal** (`+ 18% GST`).
  - **KVM 2:** `~₹779–₹799/mo` promo (24-mo upfront term) → **`~₹1,199/mo` standard renewal** (`+ 18% GST`). *(1-month/12-month terms carry higher per-month rates; verify exact checkout total before any spend.)* Commercial SaaS use allowed; full root Linux access.
- **Indian Data Processing & Residency (`OP-R04`):** **Mumbai datacenter** (India residency satisfied).
- **App & Dependency Compatibility:** Standard `x86_64` AMD EPYC Linux (Ubuntu 22.04/24.04) — **100% compatible** with existing lockfiles, Python 3.11, Caddy, PostgreSQL 16, and `multiprocessing("spawn")`.
- **Security & Operational Risks:** Paid upfront commitment for promotional pricing; requires full Linux/firewall/Caddy/backup hardening (`30_...` runbook).
- **Migration Effort:** Low (~half day using existing `systemd` + Caddy runbook).
- **Scalability:** Clean vertical upgrade (`KVM 1` → `KVM 2` → `KVM 4` 16 GB).
- **Backup & Recovery:** Provider snapshots (often weekly/paid daily) + automated `pg_dump` off-box backups (`OP-R03`).

### Option 7 — AWS Lightsail (`ap-south-1` Mumbai) *(Paid Contingency)*
- **CPU, RAM, Storage (`Verified (Official Provider Docs)`):**
  - `$5/mo` bundle: `1 GB` RAM, `1` vCPU, `40 GB` SSD, **`1 TB`** transfer in Mumbai *(half of global 2 TB allowance)*.
  - `$10–$12/mo` bundle: `2 GB` RAM, `1` vCPU, `60 GB` SSD, **`1.5 TB`** transfer in Mumbai.
  - `$20–$24/mo` bundle: `4 GB` RAM, `2` vCPU, `80 GB` SSD, **`2 TB`** transfer in Mumbai.
- **Pricing, Taxes, Renewals, Commercial Use (`Verified (Official Provider Docs)`):** Flat monthly USD billing (no long lock-in, **billing continues while Stopped** unless deleted) + **18% GST** on Indian accounts + `$0.13/GB` outbound overage in Mumbai. Commercial use permitted.
- **Indian Data Processing & Residency (`OP-R04`):** **`ap-south-1` (Mumbai)** — India residency satisfied.
- **App & Dependency Compatibility:** Standard `x86_64` Linux (`100%` compatible); `2 GB` (`$10–$12/mo`) or `4 GB` (`$20–$24/mo`) recommended over `1 GB` for headroom.
- **Security & Operational Risks:** USD exchange-rate variance + bandwidth overage risk if unmonitored + half data-transfer cap in `ap-south-1`.
- **Migration Effort:** Low (same `systemd` + Caddy runbook).
- **Scalability:** Snapshot → upgrade to larger bundle; easy migration to EC2/RDS later.
- **Backup & Recovery:** Built-in Lightsail snapshots (`$0.05/GB-mo`) + `pg_dump` off-box (`OP-R03`).

---

## 3. Side-by-Side Comparison Matrix

| Option | Compute / RAM | Est. Cost (+Tax) | India Residency | Compatibility | Risk / Blocker | Priority |
|---|---|---|---|---|---|---|
| **1. Existing OCI E2.1.Micro** | 1/8 OCPU / 1 GB | **₹0** (Always Free) | Yes (`ap-mumbai-1`) | `x86_64` (tight RAM) | **`OCI-F03` Out of capacity**; no SLA | **Preserve** |
| **2. Oracle Free Tier Support** | N/A | **₹0** | Yes | N/A | Community only; slow SLA | **Parallel (48h)** |
| **3. OCI Ampere A1 Flex** | Up to 2 OCPU / 12 GB | **₹0** (Always Free) | Yes (`ap-mumbai-1`) | `ARM64` (*verify*) | Capacity **unverified**; 7d idle reclaim | **First Cloud Alt** |
| **4. Existing SanMitra Render** | <1 CPU / 512 MB | ₹0 (co-host) | **No (`singapore`)** | **Incompatible** | OOM / auth / blast-radius risk | **Reject Co-host** |
| **5. Local Windows Laptop** | Local 16 GB | **₹0** | Local only | `100%` verified | Dev/staging only (not public) | **Immediate Track B** |
| **6. Hostinger India KVM 1/2** | 1–2 vCPU / 4–8 GB | ~₹599–₹799/mo* +18% GST | Yes (Mumbai) | `x86_64` (`100%`) | 24-mo upfront for promo; higher renewal | **Paid Fallback A** |
| **7. AWS Lightsail Mumbai** | 1–2 vCPU / 2–4 GB | \$10–\$24/mo +18% GST | Yes (`ap-south-1`) | `x86_64` (`100%`) | USD billing; half Mumbai transfer cap | **Paid Fallback B** |

---

## 4. Recommended Verification Method for Ampere A1 (`Open` — Requires Separate Authorization)
- **Do NOT provision Ampere A1 yet.** If authorized later, run a single read-only capacity/shape/quota check in OCI Cloud Shell (`oci compute shape list` + `oci limits value list` for `standard-a1-core-count` and `standard-a1-memory-in-gbs` in `ap-mumbai-1`), and test `pip install --dry-run` / `manylinux_aarch64` wheel availability before any provisioning.

---

## 5. Read-Only Assessment: Exclusive Reuse of `nextrade-vcn` for AgentCloud

*(Empirically verified via read-only OCI Cloud Shell checks on 17 December 2026; NexTrade no longer uses OCI.)*

### 5.1 What Was Verified & Can Be Reused (`₹0`)
| OCI Resource | Empirically Verified State (`ap-mumbai-1`) | Reuse Verdict | Notes |
|---|---|---|---|
| **`nextrade-vcn`** | `AVAILABLE`, CIDR `10.0.0.0/16`, DNS label `nextradevcn` | **Yes (`₹0`)** | Reusing it avoids creating another VCN. |
| **`public subnet-nextrade-vcn`** | `AVAILABLE`, CIDR `10.0.0.0/24`, `prohibitPublic: false`; **1 attached IP** (`10.0.0.97` → `instance-20260729-1637`) | **Yes (`₹0`)** | Verified via `private-ip list` in `jayamurli1954 (root)` *(other compartments / non-IP resources not enumerated)* |
| **`private subnet-nextrade-vcn`** | `AVAILABLE`, CIDR `10.0.1.0/24`, `prohibitPublic: true`; **0 attached IPs** | **Yes (`₹0`)** | Empty per `private-ip list` in `jayamurli1954 (root)` |
| **`Internet gateway-nextrade-vcn`** | `AVAILABLE`, `enabled: true` | **Yes (`₹0`)** | Confirmed enabled in `ap-mumbai-1` |
| **`default route table for nextrade-vcn`** | Routes `0.0.0.0/0` (`CIDR_BLOCK`) | **Conditional Yes** | `network-entity-id` target was not printed in the `route-table list` query; confirm `0.0.0.0/0` targets `Internet gateway-nextrade-vcn` (read-only) before launch |
| **`Default Security List for nextrade-vcn`** | Egress `0.0.0.0/0` (`all`); Ingress `TCP 22` from `0.0.0.0/0` (`OCI-F01`), `ICMP` only (no `80`/`443`) | **Yes, after hardening** | Safe to narrow `TCP 22` to Founder IP `/32` in Phase 3F.4.2B because zero other resources depend on it. |
| **Network Security Groups (NSGs)** | **None (`0`)** | **Optional** | Can add a dedicated NSG or harden the default Security List directly. |

### 5.2 Eligibility of Proposed `2 OCPU / 12 GB` ARM64 (`VM.Standard.A1.Flex`) Inside `nextrade-vcn`
- **Quota & Storage Eligibility (`Verified`):** `standard-a1-core-count` (`2` available, `0` used), `standard-a1-memory-count` (`12` GB available, `0` used), and `total-storage-gb` (`153` GB available out of `200` GB after `47` GB used by `instance-20260729-1637`) **all support** a `2 OCPU / 12 GB RAM` `VM.Standard.A1.Flex` instance with a `50 GB` boot volume at `₹0` Always Free while preserving `instance-20260729-1637` (`Stopped`).
- **Scope of Dependency Inspection (`Verified`):**
  - **Compartment inspected:** `jayamurli1954 (root)` in `ap-mumbai-1` only.
  - **Resource types inspected:** `compute instance list`, `network vcn list`, `network subnet list`, `network private-ip list` (both subnets), `network internet-gateway list`, `network route-table list`, `network security-list list`, `network nsg list`, `bv boot-volume list`, and `bv volume list`.
  - **Not separately enumerated:** Other compartments (if any) and non-VNIC/non-compute resources (e.g., DNS zones, load balancers, DB systems) — though Founder confirmed NexTrade is no longer using OCI.

### 5.3 Feasibility of Renaming `nextrade-vcn` → `sanmitra-agentcloud-vcn`
- **Display Name (`nextrade-vcn` → `sanmitra-agentcloud-vcn`):** **Fully feasible in-place with zero downtime.** Updating the OCI resource `display-name` does **not** recreate the VCN, does **not** change OCIDs, and does **not** interrupt traffic or VNICs.
- **DNS Label (`*.oraclevcn.com` internal FQDN):** **Immutable after VCN creation.** Even after renaming the display name to `sanmitra-agentcloud-vcn`, internal VCN DNS hostnames will still include the original DNS label (`nextradevcn.oraclevcn.com`). For a single-VM deployment this has zero functional impact.
- **Action:** **Do not rename now** (read-only authorization only; defer rename until dependency verification and explicit Founder approval).

### 5.4 Read-Only Verification Commands (OCI Cloud Shell — Optional, Zero Changes)
```bash
# 1. List all VCNs, subnets, IGWs, route tables, and private IPs in nextrade-vcn (read-only)
oci network vcn list --compartment-id "$OCI_TENANCY" --region ap-mumbai-1 --query 'data[].{name:"display-name",cidr:"cidr-block",dns:"dns-label",state:"lifecycle-state"}'
VCN_OCID=$(oci network vcn list --compartment-id "$OCI_TENANCY" --region ap-mumbai-1 --display-name "nextrade-vcn" --query 'data[0].id' --raw-output)
oci network internet-gateway list --compartment-id "$OCI_TENANCY" --vcn-id "$VCN_OCID" --region ap-mumbai-1 --query 'data[].{name:"display-name",enabled:"is-enabled",state:"lifecycle-state"}'
oci network route-table list --compartment-id "$OCI_TENANCY" --vcn-id "$VCN_OCID" --region ap-mumbai-1 --query 'data[].{name:"display-name",rules:"route-rules"}'
oci network subnet list --compartment-id "$OCI_TENANCY" --vcn-id "$VCN_OCID" --region ap-mumbai-1 --query 'data[].{name:"display-name",cidr:"cidr-block",prohibitPublic:"prohibit-public-ip-on-vnic"}'

# 2. Check Always Free Ampere A1 & Block Volume limits/usage in ap-mumbai-1 AD-1 (read-only)
oci limits value list --compartment-id "$OCI_TENANCY" --service-name compute --scope-type AD --availability-domain "ZTkQ:AP-MUMBAI-1-AD-1" --region ap-mumbai-1 --query 'data[?contains(name, `a1`)].{name:name,limit:"value"}'
oci limits resource-availability get --compartment-id "$OCI_TENANCY" --service-name compute --limit-name standard-a1-core-count --availability-domain "ZTkQ:AP-MUMBAI-1-AD-1" --region ap-mumbai-1
oci limits resource-availability get --compartment-id "$OCI_TENANCY" --service-name compute --limit-name standard-a1-memory-in-gbs --availability-domain "ZTkQ:AP-MUMBAI-1-AD-1" --region ap-mumbai-1
```

