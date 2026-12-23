"""FI-P01: Isolated subprocess workbook parser with hard wall-clock deadline & bounded concurrency.

Uses Python standard-library multiprocessing ('spawn' context — safe on Windows & Linux CI),
zero shell execution, zero raw workbook logging, and deterministic terminate/kill cleanup.
"""

from __future__ import annotations

import multiprocessing
import queue
import threading
import time
from typing import Any

from fastapi import HTTPException, status

from app.ingestion.parser import ParseIssue, ParseResult, parse_financial_workbook
from app.ingestion.workbook_security import PARSE_TIMEOUT_SECONDS

MAX_CONCURRENT_PARSES = 2
_PARSE_SEMAPHORE = threading.BoundedSemaphore(MAX_CONCURRENT_PARSES)
_ACQUIRE_TIMEOUT_SECONDS = 0.05


def _subprocess_worker(
    content: bytes,
    filename: str,
    result_queue: Any,
    artificial_delay_seconds: float = 0.0,
) -> None:
    """Pure worker executed inside an isolated spawned subprocess."""
    try:
        if artificial_delay_seconds > 0.0:
            time.sleep(artificial_delay_seconds)
        parsed = parse_financial_workbook(content, filename=filename)
        result_queue.put(
            (
                "ok",
                {
                    "status": parsed.status,
                    "summary": parsed.summary,
                    "items": parsed.items,
                    "issues": [i.to_dict() for i in parsed.issues],
                },
            )
        )
    except Exception as exc:  # pragma: no cover - defensive safe boundary
        result_queue.put(("error", type(exc).__name__))


def _cleanup_process(proc: multiprocessing.process.BaseProcess) -> bool:
    """Terminate, kill if needed, reap, and close child process. Returns True if confirmed stopped."""
    stopped = True
    try:
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=1.0)
        if proc.is_alive():
            proc.kill()
            proc.join(timeout=1.0)
        stopped = not proc.is_alive()
    except ValueError:
        # Already closed / reaped.
        return True
    except OSError:
        return False
    try:
        proc.close()
    except (ValueError, OSError):
        pass
    return stopped


def parse_workbook_isolated(
    content: bytes,
    *,
    filename: str,
    timeout_seconds: float = PARSE_TIMEOUT_SECONDS,
    _test_delay_seconds: float = 0.0,
) -> ParseResult:
    """
    Parse a workbook in an isolated subprocess with hard deadline enforcement and bounded concurrency.
    Raises HTTP 503 if concurrent parse capacity is exhausted, HTTP 408 on hard timeout.
    """
    acquired = _PARSE_SEMAPHORE.acquire(blocking=True, timeout=_ACQUIRE_TIMEOUT_SECONDS)
    if not acquired:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Workbook processing capacity is temporarily busy. Please retry shortly.",
        )

    ctx = multiprocessing.get_context("spawn")
    res_queue = ctx.Queue(maxsize=1)
    proc = ctx.Process(
        target=_subprocess_worker,
        args=(content, filename, res_queue, _test_delay_seconds),
        daemon=True,
    )
    try:
        proc.start()
        deadline = time.monotonic() + max(0.05, timeout_seconds)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0.0:
                _cleanup_process(proc)
                raise HTTPException(
                    status_code=status.HTTP_408_REQUEST_TIMEOUT,
                    detail="Workbook processing exceeded the safety deadline and was terminated.",
                )
            try:
                kind, payload = res_queue.get(timeout=min(remaining, 0.1))
                break
            except queue.Empty:
                if not proc.is_alive():
                    # FI-P01-R01: Race condition fix - process died but may have one last result in queue.
                    # Try non-blocking get to drain any final result before concluding failure.
                    try:
                        kind, payload = res_queue.get_nowait()
                        break
                    except queue.Empty:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="Workbook parser terminated unexpectedly without producing a result.",
                        ) from None

        proc.join(timeout=1.0)
        if kind != "ok":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Workbook could not be safely parsed.",
            )
        issues = [
            ParseIssue(
                severity=i["severity"],
                code=i["code"],
                message=i["message"],
                source_sheet=i.get("source_sheet"),
                source_row=i.get("source_row"),
                field_name=i.get("field_name"),
            )
            for i in payload["issues"]
        ]
        return ParseResult(
            status=payload["status"],
            summary=payload["summary"],
            items=payload["items"],
            issues=issues,
        )
    finally:
        _cleanup_process(proc)
        try:
            res_queue.close()
            res_queue.join_thread()
        except (OSError, ValueError):
            pass
        _PARSE_SEMAPHORE.release()
