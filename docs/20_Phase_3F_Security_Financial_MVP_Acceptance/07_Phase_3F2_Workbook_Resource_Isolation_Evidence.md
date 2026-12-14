# Phase 3F.2 — Workbook Resource Isolation Evidence (`FI-P01`)

## 1. Architecture (`backend/app/ingestion/isolated_parser.py`)
- **Process isolation:** Spawns an isolated child process using `multiprocessing.get_context("spawn")` (cross-platform on Windows and Linux CI; zero shell execution).
- **Hard wall-clock deadline:** Monitors `time.monotonic()` against `PARSE_TIMEOUT_SECONDS` (`10.0s` default); on expiry calls idempotent `_cleanup_process(proc)` (`terminate()` → `join(1.0)` → `kill()` → `join(1.0)` → `close()`) and raises `HTTP 408`.
- **Bounded concurrency:** `threading.BoundedSemaphore(MAX_CONCURRENT_PARSES=2)` with `0.05s` acquire timeout; returns explicit `HTTP 503` when saturated (no unbounded child processes or memory queues).
- **Zero raw workbook persistence / logging:** Only exception class names are sent over IPC on error; bytes are discarded immediately after parsing.

## 2. Disconnect Semantics (`WR-D02`)
- **Disconnect before DB commit:** Browser `AbortController` or ASGI disconnect stops waiting; subprocess is terminated/reaped if still parsing and no upload row is committed.
- **Disconnect after DB commit:** A committed PostgreSQL transaction is durable and **cannot** be reversed by client disconnect. Next snapshot list reflects the committed version safely.

## 3. Verification Evidence
- `test_fi_p01_isolated_subprocess_normal_and_hard_timeout`: valid workbook returns `accepted`; runaway parse (`_test_delay_seconds=5.0`, `timeout_seconds=0.35`) is hard-terminated with `HTTP 408` in `< 3.0s`, child reaped cleanly with idempotent `_cleanup_process()`.
- `test_fi_p01_bounded_concurrency_overload_rejection`: launching `MAX_CONCURRENT_PARSES + 2` simultaneous slow parses immediately returns `HTTP 503` overload rejection without leaking processes.
