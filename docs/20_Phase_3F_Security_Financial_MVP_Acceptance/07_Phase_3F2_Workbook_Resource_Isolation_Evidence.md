# Phase 3F.2 — Workbook Resource Isolation Evidence (Revised — `SF-F05`, `SF-F06`)

## 1. Per-Process Subprocess Architecture (`backend/app/ingestion/isolated_parser.py`)
- Uses `multiprocessing.get_context("spawn")` (Windows + Linux CI safe, zero shell execution).
- Hard deadline monitors `time.monotonic()` after `proc.start()` against `PARSE_TIMEOUT_SECONDS` (`10.0s`).
- Idempotent `_cleanup_process(proc)` returns `True` only when `not proc.is_alive()` after `terminate()` → `join(1.0)` → `kill()` → `join(1.0)`.
- **Verified recovery (`test_sf_f05_parser_timeout_recovery_and_no_orphans`):** forced `HTTP 408` timeout terminates child, asserts `len(multiprocessing.active_children()) == 0`, and immediately succeeds on a subsequent valid parse (proving semaphore restoration).
- **Per-worker concurrency limit (`BoundedSemaphore(2)`):** applies **per application worker process**, NOT deployment-wide across multiple Uvicorn workers or replicas. Operators scaling workers must multiply max concurrent parses accordingly (`N_workers × 2`).

## 2. Honest Client Disconnect Semantics (`SF-F06`, `WR-D02` Partially Verified)
- **Verified (`test_sf_f06_asgi_disconnect_during_upload_stream`):** `asyncio.CancelledError` during `_read_streamed_body()` aborts streaming cleanly without buffering or persisting an upload.
- **NOT yet verified by automated test (`WR-D02` remains open):** live-socket client disconnect mid-subprocess-parse and mid-DB-transaction under a real ASGI server/proxy.
- **Guaranteed invariant:** Once PostgreSQL commits a financial upload transaction, client disconnect **cannot** reverse that committed transaction.
