# Phase 3F.4.2A — OCI Instance Inspection & Baseline Report

- **Status:** `Stage 2B.1 Blocked (OCI-F03 Root Cause Identified) — 500 InternalError: Out of host capacity. in ap-mumbai-1 AD-1 for VM.Standard.E2.1.Micro`
- **Date:** 15–17 December 2026
- **Additional Expenditure:** `₹0 / $0`
- **VM remains `Stopped`; no retries executed, no Run Command executed, no SSH key installed, no Console Connection created, no OCI/VCN/NSG/IAM changes made, no private key or passphrase displayed, uploaded, or committed.**

---

## 1. Closed Founder Confirmations

| Parameter | Confirmed Value |
|---|---|
| OCI Tenancy | `jayamurli1954` |
| Subscription | **Always Free Tier (NOT PAYG)** |
| Region / AD / FD | `India West (Mumbai)` (`ap-mumbai-1`), `AD-1`, `FD-1` |
| Instance | `instance-20260729-1637` (`Stopped`, `Always Free`) |
| Shape / RAM / Arch | `VM.Standard.E2.1.Micro` (`1/8 OCPU` burstable baseline), `1 GB`, `x86_64` |
| Operating System | `Canonical Ubuntu 22.04` (`2026.07.17-0`) |
| VCN | `nextrade-vcn` *(verify shared rules before any edit)* |
| Exclusive AgentCloud Use | **Confirmed** (not required for NexTrade) |

---

## 2. Local Workstation Pre-Flight Check (15 December 2026)

| Check | Result |
|---|---|
| `oci` CLI (`Get-Command oci`) | **Not installed** (not authorized to install) |
| `ssh` client (`Get-Command ssh`) | Present (`C:\Windows\System32\OpenSSH\ssh.exe`, `OpenSSH_for_Windows_9.5p2, LibreSSL 3.8.2`) |
| `ssh-keygen` (`Get-Command ssh-keygen`) | Present (`C:\Windows\System32\OpenSSH\ssh-keygen.exe`) |
| `~/.ssh/` contents | `known_hosts`, `known_hosts.old` only — **no existing private key file** |
| Target key paths (`oci_agentcloud_ed25519` / `.pub`) | **Generated (15 Dec 2026)** — private key `484` bytes (passphrase-protected by Founder locally, never read/displayed); public key `.pub` verified |
| Private key NTFS ACL (`icacls`) | **Restricted to `DESKTOP-47ETMK8\Muralidhar:(F)` only** (inheritance removed; `BUILTIN\Administrators` and `NT AUTHORITY\SYSTEM` removed) |
| Public key SHA-256 fingerprint | `SHA256:tDnnChjcQtdg86PakzX4X8wl0J6MG8KC36hQWy4ybrc` (`ED25519`, comment `sanmitra-agentcloud-oci-2026-12-15`) |
| Current Windows user | `DESKTOP-47ETMK8\Muralidhar` |
| `~/Downloads`, `~/Documents`, `~/Desktop`, `~/.oci` (`*ssh*`, `*.key`, `*.pem`) | **No prior OCI SSH private key found** |

Stage 1 key generation was executed interactively by the Founder with a passphrase entered directly in the local terminal. No VM startup, no SSH connection, and no OCI changes were performed.

---

## 2B. Stage 2A Read-Only OCI Console Inspection (15 December 2026 — VM Still Stopped)

