from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.fallback_parser import parse_invoice_text_fallback


def test_fallback_parser_extracts_standard_invoice_fields():
    sample_text = """
    Greenway Parks & Turf Services LLC
    Invoice Number: GW-2026-4108
    Invoice Date: 2026-11-15
    Due Date: 2026-12-15
    PO Number: PO-2026-7731
    EIN: 47-8821903

    Description                               Qty    Unit Price    Amount
    Central Park mowing & edging               12       125.00     1500.00
    Sports field aeration service               4       220.00      880.00

    Subtotal: $2,380.00
    Tax (8.0%): $190.40
    Total Due: $2,570.40
    """
    data = parse_invoice_text_fallback(sample_text)
    assert data.vendor_name == "Greenway Parks & Turf Services LLC"
    assert data.invoice_number == "GW-2026-4108"
    assert data.invoice_date == "2026-11-15"
    assert data.due_date == "2026-12-15"
    assert data.purchase_order_number == "PO-2026-7731"
    assert data.subtotal == 2380.00
    assert data.tax_amount == 190.40
    assert data.total_amount == 2570.40
    assert len(data.line_items) == 2
    assert data.line_items[0].quantity == 12
    assert data.line_items[0].unit_price == 125.00


def test_fallback_parser_empty_text_returns_null_fields():
    data = parse_invoice_text_fallback("")
    assert data.vendor_name is None
    assert data.invoice_number is None
    assert data.total_amount is None
    assert data.line_items == []


def test_fallback_parser_strips_two_column_invoice_header_and_skips_po_line():
    ocr_text = """
    BrightBeam Municipal Lighting Co INVOICE
    745 Powerline Rd | EIN: 51-3094821
    Invoice Number: BB-2026-3091
    Invoice Date: 2026-12-01
    Due Date: 2026-12-31
    PO Number: PO-2026-5520
    Subtotal: $1,380.00
    Tax (6.0%): $82.80
    Total Due: $1,462.80
    """
    data = parse_invoice_text_fallback(ocr_text)
    assert data.vendor_name == "BrightBeam Municipal Lighting Co"
    assert data.invoice_number == "BB-2026-3091"
    assert data.purchase_order_number == "PO-2026-5520"
