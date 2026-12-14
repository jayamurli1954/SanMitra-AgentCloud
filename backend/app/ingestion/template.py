"""Downloadable values-only XLSX template for CFO Agent MVP ingestion."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook


def build_values_only_template() -> bytes:
    """Return a clean, formula-free, INR-only template workbook."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append(["Field", "Value", "Notes"])
    ws.append(["Company ID", "COMP-001", "Required. Customer-defined workspace identifier"])
    ws.append(["Company Name", "Example Trading Pvt. Ltd.", "Required. Display name"])
    ws.append(["As of date", "2026-12-14", "Required. YYYY-MM-DD (or DD-MM-YYYY)"])
    ws.append(["Currency", "INR", "Required. INR only in MVP"])
    ws.append(["Cash and bank balance", "0.00", "Required. Non-negative values only (no formulas)"])
    ws.append(["Income FYTD", "", "Optional. Non-negative INR value"])
    ws.append(["Expense FYTD", "", "Optional. Non-negative INR value"])
    ws.append(["Receivables control total", "", "Optional. Must equal Receivables Pending amount sum"])
    ws.append(["Payables control total", "", "Optional. Must equal Payables Pending amount sum"])
    ws.append(["Financial year start", "2026-04-01", "Optional. Defaults to Indian FY start (1 Apr)"])
    ws.append(["GST registration type", "regular", "Optional. regular / composition / unregistered"])
    ws.append(["GST payable", "", "Optional. Non-negative INR value"])

    headers = [
        "Party",
        "Bill no",
        "Bill date",
        "Due date",
        "Pending amount",
        "Original amount",
        "Paid amount",
        "Transaction type",
    ]
    for title in ("Receivables", "Payables"):
        sheet = wb.create_sheet(title)
        sheet.append(headers)
    buf = BytesIO()
    try:
        wb.save(buf)
        return buf.getvalue()
    finally:
        wb.close()
