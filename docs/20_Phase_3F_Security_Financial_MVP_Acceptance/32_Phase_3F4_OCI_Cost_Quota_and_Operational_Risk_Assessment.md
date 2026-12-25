# Phase 3F.4.1 — OCI Cost, Quota & Operational Risk Assessment

- **Status:** `Documentation verified only` (official OCI Always Free & Supabase pricing checked 15 December 2026 — **not confirmed invoices**)
- **Additional Expenditure:** `₹0 / $0` (no PAYG conversion, no subscriptions, no provisioning)

---

## 1. Official OCI Always Free Quotas & Potential Charges

| Resource | Official Always Free Quota | Potential Overage / Caveat |
|---|---|---|
| **Compute (`VM.Standard.E2.1.Micro`)** | Up to **2 instances** in home region (`1/8 OCPU` burstable baseline, `1 GB` RAM each) | Beyond 2 instances or larger shapes = billed at PAYG rates |
| **Compute (`VM.Standard.A1.Flex`, future)** | Up to **2 OCPUs / 12 GB RAM** pool (adjusted from 4/24 in mid-2026); **coexists** with `E2.1.Micro` | `Out of capacity` common in `ap-mumbai-1`; exceeding pool = billed |
| **Boot / Block Volumes** | **200 GB** total across tenancy (`47 GB` min boot volume per VM) | Snapshots/backups or >200 GB = billed |
| **Public IPv4** | Ephemeral/reserved public IP for Always Free compute included | Unattached reserved IPs or extra LBs may incur charges — verify in Console |
| **Data Transfer (egress)** | **10 TB / month** outbound public egress free; ingress free | Unlikely to exceed for SME CFO MVP; overages billed per GB |
| **Monitoring / Logs** | Basic OCI metrics free; `journald` local rotation free | Paid OCI Logging/APM add-ons not required for MVP |

---

## 2. Full Stack Monthly Cost Baseline (OCI Replaces Render Standard)

| Line Item | Synthetic Staging | Controlled Customer Pilot (≤5 Businesses) |
|---|---:|---:|
| **OCI `E2.1.Micro` VM (`ap-mumbai-1`)** | **`$0/mo`** | **`$0/mo`** *(Always Free quota)* |
| **OCI Boot Volume (`47 GB` of `200 GB` pool)** | `$0/mo` | `$0/mo` |
| **OCI Public IP & Egress (`<10 TB/mo`)** | `$0/mo` | `$0/mo` |
| **Frontend (Caddy on OCI VM)** | **`$0/mo`** | **`$0/mo`** *(replaces Vercel Hobby)* |
| **Supabase (`ap-south-1`, Auth + PG 16)** | `$0/mo` (Free, synthetic only) | **`$25/mo`** *(Pro — no pause, 7d daily backups)* |
| **Resend SMTP** | `$0/mo` (`100/day`) | `$0/mo` (`100/day`) |
| **Domain & DNS (`sanmitratech.in`)** | Existing (`$0` incremental) | Existing (`$0` incremental) |
| **Backup Storage (extra off-host)** | `$0` (manual synthetic) | `$0–$2/mo` (small `<1 GB` encrypted archive) |
| **Subtotal (pre-tax)** | **`₹0 / $0`** | **`~$25–$27/mo` (~₹2,150–₹2,380/mo)** |
| **Est. 18% GST + FX (~3%) + 15% Buffer** | `$0` | `~$9/mo` (~₹770/mo) |
| **Total Planning Estimate** | **`₹0 / $0`** | **`~$34–$36/mo` (~₹2,920–₹3,150/mo)** |

> **Comparison vs Earlier Render-Based Proposal:** `$70/mo` (Render Standard + Vercel Pro + Supabase Pro + GST/buffer) → **`~$25/mo` pre-tax (`~$34/mo` w/ GST/FX/buffer)**. Illustrative only until invoiced.

---

## 3. Operational Risks & Honest Limitations

| Risk | Impact | Mitigation |
|---|---|---|
| **Always Free idle reclamation** | VM reclaimed if 95th-percentile CPU, network, AND memory (A1) are all `<20%` for **7 continuous days** | Monitor health; upgrade to PAYG **only with separate Founder approval** *(note: PAYG reduces abrupt free-tier termination risk but does **not** guarantee zero reclamation or SLA!)* |
| **No SLA on Always Free** | Best-effort availability & host maintenance | Document pilot SLA honestly; maintain verified Supabase backups + reproducible rebuild runbook (`30`) |
| **Regional capacity (`A1.Flex`)** | `Out of capacity` in `ap-mumbai-1` | Keep existing `E2.1.Micro` intact; never delete it to gamble on A1 availability |
| **Self-managed Linux VM** | Unpatched OS / misconfigured `ufw` exposes API | Strict runbook (`30`): key-only SSH, restricted IP, `unattended-upgrades`, loopback FastAPI |
| **India residency (`OP-R04`)** | VM & DB in Mumbai do **not** guarantee 100% India-only processing | Keep **`OP-R04` open** until SMTP (Resend), CDN (if added), telemetry, backups, support access, and subprocessors are verified |

- **Confirmed Tenancy Status (15 December 2026):** Always Free Tier (**not PAYG**); `instance-20260729-1637` (`AD-1`, `FD-1`, `ap-mumbai-1`) confirmed exclusively available for AgentCloud. Idle-reclamation policy remains active.
