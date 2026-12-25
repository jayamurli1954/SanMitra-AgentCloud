# Phase 3F.4 — Pre-Launch Security Gate Proposal (`OCI-F01`)

- **Status:** `Stage C Verified — Network Ingress Hardened (OCI-F01 Network Gate Closed; OS SSH Auth Remains Post-Launch Gate)`
- **Date:** 17 December 2026
- **Target Resource:** `Default Security List for nextrade-vcn` (`nextrade-vcn`, `ap-mumbai-1`)
- **Objective:** Remediate **`OCI-F01`** (`TCP 22` open to `0.0.0.0/0`) **before** launching `sanmitra-agentcloud-01`.
- **Sanitization:** Founder public IPv4 (`<FOUNDER_PUBLIC_IP>/32`) and all OCI OCIDs are redacted from repository documentation.

---

## 1. Why Pre-Launch Hardening Is Required
1. **Additive Rule Behavior:** In OCI, Security Lists and Network Security Groups (NSGs) are **additive** (union of all allow rules). Adding a restrictive NSG to `sanmitra-agentcloud-01` **will not override** `0.0.0.0/0 TCP 22` on `Default Security List for nextrade-vcn`.
2. **Zero Shared Dependencies (`Verified`):** `private-ip list` across both subnets of `nextrade-vcn` confirmed only `1` VNIC (`10.0.0.97` → `instance-20260729-1637`, `Stopped`), and the Founder confirmed NexTrade no longer uses OCI. Therefore, `Default Security List for nextrade-vcn` can be narrowed directly without breaking other services.
3. **Ports `80` & `443` Stay Closed:** Keep HTTP (`80`) and HTTPS (`443`) **closed** until a separately authorized deployment phase installs and configures Caddy.

---

## 2. Before vs. After Ingress Rules (`Default Security List for nextrade-vcn`)

| Rule | Current (`Before`) | Proposed (`After`) | Rationale |
|---|---|---|---|
| **SSH (`TCP 22`)** | Source: **`0.0.0.0/0`**, Proto: `TCP (6)`, Dest Port: `22` | Source: **`<FOUNDER_PUBLIC_IP>/32`**, Proto: `TCP (6)`, Dest Port: `22` | Eliminates global internet SSH exposure (`OCI-F01`) while allowing Founder key-only SSH |
| **ICMP Path MTU** | Source: `0.0.0.0/0`, Proto: `ICMP (1)`, Type `3`, Code `4` | **Unchanged** | Preserves Path MTU Discovery |
| **ICMP VCN** | Source: `10.0.0.0/16`, Proto: `ICMP (1)`, Type `3` | **Unchanged** | Preserves internal VCN diagnostics |
| **HTTP / HTTPS (`80`/`443`)** | Not present | **Not added** | Remains closed until Caddy deployment authorization |
| **Egress** | Dest: `0.0.0.0/0`, Proto: `All` | **Unchanged** | Preserves outbound `apt`, PyPI, TLS, and OS updates |

- **OS SSH Auth Distinction:** Restricting network ingress to `<FOUNDER_PUBLIC_IP>/32` does **not** enforce key-only SSH authentication; `sshd_config` (`PasswordAuthentication no`, `PermitRootLogin no`) must still be verified inside Ubuntu after provisioning.
- **Full Pre-Change Snapshot Required:** Capture the complete existing Security List ingress/egress configuration (including `is-stateless`, port ranges, ICMP types/codes) before modifying any rule.

---

## 3. Dynamic IP Change & Recovery Procedure
If the Founder's ISP assigns a new public IPv4 address (`<NEW_PUBLIC_IP>/32`) and SSH times out:
1. Check current public IP from the Founder's Windows workstation (`curl.exe -s https://api.ipify.org` or `Invoke-RestMethod https://api.ipify.org`).
2. Log in to **Oracle Cloud Console** (`ap-mumbai-1`) → **Networking → Virtual Cloud Networks → `nextrade-vcn` → Security Lists → `Default Security List for nextrade-vcn`**.
3. Edit the `TCP 22` ingress rule Source CIDR from `<OLD_PUBLIC_IP>/32` to **`<NEW_PUBLIC_IP>/32`** (never `0.0.0.0/0`) and save.
- **Impact on `instance-20260729-1637` (`Stopped`):** Safe — it remains `Stopped` and unused; if ever started later, it would simply inherit the safer `<FOUNDER_PUBLIC_IP>/32` SSH allowlist.
- *(Fallback if Console access is fine but SSH still fails)*: **OCI Run Command** and **Console Connection** are *potential* recovery paths (not yet verified operational on a running host); never reopen `0.0.0.0/0` or add an ISP `/24` range.

---

## 4. Targeted Rollback Procedure
If an unexpected issue blocks legitimate administrative access during launch verification:
1. In **OCI Console → `Default Security List for nextrade-vcn`**, verify `<FOUNDER_PUBLIC_IP>/32` matches `Invoke-RestMethod https://api.ipify.org` from the Windows workstation and check for ISP IP rotation.
2. Only under explicit Founder approval for an emergency recovery window, update the rule to the **new single verified `/32` IPv4 address** (retain individual `/32` addresses only — never `/24` and never `0.0.0.0/0`).

---

## 5. Stage C Post-Change Verification Evidence (17 December 2026)

- **Stage A Prechecks (`Verified`):**
  - `default route table for nextrade-vcn` `0.0.0.0/0` `network-entity-id` matches `Internet gateway-nextrade-vcn` (`TRUE`).
  - `public subnet-nextrade-vcn` uses `default route table for nextrade-vcn` (`TRUE`) and `Default Security List for nextrade-vcn` (`TRUE`).
  - `0` NSGs in `nextrade-vcn`.
- **Stage B Change Applied (`Verified` via `oci network security-list get`):**
  - `ingress[0]`: `protocol: "6"` (`TCP`), `destination-port-range: 22-22`, `is-stateless: false`, **`source: "<FOUNDER_PUBLIC_IP>/32"`** (`0.0.0.0/0` SSH removed).
  - `ingress[1]` (`ICMP 3,4` from `0.0.0.0/0`), `ingress[2]` (`ICMP 3` from `10.0.0.0/16`), and `egress[0]` (`0.0.0.0/0` `all`) preserved unchanged.
  - Ports `80` and `443` remain closed.
- **Preserved VM State (`Verified` via `oci compute instance list`):** `instance-20260729-1637` (`VM.Standard.E2.1.Micro`) remains **`STOPPED`** (`₹0` additional expenditure).
- **Acceptance Boundary:** **Network ingress hardening is complete (`OCI-F01` network gate closed)**, whereas **OS-level SSH authentication** (`PasswordAuthentication no`, `PermitRootLogin no`) remains **Pending** until `sanmitra-agentcloud-01` is separately authorized, launched, and inspected.
