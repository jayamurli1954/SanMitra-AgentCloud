# Phase 3F.3 — Disconnect and Resource Lifecycle Evidence (`WR-D02`, `FI-P01`)

## 1. Verified Safeguards
- **Isolated subprocess parser (`backend/app/ingestion/isolated_parser.py`):** Windows/Linux `spawn` context, hard wall-clock deadline (`HTTP 408`), idempotent terminate/kill/reap cleanup confirmed stopped, `multiprocessing.active_children() == []`, immediate recovery parse after timeout, and per-worker `BoundedSemaphore(2)` returning `HTTP 503` when saturated.
- **Pre-commit streaming disconnect (`test_sf_f06_asgi_disconnect_during_upload_stream`):** `asyncio.CancelledError` during `_read_streamed_body()` aborts streaming without buffering or persisting an upload.

## 2. Preserved Limitations (`WR-D02` Partially Verified)
- Mid-subprocess-parse and mid-DB-transaction live-socket disconnects under a reverse proxy / production ASGI server remain **untested** and stay documented as residual pilot hardening.
- **Immutable database invariant:** Once PostgreSQL commits a financial upload transaction, client disconnect **cannot** reverse that committed transaction.
- **Multi-worker deployment note:** `BoundedSemaphore(2)` is per application worker process (`N_workers × 2` total concurrent parses).


---

## Final `BA-F07` (`WR-D02`) Live TCP Socket Disconnect Addendum

Executed directly against live Uvicorn (`127.0.0.1:8000`) on isolated `reval` workspace (`agentcloud_test` @ `20261214_0010`):
- **Mid-stream upload abort** (partial body `516` bytes with `Content-Length: 50000`, immediate TCP `close()`): `uploads_before=1`, `uploads_after=1`, `delta=0`, `/api/health=200`.
- **Mid-GET disconnect** (`GET /api/v1/workspaces/{reval}/cfo/uploads/{id}/intelligence`, immediate TCP `close()`): `/api/health=200`, subsequent authenticated `GET .../intelligence` returned `200` (pool healthy).
- **Disconnect after full upload send** (complete valid XLSX sent, socket closed before reading response): `uploads_before=1`, `uploads_after=1`, `delta=0`, `/api/health=200`, zero partial/corrupt rows in `financial_uploads`.
- **Environment boundary note:** Reverse-proxy/CDN buffering and OS TCP behavior in deployed production environments are not covered by localhost socket tests.
