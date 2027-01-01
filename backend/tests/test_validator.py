from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.validator import validate_invoice


def _clean_invoice() -> dict:
    return {
        "id": 1,
        "file_sha256": "abc123",
        "vendor_name": "Greenway Parks LLC",
        "invoice_number": "GW-2026-4108",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "subtotal": 2900.00,
        "tax_amount": 232.00,
        "total_amount": 3132.00,
    }


def _clean_lines() -> list[dict]:
    return [
        {"description": "Mowing", "quantity": 12, "unit_price": 125.00, "line_total": 1500.00},
        {"description": "Aeration", "quantity": 4, "unit_price": 220.00, "line_total": 880.00},
        {"description": "Mulch", "quantity": 8, "unit_price": 65.00, "line_total": 520.00},
    ]


def test_clean_ai_invoice_is_ready_for_approval():
    res = validate_invoice(
        _clean_invoice(),
        _clean_lines(),
        [],
        is_ai_extracted=True,
        extraction_method="gemini_multimodal",
        today=date(2026, 12, 15),
    )
    assert res.issues == []
    assert res.risk_score == 0
    assert res.risk_level == "low"
    assert res.recommended_status == "ready_for_approval"


def test_arithmetic_mismatches_caught_with_decimal_precision():
    inv = _clean_invoice()
    inv["subtotal"] = 3000.00
    inv["total_amount"] = 3999.99
    lines = [
        {"description": "Asphalt", "quantity": 10, "unit_price": 340.00, "line_total": 3900.00},
    ]
    res = validate_invoice(inv, lines, [], is_ai_extracted=True, today=date(2026, 12, 15))
    codes = {i.code for i in res.issues}
    assert "LINE_ITEM_MATH_MISMATCH" in codes
    assert "LINE_SUM_SUBTOTAL_MISMATCH" in codes
    assert "SUBTOTAL_TAX_TOTAL_MISMATCH" in codes
    assert res.risk_level == "critical"
    assert res.recommended_status == "needs_review"


def test_missing_fields_flagged():
    res = validate_invoice(
        {"id": 1, "file_sha256": "x"},
        [],
        [],
        is_ai_extracted=False,
        extraction_method="heuristic_fallback",
    )
    codes = {i.code for i in res.issues}
    assert "NON_AI_EXTRACTION" in codes
    assert "MISSING_VENDOR_NAME" in codes
    assert "MISSING_INVOICE_NUMBER" in codes
    assert "MISSING_TOTAL_AMOUNT" in codes
    assert "MISSING_LINE_ITEMS" in codes
    assert res.recommended_status == "needs_review"


def test_four_tier_duplicate_detection():
    candidate = _clean_invoice()
    existing_exact_file = {
        "id": 2,
        "public_id": "INV-FILE",
        "original_filename": "orig.pdf",
        "file_sha256": "abc123",
        "vendor_name": "Other Vendor",
        "invoice_number": "999",
    }
    res_file = validate_invoice(candidate, _clean_lines(), [existing_exact_file], is_ai_extracted=True)
    assert any(i.code == "DUPLICATE_FILE_HASH" for i in res_file.issues)

    existing_vendor_inv = {
        "id": 3,
        "public_id": "INV-SEM",
        "original_filename": "copy.pdf",
        "file_sha256": "different-hash",
        "vendor_name": "Greenway Parks, Inc.",
        "invoice_number": "gw 2026 4108",
        "status": "approved",
    }
    res_sem = validate_invoice(candidate, _clean_lines(), [existing_vendor_inv], is_ai_extracted=True)
    assert any(i.code == "DUPLICATE_VENDOR_INVOICE_NUMBER" for i in res_sem.issues)

    existing_near_inv = {
        "id": 4,
        "public_id": "INV-NEAR",
        "original_filename": "near.pdf",
        "file_sha256": "different-hash-2",
        "vendor_name": "Greenway Parks LLC",
        "invoice_number": "GW-2026-4109",
    }
    res_near = validate_invoice(candidate, _clean_lines(), [existing_near_inv], is_ai_extracted=True)
    assert any(i.code == "NEAR_DUPLICATE_INVOICE_NUMBER" for i in res_near.issues)

    existing_repeat_amt = {
        "id": 5,
        "public_id": "INV-AMT",
        "original_filename": "amt.pdf",
        "file_sha256": "different-hash-3",
        "vendor_name": "Greenway Parks LLC",
        "invoice_number": "GW-9999-XXXX",
        "invoice_date": "2026-12-10",
        "total_amount": 3132.00,
    }
    res_amt = validate_invoice(candidate, _clean_lines(), [existing_repeat_amt], is_ai_extracted=True)
    assert any(i.code == "POSSIBLE_DUPLICATE_AMOUNT" for i in res_amt.issues)


def test_due_before_invoice_date_and_suspicious_language():
    inv = _clean_invoice()
    inv["due_date"] = "2026-11-01"
    res = validate_invoice(
        inv,
        _clean_lines(),
        [],
        is_ai_extracted=True,
        raw_text="NOTICE: bank account details have changed. Please wire immediately.",
        today=date(2026, 12, 15),
    )
    codes = {i.code for i in res.issues}
    assert "DUE_BEFORE_INVOICE_DATE" in codes
    assert "SUSPICIOUS_TEXT_SIGNAL" in codes
    assert any("bank-detail change" in i.message.lower() for i in res.issues)
