# Phase 3F.4 — Pre-Launch Security Gate Proposal (`OCI-F01`)

- **Status:** `Proposed — Pre-Launch Network Hardening Plan (NOT Executed; Zero Network Mutations Made)`
- **Date:** 17 December 2026
- **Target Resource:** `Default Security List for nextrade-vcn` (`nextrade-vcn`, `ap-mumbai-1`)
- **Objective:** Remediate **`OCI-F01`** (`TCP 22` open to `0.0.0.0/0`) **before** launching `sanmitra-agentcloud-01`, rather than after launch.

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

- **Impact on `instance-20260729-1637` (`Stopped`):** Safe — it remains `Stopped` and unused; if ever started later, it would simply inherit the safer `<FOUNDER_PUBLIC_IP>/32` SSH allowlist.

---

## 3. Dynamic IP Change & Recovery Procedure
If the Founder's ISP assigns a new public IPv4 address (`<NEW_PUBLIC_IP>/32`) and SSH times out:
1. Check current public IP from the Founder's Windows workstation (`curl.exe -s https://api.ipify.org` or `Invoke-RestMethod https://api.ipify.org`).
2. Log in to **Oracle Cloud Console** (`ap-mumbai-1`) → **Networking → Virtual Cloud Networks → `nextrade-vcn` → Security Lists → `Default Security List for nextrade-vcn`**.
3. Edit the `TCP 22` ingress rule Source CIDR from `<OLD_PUBLIC_IP>/32` to **`<NEW_PUBLIC_IP>/32`** (never `0.0.0.0/0`) and save.
4. *(Fallback if Console access is fine but SSH still fails)*: Use **OCI Run Command** or **Console Connection** (never reopen `0.0.0.0/0`).

---

## 4. Targeted Rollback Procedure
If an unexpected issue blocks legitimate administrative access during launch verification:
1. In **OCI Console → `Default Security List for nextrade-vcn`**, verify `<FOUNDER_PUBLIC_IP>/32` matches `Invoke-RestMethod https://api.ipify.org` and check for ISP CG-NAT / VPN changes.
2. Only if strictly necessary for an emergency recovery window, temporarily add a secondary `/32` or narrow ISP `/24` rule under explicit Founder approval, complete recovery, and immediately revert to `<FOUNDER_PUBLIC_IP>/32`.