| Check | Observed Value |
|---|---|
| Account Tier Banner | **Free Tier account** (confirmed NOT PAYG) |
| Instance State | **Stopped** (`Instance access: The instance must be running before you can connect to it.`) |
| Launched | `Jul 29, 2026, 11:37:52 UTC` |
| Launch Options | `PARAVIRTUALIZED` (NIC, remote data volume, boot volume), `UEFI_64`, in-transit encryption `Enabled`, Secure Boot / Measured Boot / TPM / Confidential computing `Disabled` |
| Primary VNIC | Public IPv4 assigned (masked), Private IPv4 assigned (masked), `public subnet-nextrade-vcn`, `default route table for nextrade-vcn`, Private DNS `Enable` |
| Network Security Groups (NSGs) | **None (`—`)** — inbound traffic governed by subnet Security List + OS firewall |
| Subnet Security List Ingress Rules | `TCP 22` from **`0.0.0.0/0`** (open internet — see **`OCI-F01`** below); `ICMP 3,4` from `0.0.0.0/0`; `ICMP 3` from `10.0.0.0/16`; **no `80`/`443` ingress yet** |
| Oracle Cloud Agent (`Run Command`) | Toggled **`Enabled`**, current status **`—`**, message: `Plugin Compute Instance Run Command not present for instance ...` *(OCID redacted)* — see **`OCI-F02`** below |
| Other Enabled Agent Plugins | `Custom Logs Monitoring`, `Compute Instance Monitoring`, `Cloud Guard Workload Protection` — all `Invalid` (`Stale plugin data, generated more than 500 min back.`) while Stopped |
| Agent Page 2 (items 11–12 of 12) | `Block Volume Management`: **`Disabled`**; `Bastion`: **`Disabled`**; `Run command` list: `There are no run commands for this instance.` |
| Shared VCN / Subnet Dependencies (`nextrade-vcn`) | `Compute → Instances` in `jayamurli1954 (root)` shows **1 instance only**: `instance-20260729-1637` (`Always Free`, `Stopped`). *(Other non-compute resources or other compartments not yet checked; do not modify `nextrade-vcn` Security List until Phase 3F.4.2B.)* |
| Console Connection (`OS Management` tab) | **`This instance does not have a console connection.`** (`Create local connection` button available; `Launch Cloud Shell connection` disabled. **Not created** during Stage 2B.1.) |

> **No VM started, no Security List/NSG modified, no keys altered.** All OCIDs and IP addresses intentionally omitted from this report.

---

## 2C. Security Findings & Pre-Start Risk Assessment (Stage 2B.1)

| Finding ID | Severity | Description | Status / Required Remediation |
|---|---|---|---|
| **`OCI-F01`** | **High (pre-hardening)** | Subnet default Security List permits `TCP 22` (SSH) from `0.0.0.0/0` (entire internet). No NSGs are attached. | **Open.** *Correction from Stage 2A note:* **OCI Security Lists and NSGs are additive** (union of all allow rules). Adding a restrictive NSG **will NOT override** a permissive subnet Security List rule. Remediation in Phase 3F.4.2B must either: (a) narrow the subnet Security List **only after** confirming no other resources depend on it, or (b) move the instance to a dedicated subnet with a dedicated restricted Security List / NSG, plus configure host-level `ufw` inside Ubuntu. |
| **`OCI-F02`** | **Medium (recovery blocker)** | `Compute Instance Run Command` is toggled `Enabled` in metadata, but status shows `Plugin Compute Instance Run Command not present for instance ...` while Stopped. | **Open / Unverified.** Do **not** assume Run Command works until fresh Oracle Cloud Agent status is observed after controlled VM startup, IAM permissions are confirmed, and execution privileges are verified. |
| **`OCI-F03`** | **High (startup blocker)** | Controlled startup of `instance-20260729-1637` failed across 3 Console attempts (`~09:52`, `~10:04`, `~20:57 IST`, `16 Dec 2026`) with `"unable to start, too many requests for the tenant"` and empty `Work requests`. Single authorized Cloud Shell CLI diagnostic (`17 Dec 2026, 04:25:15 UTC / 09:55:15 IST`, `--no-retry`) revealed the underlying OCI API error: **HTTP `500 InternalError` — `"Out of host capacity."`** in `ap-mumbai-1` `AD-1` for `VM.Standard.E2.1.Micro`. | **Open / Root Cause Identified.** Tenancy (`Active`), IAM permissions, and `1/2` Compute quota are healthy; physical host capacity for `VM.Standard.E2.1.Micro` in `ap-mumbai-1` `AD-1` is currently exhausted. Awaiting independent ChatGPT review and Founder decision on recovery vs contingency options. |

