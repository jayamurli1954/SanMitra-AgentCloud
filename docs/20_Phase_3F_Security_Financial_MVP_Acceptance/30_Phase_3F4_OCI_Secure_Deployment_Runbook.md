# Phase 3F.4.1 — OCI Secure Deployment Runbook (Planning Only)

- **Status:** `proposed` (execution deferred until **Phase 3F.4.2** Founder authorization — **zero commands executed on OCI**)
- **Target:** `instance-20260729-1637` (`VM.Standard.E2.1.Micro`, `1 GB`, `Ubuntu 22.04`, `ap-mumbai-1`, `nextrade-vcn`)
- **Stack:** Python 3.11 `venv` + `systemd` + single Uvicorn worker + `Caddy` (auto-TLS + React static SPA)

---

## 1. Pre-Flight Network & VCN Audit (Before Starting VM)

- [ ] Inspect **`nextrade-vcn`** subnets, route tables, Internet Gateway, and Security Lists / NSGs: confirm no other active OCI instances share this subnet or rely on permissive ingress rules.
- [ ] Configure **OCI Security List / NSG ingress rules** (minimum privilege):
  - **TCP `443`** from `0.0.0.0/0` (HTTPS)
  - **TCP `80`** from `0.0.0.0/0` (HTTP → HTTPS redirect & ACME challenge only)
  - **TCP `22`** restricted to **Founder admin IP `/32` only** (never `0.0.0.0/0` long-term)
  - **DENY** public ingress on `8000` (FastAPI) and `5432`/`6543` (PostgreSQL).
- [ ] Confirm **public IP** assignment (ephemeral vs reserved) and **no unexpected paid NAT/LB resources** attached.

## 2. Ubuntu 22.04 Hardening

1. **OS Security Updates:** `apt update && apt upgrade` + enable `unattended-upgrades` for security patches.
2. **SSH Hardening:** Key-only authentication (`PasswordAuthentication no`, `PermitRootLogin no`), restricted admin IP in OCI Security List & `ufw`.
3. **Host Firewall (`ufw`):** Default deny incoming; allow only `22/tcp` (admin IP), `80/tcp`, `443/tcp`.
4. **Dedicated Unprivileged Service Account:** Create system user `agentcloud` (`--system --no-create-home --shell /usr/sbin/nologin`) — zero `sudo`, zero SSH login.
5. **Secrets & Environment File:** Store runtime env vars at `/etc/agentcloud/agentcloud.env` owned `root:agentcloud` with mode **`0640`** (never inside git repo or world-readable). Ensure:
   - `AGENTCLOUD_ENV=production` (or `staging` with synthetic data only)
   - `AUTH_PROVIDER=supabase` (never `local_test` in prod)
   - `DATABASE_URL` & `AUTH_SYNC_DATABASE_URL` use **`sslmode=verify-full`** + trusted CA (`sslrootcert=/etc/agentcloud/supabase-ca.crt`, **`OP-R05`**)
   - Frontend built with `VITE_ENABLE_DEV_TOKEN_AUTH` unset/false.
6. **Swap Safety Net (Monitoring Only):** Optionally configure a `1 GB` swapfile (`vm.swappiness=10`) to prevent abrupt OOM kills during brief spikes — **never** treat swap as usable production RAM.

## 3. Runtime & Reverse Proxy Setup

- **`systemd` Unit (`/etc/systemd/system/agentcloud-api.service`):**
  - `User=agentcloud`, `Group=agentcloud`, `WorkingDirectory=/opt/agentcloud/backend`
  - `EnvironmentFile=/etc/agentcloud/agentcloud.env`
  - `ExecStart=/opt/agentcloud/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers`
  - `Restart=always`, `RestartSec=5`, `NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=strict`
  - Verify `ReadWritePaths` minimal (isolated parser uses ephemeral memory/tmp only).
- **Caddy (`/etc/caddy/Caddyfile`):**
  - Serve `agentcloud.sanmitratech.in` over automatic Let's Encrypt HTTPS (`443`).
  - Reverse-proxy `/api/*` → `http://127.0.0.1:8000` with `request_body { max_size 5MB }` (clean `413` before backend socket reset — resolves `BA-GAP-01` proxy edge!).
  - Serve React SPA from `/var/www/agentcloud` with `try_files {path} /index.html`.
  - Security headers: `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, strict `Content-Security-Policy`, and `Cache-Control: private, no-store` on `/api/*`.

## 4. Operations, Rollback & Recovery

- **Log Rotation & Redaction:** `journald` bounded retention (`SystemMaxUse=200M`) + Caddy access log rotation; confirm `SafeErrorMiddleware` emits route template + exception class only (zero JWTs, PII, or amounts).
- **Health Checks:** External uptime ping on `https://agentcloud.sanmitratech.in/api/health` (zero DB/secret details exposed).
- **Deployment & Rollback:** Keep immutable timestamped release dirs (`/opt/agentcloud/releases/<sha>`) + symlink `/opt/agentcloud/current`. Rollback = repoint symlink + `systemctl restart agentcloud-api`.
- **VM Restart Recovery:** Both `agentcloud-api` and `caddy` enabled via `systemctl enable`; verify auto-recovery after reboot in staging.
- **Backup & Restore:** Managed Supabase daily backups + pre-migration snapshot + scheduled restore verification drill into disposable scratch DB (`OP-R03`, **never** disable `FORCE RLS`).

- **Phase 3F.4.2A Status (15 December 2026):** Execution stopped cleanly prior to VM startup/hardening because `oci` CLI is not installed and the original OCI SSH private key was not located on this workstation. See `33` for safe recovery options and `34` for exact Phase 3F.4.2B commands.
