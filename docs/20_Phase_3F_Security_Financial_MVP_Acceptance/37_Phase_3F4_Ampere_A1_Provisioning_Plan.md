# Phase 3F.4 — Controlled Ampere A1 Provisioning Plan (`sanmitra-agentcloud-01`)

- **Status:** `Launch Attempt Blocked — Out of capacity for VM.Standard.A1.Flex in ap-mumbai-1 AD-1 (Single Attempt, Zero Partial Resources)`
- **Date:** 17 December 2026
- **Target Incremental Expenditure:** `₹0 / $0` (Always Free Tier only; no PAYG upgrade)
- **Pre-Launch Security Gate:** **`38_Phase_3F4_PreLaunch_Security_Gate_OCI_F01.md`** completed (`TCP 22` restricted to `<FOUNDER_PUBLIC_IP>/32`).

---

## 1. Proposed Instance Specification

| Parameter | Proposed Value | Verification / Cost Status |
|---|---|---|
| **Instance Name** | `sanmitra-agentcloud-01` | Proposed |
| **Compartment** | `jayamurli1954 (root)` | Home compartment |
| **Region** | `India West (Mumbai)` (`ap-mumbai-1`) | Home Region (`Verified`: required for Always Free) |
| **Availability Domain** | `AD-1` (`ZTkQ:AP-MUMBAI-1-AD-1`) | `ap-mumbai-1` is a 1-AD region |
| **Shape** | `VM.Standard.A1.Flex` (`3.0 GHz Ampere® Altra™`, `ARM64`) | `Verified` in `ap-mumbai-1` catalog; host capacity **`Unverified`** |
| **OCPUs** | `2` | Within `2` OCPU Always Free limit (`Verified`: `2` available) |
| **RAM** | `12 GB` | Within `12 GB` Always Free limit (`Verified`: `12 GB` available) |
| **Image** | `Canonical-Ubuntu-22.04-aarch64-2026.11.05-0` | Official Canonical Ubuntu 22.04 LTS `aarch64` platform image (`₹0`, Always Free eligible) |
| **Boot Volume** | `50 GB`, default **Balanced (`10 VPUs/GB`)** | Fits within `153 GB` remaining Always Free block storage (`47 GB` used by `instance-20260729-1637`) |
| **VCN / Subnet** | `nextrade-vcn` / `public subnet-nextrade-vcn` (`10.0.0.0/24`) | `Verified` reusable at `₹0` |
| **Public IPv4** | **Ephemeral Public IPv4** (`Assign a public IPv4 address`) | `₹0` (do **not** select Reserved Public IPv4 or Paid Load Balancer) |
| **SSH Authentication** | Existing prepared AgentCloud Ed25519 public key (`SHA256:tDnnChjcQtdg86PakzX4X8wl0J6MG8KC36hQWy4ybrc`) | Paste `.pub` line only (`oci_agentcloud_ed25519.pub`) |

---

## 2. Chargeable-Option & Always Free Eligibility Checklist

Before clicking **Create** (when separately authorized), verify every item below in the OCI Console Create Instance form:

