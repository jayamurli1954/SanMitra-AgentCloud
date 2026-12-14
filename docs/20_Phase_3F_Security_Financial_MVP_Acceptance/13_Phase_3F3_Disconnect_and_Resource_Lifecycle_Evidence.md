# Phase 3F.3 — Disconnect and Resource Lifecycle Evidence (`WR-D02`, `FI-P01`)

## 1. Verified Safeguards
- **Isolated subprocess parser (`backend/app/ingestion/isolated_parser.py`):** Windows/Linux `spawn` context, hard wall-clock deadline (`HTTP 408`), idempotent terminate/kill/reap cleanup confirmed stopped, `multiprocessing.active_children() == []`, immediate recovery parse after timeout, and per-worker `BoundedSemaphore(2)` returning `HTTP 503` when saturated.
- **Pre-commit streaming disconnect (`test_sf_f06_asgi_disconnect_during_upload_stream`):** `asyncio.CancelledError` during `_read_streamed_body()` aborts streaming without buffering or persisting an upload.

## 2. Preserved Limitations (`WR-D02` Partially Verified)
- Mid-subprocess-parse and mid-DB-transaction live-socket disconnects under a reverse proxy / production ASGI server remain **untested** and stay documented as residual pilot hardening.
- **Immutable database invariant:** Once PostgreSQL commits a financial upload transaction, client disconnect **cannot** reverse that committed transaction.
- **Multi-worker deployment note:** `BoundedSemaphore(2)` is per application worker process (`N_workers × 2` total concurrent parses).
