# Phase 3F.4.1 — OCI Capacity & Staging Acceptance Plan

- **Status:** `proposed` (no staging tests executed on OCI yet — **Windows `~304 MB` numbers do NOT establish OCI Linux capacity!**)
- **Target:** `instance-20260729-1637` (`VM.Standard.E2.1.Micro`, `1/8 OCPU` baseline burstable, `1 GB` RAM, `Ubuntu 22.04`, `ap-mumbai-1`)
- **Date:** 15 December 2026

---

## 1. Test Checklist (Execute in **Phase 3F.4.3** Live Staging)

| # | Metric / Scenario | Measurement Method | Target / Pass Criteria |
|---|---|---|---|
| 1 | **Ubuntu 22.04 baseline memory** | `free -m`, `vmstat` after fresh boot | Record exact baseline (`~150–250 MB` typical) |
| 2 | **Caddy memory (idle + TLS)** | `systemctl status caddy` / `/proc/<pid>/status` `VmRSS` | Record exact RSS (`~25–50 MB` typical) |
| 3 | **FastAPI idle memory (1 worker)** | `systemctl status agentcloud-api` `VmRSS` | Record exact Linux RSS (`~75–110 MB` expected) |
| 4 | **Single `1,000-row` valid XLSX parse** | Upload + `VmHWM` peak + wall latency | Accepted, no OOM, latency recorded |
| 5 | **Two concurrent `1,000-row` XLSX parses** | Parallel uploads matching `MAX_CONCURRENT_PARSES=2` | Both accepted, total VM RAM `<85%` (no heavy swap thrash) |
| 6 | **Near-limit `4.8–5.0 MiB` adversarial ZIP** | Upload + check Caddy `413` / backend reject | Clean rejection (`422`/`413`), zero OOM, zero orphan children |
| 7 | **CPU saturation & burst limits** | `mpstat` / OCI CPU graph during 10 sequential uploads | Verify `1/8 OCPU` baseline burst recovery & no stalled requests |
| 8 | **Available memory & swap behavior** | `free -m`, `dmesg \| grep -i oom` | **Zero OOM-kill events**; swap usage minimal/transient only |
| 9 | **Parser timeout (`408`) & overload (`503`)** | Controlled saturation test | Clean recovery, semaphore restored, `0` zombie/orphan child processes |
| 10 | **API response latency** | p50 / p95 across `/api/health`, `/onboarding/status`, `/intelligence`, `/brief` | Record exact baseline (target p95 `<2.5s` non-upload) |
| 11 | **Disk utilization** | `df -h` on `47 GB` boot volume | `<50%` utilized after OS + venv + build + logs |
| 12 | **Service restart & VM reboot recovery** | `systemctl restart` + full OCI reboot | Both `caddy` & `agentcloud-api` auto-return `active` and serve `200` |
| 13 | **Sustained representative workload** | 30-min mixed reads/uploads (5 simulated pilot businesses) | Stable RSS (no memory leak), zero 5xx, zero OOM |

---

## 2. Decision Gate After Staging Measurements

- **Pass:** `1 GB` Micro VM stays `<80%` peak RAM with `0` OOM kills and acceptable burst latency → proceed to **Phase 3F.5** pilot acceptance.
- **Tight / Fail:** Any OOM kill, sustained swap thrashing, or unacceptable `1/8 OCPU` latency → evaluate **OCI Ampere A1 Flex (`ARM64`, `2 OCPU / 12 GB` Always Free)** (verify `ap-mumbai-1` capacity & full `aarch64` lockfile compatibility) or **AWS Lightsail Mumbai (`$12/mo`, `2 GB / 2 vCPU`)**.
- **Rule:** Do **not** assume `1 GB` is sufficient for paying customers until this staging acceptance checklist passes with recorded Linux evidence.

- **Phase 3F.4.2A Status (15 December 2026):** Baseline Linux measurements have **not yet been collected** because SSH access to `instance-20260729-1637` is blocked pending location/recovery of the original SSH private key (see `33`). Windows `~304 MB` numbers remain unverified on Linux.