1. **Always Free Eligible Badges:** Confirm **`Always Free-eligible`** appears on both the `VM.Standard.A1.Flex` shape and the `Canonical Ubuntu 22.04 aarch64` image.
2. **Boot Volume Performance:** Leave at default **`10 VPUs/GB` (Balanced)** (`50 GB` custom size). Do **not** enable Higher Performance (`20+ VPUs/GB`) or Ultra High Performance, and do **not** attach extra Block Volumes.
3. **In-transit Encryption & Shielded Instance:** Keep standard defaults (in-transit encryption `Enabled` if Always Free; do **not** add paid add-ons like OS Management Hub, Vulnerability Scanning, or Bastion unless verified `₹0`).
4. **Oracle Cloud Agent:** Keep **Compute Instance Run Command** and **Compute Instance Monitoring** at default `Enabled` (`₹0`).
5. **Network & IP:** Attach to `nextrade-vcn` → `public subnet-nextrade-vcn` with **Assign a public IPv4 address** (ephemeral). Verify **`default route table for nextrade-vcn`** `network-entity-id` points to **`Internet gateway-nextrade-vcn`** (read-only check) before launch.
6. **Projected Tenancy Always Free Totals After Launch:**
   - **Ampere A1 OCPUs:** `2 / 2` (`0` remaining)
   - **Ampere A1 RAM:** `12 / 12 GB` (`0` remaining)
   - **AMD E2.1.Micro:** `1 / 2` (`instance-20260729-1637` preserved `Stopped`)
   - **Total Block Storage:** `97 / 200 GB` (`47 GB` existing + `50 GB` new; `103 GB` remaining)
   - **Estimated Monthly Cost:** **`₹0 / $0`** (zero SLA; subject to OCI 7-day idle reclaim policy)

---

## 3. Exact OCI Console Launch Procedure *(Do Not Execute Yet)*

1. Confirm **`38_Phase_3F4_PreLaunch_Security_Gate_OCI_F01.md`** has been executed and `TCP 22` is restricted to Founder IP `/32`.
2. Open **OCI Console (`India West (Mumbai)`) → Compute → Instances → Create instance**.
3. Set **Name** = `sanmitra-agentcloud-01`, **Compartment** = `jayamurli1954 (root)`.
4. **Placement:** `AD-1`.
5. **Image:** Click **Change image** → **Canonical Ubuntu** → **22.04** (`Canonical-Ubuntu-22.04-aarch64-2026.11.05-0`).
6. **Shape:** Click **Change shape** → **Ampere** → `VM.Standard.A1.Flex` → **OCPUs = `2`**, **Memory = `12 GB`**.
7. **Networking:** Select `nextrade-vcn` → `public subnet-nextrade-vcn` → **Assign a public IPv4 address**.
8. **Add SSH keys:** Select **Paste public keys** and paste **only** the `.pub` line from `C:\Users\Muralidhar\.ssh\oci_agentcloud_ed25519.pub`.
9. **Boot volume:** Check **Specify a custom boot volume size** → **`50` GB** (leave VPU at default `10`).
10. Click **Create** **once only** (no automated retry loops if `Out of host capacity.` is returned).
11. If `PROVISIONING` → `RUNNING`: record Public IP, test key-only SSH from Founder IP (`ssh -i C:\Users\Muralidhar\.ssh\oci_agentcloud_ed25519 ubuntu@<PUBLIC_IP>`), and complete **Phase 3F.4.2A Linux Baseline Inspection** before any deployment.

---

## 4. Single Controlled Launch Outcome (17 December 2026)

- **Attempt Time:** `~12:49 IST` (`~07:19 UTC`), **1 attempt only** (no automated retries).
- **Exact OCI Console Error:**
  > `API Error — Out of capacity for shape VM.Standard.A1.Flex in availability domain AD-1.`
- **Post-Failure Read-Only Verification (`oci compute instance list` & `oci bv boot-volume list`):**
  - **Partial instances created:** `0` (`instance-20260729-1637` `VM.Standard.E2.1.Micro` remains `STOPPED`).
  - **Partial boot volumes created:** `0` (`instance-20260729-1637 (Boot Volume)` `47 GB` `AVAILABLE` only).
  - **Additional expenditure:** `₹0 / $0`.
- **Conclusion:** In `ap-mumbai-1` (1-AD region, `AD-1`), **both** Always Free shapes (`VM.Standard.E2.1.Micro` and `VM.Standard.A1.Flex` `2 OCPU / 12 GB`) are empirically reporting physical host capacity exhaustion on 17 December 2026. Preserving `instance-20260729-1637` (`Stopped`) and `nextrade-vcn` (`TCP 22` hardened); halting further OCI launch attempts pending independent ChatGPT review of contingency hosting options (Report `35`) while proceeding with **Track B** local implementation on an isolated branch.
