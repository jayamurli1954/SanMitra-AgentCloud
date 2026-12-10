"""Synthetic-only tests for financial_poc; no production modules are imported."""
import unittest
from io import BytesIO
from decimal import Decimal

from openpyxl import load_workbook

from financial_poc import (
    MAX_UPLOAD_BYTES, ValidationError, build_demo_workbook, business_brief, parse_workbook,
)


def edit_workbook(content, edit):
    book = load_workbook(BytesIO(content))
    edit(book)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


class WorkbookPocTests(unittest.TestCase):
    def setUp(self):
        self.good = build_demo_workbook()

    def test_normal_totals_and_independent_ageing(self):
        snap = parse_workbook(self.good)
        brief = business_brief(snap)
        self.assertEqual(snap["cash"].as_tuple().exponent, -2)
        self.assertEqual(snap["totals"]["receivables"], 55000)
        self.assertEqual(snap["totals"]["payables"], 35000)
        self.assertEqual(brief["receivables"]["overdue_total"], 45000)
        self.assertEqual(brief["payables"]["overdue_total"], 27000)
        self.assertEqual(brief["receivables"]["overdue_buckets"], {"1-30": 25000, "31-60": 15000, "61-90": 0, "90+": 5000})
        self.assertEqual(brief["payables"]["overdue_buckets"], {"1-30": 19000, "31-60": 0, "61-90": 8000, "90+": 0})

    def test_partial_payment_reconciles(self):
        self.assertEqual(parse_workbook(self.good)["receivables"][0]["pending"], 25000)

    def test_partial_payment_inconsistent_is_rejected(self):
        data = edit_workbook(self.good, lambda wb: wb["Receivables"].cell(row=2, column=7, value="10000.00"))
        with self.assertRaisesRegex(ValidationError, "Original minus Paid"):
            parse_workbook(data)

    def test_missing_due_date_falls_back_to_bill_date_and_is_disclosed(self):
        brief = business_brief(parse_workbook(self.good))
        self.assertTrue(any("no due date" in item for item in brief["warnings"]))
        self.assertEqual(brief["receivables"]["overdue_buckets"]["90+"], 5000)

    def test_future_due_date_is_not_overdue(self):
        snap = parse_workbook(self.good)
        item = snap["payables"][2]
        self.assertFalse(item["overdue"])
        self.assertIsNone(item["bucket"])

    def test_duplicate_invoice_rejected(self):
        def edit(wb):
            ws = wb["Receivables"]
            ws.cell(row=5, column=2, value="AR-001")
            ws.cell(row=5, column=1, value="Amber Retail")
        with self.assertRaisesRegex(ValidationError, "duplicate Receivables invoice"):
            parse_workbook(edit_workbook(self.good, edit))

    def test_invalid_invoice_date_rejected(self):
        data = edit_workbook(self.good, lambda wb: wb["Receivables"].cell(row=2, column=3, value="2026-02-30"))
        with self.assertRaisesRegex(ValidationError, "Bill date"):
            parse_workbook(data)

    def test_invoice_after_reporting_date_rejected(self):
        data = edit_workbook(self.good, lambda wb: wb["Receivables"].cell(row=2, column=3, value="2027-01-01"))
        with self.assertRaisesRegex(ValidationError, "after the reporting date"):
            parse_workbook(data)
    def test_negative_amount_rejected(self):
        data = edit_workbook(self.good, lambda wb: wb["Receivables"].cell(row=2, column=5, value="-50.00"))
        with self.assertRaisesRegex(ValidationError, "cannot be negative"):
            parse_workbook(data)

    def test_credit_note_convention_is_not_silently_netting(self):
        data = edit_workbook(self.good, lambda wb: wb["Payables"].cell(row=2, column=5, value="-250.00"))
        with self.assertRaisesRegex(ValidationError, "credit notes need separate handling"):
            parse_workbook(data)

    def test_control_total_mismatch_rejected(self):
        data = edit_workbook(self.good, lambda wb: wb["Summary"].cell(row=8, column=2, value="55001.00"))
        with self.assertRaisesRegex(ValidationError, "control total"):
            parse_workbook(data)

    def test_non_inr_currency_rejected(self):
        data = edit_workbook(self.good, lambda wb: wb["Summary"].cell(row=4, column=2, value="USD"))
        with self.assertRaisesRegex(ValidationError, "only INR"):
            parse_workbook(data)

    def test_missing_company_identity_rejected(self):
        data = edit_workbook(self.good, lambda wb: setattr(wb["Summary"].cell(row=1, column=2), "value", None))
        with self.assertRaisesRegex(ValidationError, "company id"):
            parse_workbook(data)

    def test_missing_reporting_date_rejected(self):
        data = edit_workbook(self.good, lambda wb: setattr(wb["Summary"].cell(row=3, column=2), "value", None))
        with self.assertRaisesRegex(ValidationError, "as of date"):
            parse_workbook(data)

    def test_missing_cash_rejected(self):
        data = edit_workbook(self.good, lambda wb: setattr(wb["Summary"].cell(row=5, column=2), "value", None))
        with self.assertRaisesRegex(ValidationError, "cash and bank balance"):
            parse_workbook(data)

    def test_row_provenance_is_preserved(self):
        snap = parse_workbook(self.good)
        self.assertEqual(snap["receivables"][0]["source_row"], 2)
        self.assertEqual(snap["payables"][3]["source_row"], 5)
        evidence = business_brief(snap)["evidence"]
        self.assertEqual(evidence[0]["rows"], [5])
        self.assertEqual(evidence[1], {"metric": "receivables_open_total", "source": "Receivables", "rows": [2, 3, 4, 5]})
        self.assertEqual(evidence[2], {"metric": "receivables_overdue", "source": "Receivables", "rows": [2, 3, 5]})
        self.assertEqual(evidence[4], {"metric": "payables_overdue", "source": "Payables", "rows": [2, 3, 5]})

    def test_rounding_uses_half_up_to_paise(self):
        data = edit_workbook(self.good, lambda wb: wb["Summary"].cell(row=5, column=2, value="1.005"))
        self.assertEqual(parse_workbook(data)["cash"], Decimal("1.01"))

    def test_empty_open_items_sheet_without_header_rejected(self):
        def edit(wb):
            ws = wb["Receivables"]
            ws.delete_rows(1, ws.max_row)
        with self.assertRaisesRegex(ValidationError, "no header"):
            parse_workbook(edit_workbook(self.good, edit))

    def test_malformed_xlsx_rejected(self):
        with self.assertRaisesRegex(ValidationError, "malformed"):
            parse_workbook(b"not an xlsx archive")

    def test_oversized_input_rejected_before_parse(self):
        with self.assertRaisesRegex(ValidationError, "exceeds 5 MiB"):
            parse_workbook(b"x" * (MAX_UPLOAD_BYTES + 1))

    def test_empty_input_rejected(self):
        with self.assertRaisesRegex(ValidationError, "empty"):
            parse_workbook(b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)