### Pre-Start Startup Risk Assessment (Booting with `OCI-F01` Open)
- **Exposure:** While running with `TCP 22` open to `0.0.0.0/0` and an unverified Ubuntu OS firewall, the VM can receive automated SSH brute-force probes from the internet.
- **Mitigating factors (unverified):** Ports `80`/`443` are **not** open and no AgentCloud services are deployed yet. *(Important correction: because this VM was previously associated with NexTrade, `PasswordAuthentication no` and `PermitRootLogin no` **cannot be assumed** to match stock Ubuntu 22.04 defaults until inspected live inside Linux.)*
- **Residual risk:** If `sshd_config` was previously altered or exposed services exist on port `22`, exposure exists during the supervised startup window until inspected.
- **Control:** Short, supervised startup only (no Run Command execution, no key installation, no Console Connection creation, no installs). **Stop the VM** if no recovery method is confirmed within the supervised window rather than leaving it running unattended.

---

## 2D. Prepared Recovery Artifacts (NOT Executed — Hold for Stage 2B.2)

### Primary Candidate — Idempotent Run Command Script *(only if `Run Command` becomes `Running`)*
```bash
set -euo pipefail

# Verify ubuntu user and home directory
TARGET_USER="ubuntu"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
if [ -z "$TARGET_HOME" ] || [ ! -d "$TARGET_HOME" ]; then
  echo "ERROR: home directory for $TARGET_USER not found" >&2
  exit 1
fi

SSH_DIR="$TARGET_HOME/.ssh"
AUTH_KEYS="$SSH_DIR/authorized_keys"
NEW_KEY="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBHNIt2NZok8INT/+C7ODO8eK5q5ES1bcfoVJKqFVi8M sanmitra-agentcloud-oci-2026-12-15"

mkdir -p "$SSH_DIR"
chmod 700 "$SSH_DIR"
chown "$TARGET_USER:$TARGET_USER" "$SSH_DIR"

touch "$AUTH_KEYS"
# Timestamped backup before any change (for targeted rollback)
cp -p "$AUTH_KEYS" "${AUTH_KEYS}.bak.$(date -u +%Y%m%dT%H%M%SZ)"

# Idempotent append: preserve all existing keys, avoid duplicates
if ! grep -Fxq "$NEW_KEY" "$AUTH_KEYS"; then
  printf '%s\n' "$NEW_KEY" >> "$AUTH_KEYS"
  echo "APPENDED: sanmitra-agentcloud-oci-2026-12-15"
else
  echo "UNCHANGED: key already present"
fi

chmod 600 "$AUTH_KEYS"
chown "$TARGET_USER:$TARGET_USER" "$AUTH_KEYS"

# Read-only verification (do NOT modify sshd_config)
echo "LINE_COUNT=$(wc -l < "$AUTH_KEYS")"
ssh-keygen -lf "$AUTH_KEYS" -E sha256 | grep "tDnnChjcQtdg86PakzX4X8wl0J6MG8KC36hQWy4ybrc"
```

**Targeted rollback (if needed):**
```bash
set -euo pipefail
AUTH_KEYS="/home/ubuntu/.ssh/authorized_keys"
LATEST_BAK="$(ls -t "${AUTH_KEYS}".bak.* 2>/dev/null | head -n 1 || true)"
if [ -n "$LATEST_BAK" ]; then
  cp -p "$LATEST_BAK" "$AUTH_KEYS"
  chmod 600 "$AUTH_KEYS"
  chown ubuntu:ubuntu "$AUTH_KEYS"
  echo "ROLLED_BACK from $LATEST_BAK"
fi
```

### Fallback Proposal — If `Run Command` Remains Unavailable
- **Option 1 (Non-destructive):** Inspect **Instance Console Connection** (Serial Console / Cloud Shell) availability — *without creating a connection during Stage 2B.1*. Note that a Console Connection key grants access to the serial gateway only and does **not** add the key to `/home/ubuntu/.ssh/authorized_keys`. If no local OS password exists, recovery via GRUB single-user mode requires a separate Founder authorization.
- **Option 2 (Boot-volume repair, separate authorization):** Stop `instance-20260729-1637`, detach its boot volume, attach it temporarily as a secondary volume on a minimal recovery instance, mount it, append the verified `.pub` line safely, unmount cleanly, reattach as boot volume, and restart. *(Only with explicit Founder approval and confirmed Always Free quota availability.)*

