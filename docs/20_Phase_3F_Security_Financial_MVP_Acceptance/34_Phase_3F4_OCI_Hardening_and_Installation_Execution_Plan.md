# Phase 3F.4.2B — OCI Hardening & Installation Execution Plan (Awaiting Approval)

- **Status:** `proposed` (**do NOT execute until Phase 3F.4.2A inspection finishes and Founder approves**)
- **Target:** `instance-20260729-1637` (`VM.Standard.E2.1.Micro`, `1 GB`, `x86_64`, `Ubuntu 22.04`, `ap-mumbai-1`)
- **Estimated Additional Expenditure:** **`₹0 / $0`**
- **Runtime Choice:** Native Python 3.11 `venv` + `systemd` + single Uvicorn worker + **Caddy** (**no Docker**)

---

## 1. Step-by-Step Execution Plan & Rollback

| Step | Proposed Action / Exact Command Sketch | Expected Change | Rollback |
|---|---|---|---|
| **1. OS Updates** | `sudo apt update && sudo apt upgrade -y && sudo apt install -y unattended-upgrades ufw` | Latest Ubuntu 22.04 security patches | OCI boot-volume backup/snapshot taken before changes if critical |
| **2. Firewall (`ufw` + OCI Security List)** | `sudo ufw default deny incoming`; `sudo ufw allow from <ADMIN_IP>/32 to any port 22 proto tcp`; `sudo ufw allow 80,443/tcp`; `sudo ufw enable` (and mirror in OCI Security List **after** confirming `nextrade-vcn` has no other active services!) | Only `443`, `80` (ACME/redirect), and admin-IP `22` open; `8000` & `5432`/`6543` blocked | Restore previous `ufw`/OCI Security List rules via OCI Console |
| **3. SSH Hardening** | Confirm key-only login works in a second terminal **before** verifying `PasswordAuthentication no` & `PermitRootLogin no` | Eliminates password/root brute-force risk | Revert via OCI Console Run Command |
| **4. Swap Safety Net (Optional)** | `sudo fallocate -l 1G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile` (`vm.swappiness=10`) | Prevents abrupt OOM kills on brief spikes (not primary RAM) | `sudo swapoff /swapfile && sudo rm /swapfile` |
| **5. Unprivileged Service User** | `sudo useradd --system --no-create-home --shell /usr/sbin/nologin agentcloud` | Isolated runtime user (no `sudo`, no SSH) | `sudo userdel agentcloud` |
| **6. Python 3.11 `venv`** | Install Python 3.11 (deadsnakes PPA if absent on 22.04) + `python3.11 -m venv /opt/agentcloud/.venv` + install locked `backend/requirements.lock` | Isolated AgentCloud deps (zero global pollution) | Remove `/opt/agentcloud/releases/<sha>` |
| **7. Secure Env File** | Create `/etc/agentcloud/agentcloud.env` (`root:agentcloud`, mode **`0640`**) with `AGENTCLOUD_ENV=staging` (or `production`), `AUTH_PROVIDER=supabase`, `sslmode=verify-full` + CA cert | No secrets in repo/world-readable paths | Remove/rotate immediately |
| **8. `systemd` Service** | Install `/etc/systemd/system/agentcloud-api.service` binding `127.0.0.1:8000 --workers 1 --proxy-headers`, `NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=strict` | Managed auto-restart API daemon | `sudo systemctl disable --now agentcloud-api` |
| **9. Caddy (HTTPS + SPA)** | Install official Caddy apt package; configure `agentcloud.sanmitratech.in` with `request_body { max_size 5MB }`, `/api/*` → `127.0.0.1:8000`, static SPA `/var/www/agentcloud`, HSTS/`nosniff`/`no-referrer`/CSP/`no-store` on `/api/*` | Same-origin HTTPS frontend + API | `sudo systemctl disable --now caddy` |
| **10. Verification** | Re-run full `31_Phase_3F4_OCI_Capacity_and_Staging_Acceptance_Plan.md` checklist (Linux RSS, concurrent parses, `413`/`422`/`408`/`503`, reboot recovery) | Empirical staging acceptance | Repoint `/opt/agentcloud/current` symlink to previous release |

---

## 2. Explicit Approval Gates (None Executed Yet)

1. **Gate 1 (Now):** Locate original SSH key **or** approve Option B key recovery (`33`).
2. **Gate 2:** Complete Phase 3F.4.2A read-only VM & `nextrade-vcn` inspection.
3. **Gate 3:** Authorize **Phase 3F.4.2B** (Ubuntu hardening, Python 3.11 venv, `systemd`, Caddy).
4. **Gate 4:** Separately authorize **Supabase Free (`ap-south-1`)** synthetic staging project, Alembic migrations `0001`–`0010`, Resend SMTP, and `agentcloud.sanmitratech.in` DNS record.

## 3. Preserved Mandatory Gates
All existing mandatory gates (`OP-R03`, `OP-R04`, `SF-P01`–`04`, `BA-P01`–`05`, `FI-P01`–`03`, `DI-P01`–`03`, `FE-P01`–`03`, `WR-D02`, `RI-MVP-01`, `IS-03`–`05`, `SR-07`, `OPS-01`–`07`) remain intact and unwaived.
