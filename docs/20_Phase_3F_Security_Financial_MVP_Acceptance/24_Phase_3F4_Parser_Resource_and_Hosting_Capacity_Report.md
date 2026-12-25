# Phase 3F.4.1 — Parser Configuration, Resource Measurements & Hosting Capacity (`OP-R06` & `OP-R07`)

- **Status:** `Verified` (local Windows dev evidence — **NOT** proof of Linux production container capacity!)
- **Date:** 14 December 2026
- **Environment:** `win32`, Python `3.11.9` (`backend\.venv`), zero new dependencies

---

## 1. `OP-R06` — `MAX_CONCURRENT_PARSES` Configurability Verification

Inspected [`backend/app/ingestion/isolated_parser.py`](../../backend/app/ingestion/isolated_parser.py):
- Line 20: **`MAX_CONCURRENT_PARSES = 2`** (**HARDCODED** integer constant — **not** currently read from `os.environ` or `Settings`!).
- Line 21: `_PARSE_SEMAPHORE = threading.BoundedSemaphore(MAX_CONCURRENT_PARSES)`
- Line 22: `_ACQUIRE_TIMEOUT_SECONDS = 0.05`
- **Correction applied:** Deployment docs (`16`, `19`) previously implied `MAX_CONCURRENT_PARSES` could be set via environment variable; corrected to reflect that it is currently hardcoded and changing it requires a code change + approval.
- **Concurrency model:** Limit is **per application worker process**, NOT deployment-wide:
  - `deployment_max_concurrent_parses = container_count × uvicorn_workers_per_container × 2`

---

## 2. `OP-R07` — Local Empirical Measurements (Windows Dev)

| Measurement | Payload Bytes | Parse Time (`ms`) | Wall Time incl. `spawn` (`ms`) | RSS (`MB`) | Peak RSS (`MB`) | `tracemalloc` Peak (`MB`) | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| Baseline Python 3.11.9 process | — | — | — | `14.18` | `14.18` | — | OK |
| FastAPI `create_app()` idle | — | — | — | **`77.52`** | **`77.52`** | — | OK |
| Single `10-row` valid XLSX | `6,611` | `38.0` | `1,068.4` | — | — | — | `accepted` |
| Single `1,000-row` valid XLSX | `37,609` | `633.4` | `1,680.2` | **`99.24`** | **`109.00`** | **`6.25`** | `accepted` |
| Two concurrent `1,000-row` XLSX | `37,609 × 2` | `662.3` / `654.4` | `1,959.6` | — | — | — | Both `accepted` |
| Near-limit `4.8 MiB` adversarial ZIP | `5,033,398` | — | `2,363.5` | **`103.32`** | **`112.82`** | **`9.61`** | `rejected` |
| Hard timeout (`0.35s` deadline) | `6,611` | — | `522.5` | — | — | — | `HTTP 408`, `0` orphan children |
| Overload burst (`4` vs `2` semaphore) | `6,611 × 4` | — | — | — | — | — | `[408, 408, 503, 503]`, `0` orphan children |

### Memory Budget Estimate (1 Uvicorn Worker × `MAX_CONCURRENT_PARSES = 2`)
- Parent FastAPI idle: `~78 MB`
- Two simultaneous `spawn` parser children (each importing stdlib/openpyxl/app stack): `~2 × ~113 MB ≈ ~226 MB`
- **Combined Python RSS floor:** **`~304 MB`** *before* OS overhead, TLS/reverse proxy, concurrent JSON reports, or peak 10k-row workbooks.
- **Implication for Hosting Sizing:**
  - **`512 MB` RAM (Render Starter):** **Tight / risky** for production or adversarial near-limit bursts (OOM-kill risk). Acceptable only for low-traffic synthetic staging if monitored.
  - **`2 GB` RAM (Render Standard) or `8 GB` RAM (Hostinger India KVM 2):** **Evidence-backed pilot floor** for 1 worker × 2 concurrent parses with comfortable headroom.
- **Environment Limitation:** Windows `spawn` startup (`~1.0s` overhead) and `WorkingSetSize` differ from Linux cgroup RSS (`forkserver`/`spawn`, glibc allocator, Docker limits). Re-measure directly on the chosen Linux staging container in **Phase 3F.4.3** before pilot launch.
