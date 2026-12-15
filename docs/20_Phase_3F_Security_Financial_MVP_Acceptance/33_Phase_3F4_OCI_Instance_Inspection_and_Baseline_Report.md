# Phase 3F.4.2A — OCI Instance Inspection & Baseline Report

- **Status:** `Blocked — SSH private key & OCI CLI unavailable locally` (stopped cleanly per Section 4 & Section 11 stop conditions)
- **Date:** 15 December 2026
- **Additional Expenditure:** `₹0 / $0`
- **No VM started, no OCI/VCN/SSH changes made, no replacement keys generated.**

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
| `oci` CLI (`Get-Command oci`) | **Not installed** |
| `ssh` client (`Get-Command ssh`) | Present (`C:\Windows\System32\OpenSSH\ssh.exe`) |
| `~/.ssh/` contents | `known_hosts`, `known_hosts.old` only — **no private key file** |
| `~/Downloads`, `~/Documents`, `~/Desktop`, `~/.oci` (`*ssh*`, `*.key`, `*.pem`) | **No OCI SSH private key found** |

Because neither `oci` CLI nor the original SSH private key was found, **no VM startup, no SSH connection, and no key generation** were performed.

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

### Option B — OCI Console `Run Command` (If Original Key Is Permanently Lost)
1. Founder explicitly authorizes generating a **new local `ed25519` keypair** on the Windows workstation (`ssh-keygen -t ed25519 -f $HOME\.ssh\oci_agentcloud_ed25519`).
2. Start `instance-20260729-1637` in OCI Console.
3. In OCI Console → **Instance → Oracle Cloud Agent → Run Command**, append **only the public key (`.pub`)** to `/home/ubuntu/.ssh/authorized_keys` (`chmod 600`), preserving all existing keys and keeping `PasswordAuthentication no` and `PermitRootLogin no`.
4. Verify SSH key-only login from the Founder's restricted IP.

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