---

## 2E. Stage 2B.1 Controlled VM Startup Attempt (16 December 2026 — Blocked)

| Attempt | Local Time (IST) | Result | Work Requests |
|---|---|---|---|
| Attempt 1 | `~09:52 IST` | **Failed:** `"unable to start, too many requests for the tenant"` | None queued |
| Attempt 2 | `~10:04 IST` (~12 min cooldown) | **Failed:** Same error (`too many requests for the tenant`) | Confirmed empty (`nothing is in queue`) |
| Attempt 3 | `~20:57 IST` (~11 hr cooldown) | **Failed:** Same error (`too many requests for the tenant`) | Confirmed empty (`nothing is in queue`) |

- **Current VM State:** Still **`Stopped`** (not started; no resources created/modified).
- **Compute Quota Check (`ap-mumbai-1`, `AD-1`, `jayamurli1954 (root)`):**
  - `standard-e2-micro-core-count` (`Cores for Standard.E2.1.Micro VM Instances`): **`Active`** | Service Limit: `2` | Usage: `1` | Available: `1`.
  - Quota exhaustion is **ruled out** (`1` of `2` Always Free `E2.1.Micro` slots available).
- **Tenancy & Announcements Check (16 December 2026):**
  - Tenancy `jayamurli1954` status: **`Active`** (green), Home region `BOM` (`ap-mumbai-1`).
  - Announcements: Only future scheduled IAM maintenance (`Dec 20, 2026, 15:30–19:30 UTC`); no active Compute outage or account/reclaim notice.
- **Cloud Shell Pre-Flight (16 December 2026, Read-Only, ₹0):**
  - `ap-mumbai-1` confirmed as home region (`status: READY`).
  - `oci compute instance get` confirmed `instance-20260729-1637` (`VM.Standard.E2.1.Micro`, `AD-1`, `lifecycle-state: STOPPED`) with IAM read access working and OCID kept in local shell variable only.
- **Single Controlled Cloud Shell Startup Diagnostic (17 December 2026, `--no-retry`, ₹0):**
  - **Command time:** `2026-12-17T04:24:32Z` (`09:54:32 IST`) | **Error timestamp:** `2026-12-17T04:25:15.529699+00:00` (`09:55:15 IST`)
  - **HTTP Status:** `500` | **Service Error Code:** `InternalError` | **Target Service:** `compute` (`instance_action`)
  - **Message:** `"Out of host capacity."`
  - **Sanitization:** Instance OCID and `opc-request-id` redacted from repository documentation.
  - **Retried?** **No** (`--no-retry`, stopped immediately after single attempt per Founder authorization).
- **Assessment (qualified per 17 Dec 2026 independent review):**
  - **Confirmed API evidence:** The single `START` attempt returned HTTP `500 InternalError` (`"Out of host capacity."`) at `2026-12-17T04:25:15.529699+00:00` (`09:55:15 IST`), establishing host capacity as the reported reason for **this specific startup failure** on `instance-20260729-1637` in `ap-mumbai-1` `AD-1`.
  - **Inferred / unverified (do not overclaim):** This single error does **not** conclusively prove that every host in `ap-mumbai-1` is full, how long the shortage will last, or that every IAM/account configuration is healthy. However, it provides sufficient evidence to stop investigating SSH config and Compute quota as the primary cause of `OCI-F03`.
  - **Phase 3F.4.2A status:** Remains **Blocked** — do **not** mark infrastructure inspection complete. (Do **not** click `Reboot` on a `Stopped` VM, do **not** click `Terminate`, do **not** create a new VM without authorization, and do **not** upgrade to PAYG.)

---

## 3. Existing VM Inspection Status

- **Live OS, kernel, memory, swap, disk, Python, Docker, systemd, ports, cron, NexTrade files, firewall, SSH config, pending updates:** **`Not tested`** (blocked on SSH access — do **not** fabricate values).
- **Windows vs Linux baseline comparison:** Windows `OP-R07` measured `~304 MB` RSS peak (FastAPI idle `77.52 MB` + 2 `spawn` children `~226 MB`). Actual Linux VM baseline will be captured immediately after SSH access is restored.

---

## 4. Secure SSH Key Recovery Procedure (Requires Founder Approval — No Password/Root SSH)

> **Prohibited:** Enabling password-based SSH, enabling unrestricted root login, generating replacement keys without approval, sharing private keys in chat/logs/GitHub, or disabling SSH security controls.

### Option A — Locate Original SSH Key (Preferred, Zero Changes)
1. Check alternate backup locations (password manager, encrypted USB, cloud drive, or another PC) for the key downloaded when `instance-20260729-1637` was created on `2026-07-29` (typically `ssh-key-2026-07-29.key`).
2. Store it locally under `C:\Users\Muralidhar\.ssh\` with strict NTFS ACLs (current user read-only).
3. Start `instance-20260729-1637` in OCI Console and confirm `Running` + public IP (do **not** paste private key anywhere).

### Option B — Stage 1 Authorized (15 December 2026): Dedicated Ed25519 Key Generation + Stage 2 Recovery Comparison

- **Stage 1 status:** `Completed (15 December 2026)`
  - Dedicated key paths:
    - Private key: `C:\Users\Muralidhar\.ssh\oci_agentcloud_ed25519` (passphrase entered directly by Founder; NTFS ACL restricted to `DESKTOP-47ETMK8\Muralidhar:(F)` only; never displayed, uploaded, or committed).
    - Public key: `C:\Users\Muralidhar\.ssh\oci_agentcloud_ed25519.pub`
  - Fingerprint (SHA-256): `256 SHA256:tDnnChjcQtdg86PakzX4X8wl0J6MG8KC36hQWy4ybrc sanmitra-agentcloud-oci-2026-12-15 (ED25519)`
- **Stage 2 recovery options (to be verified in OCI Console before starting VM — do NOT assume either is enabled):**
  1. **OCI Run Command** (*Oracle Cloud Agent plugin*):
     - Requires the VM to be `Running`, the Oracle Cloud Agent `Run Command` plugin to be enabled/active on the instance, and appropriate IAM permissions (`instance-agent-command-execution-family` / `instance-agent-command-family`).
     - Executes a script inside the guest OS to **append only the `.pub` line** to `/home/ubuntu/.ssh/authorized_keys` (`chmod 600`, owner `ubuntu:ubuntu`) while preserving all existing authorized keys and keeping `PasswordAuthentication no` and `PermitRootLogin no`.
  2. **OCI Instance Console Connection** (*Serial Console / VNC*):
     - Separate mechanism from Run Command; uses an out-of-band SSH serial console connection (configured with a console connection public key) or Cloud Shell serial console.
     - Works even if the Oracle Cloud Agent `Run Command` plugin is disabled or unreachable, **but** requires either existing local console credentials (often unavailable on cloud images without a password) or booting into single-user/recovery mode via GRUB to mount the root filesystem and append the `.pub` line — do **not** reboot or enter recovery mode without separate Founder authorization.
     - Note: Adding a key to a **Console Connection** grants access to the serial console gateway only; it does **not** automatically add that key to `/home/ubuntu/.ssh/authorized_keys` inside Ubuntu.

---

## 5. Read-Only Inspection Script (Ready Once SSH Access Works)

```bash
set -euo pipefail
lsb_release -a 2>/dev/null || cat /etc/os-release
uname -a
free -m
swapon --show || true
df -h
lsblk
nproc
command -v python3 python3.11 docker caddy nginx || true
sudo systemctl list-units --type=service --state=running --no-pager
sudo ss -tulpn
sudo crontab -l 2>/dev/null || true
ls -la /home/ubuntu /opt /var/www 2>/dev/null || true
sudo ufw status verbose 2>/dev/null || true
sudo grep -E '^(PasswordAuthentication|PermitRootLogin|PubkeyAuthentication)' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/* 2>/dev/null || true
apt list --upgradable 2>/dev/null | head -n 40
```

> Never print `.env` values, credentials, private keys, or customer data during inspection.
