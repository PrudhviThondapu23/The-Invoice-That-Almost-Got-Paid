from __future__ import annotations

import sys
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import config, database, main


def _make_pdf_bytes(lines: list[str]) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    y = 70
    for ln in lines:
        page.insert_text((48, y), ln, fontsize=10, fontname="helv")
        y += 18
    out = doc.tobytes()
    doc.close()
    return out


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PREVIEW_DIR", str(tmp_path / "previews"))
    monkeypatch.setenv("ENABLE_HEURISTIC_FALLBACK", "true")

    config.get_settings.cache_clear()
    settings = config.get_settings()
    settings.ensure_directories()
    database.init_db(settings.db_file)

    app = main.create_app()
    with TestClient(app) as c:
        yield c
    config.get_settings.cache_clear()


def test_system_status_and_key_not_exposed(client: TestClient):
    res = client.get("/api/system/status")
    assert res.status_code == 200
    body = res.json()
    assert body["database_ok"] is True
    assert body["pymupdf_available"] is True
    assert body["gemini_configured"] is False
    assert "gemini_api_key" not in body


def test_invalid_file_upload_rejected(client: TestClient):
    res = client.post(
        "/api/invoices/upload",
        files={"file": ("malware.exe", b"MZ\x90\x00fake", "application/octet-stream")},
    )
    assert res.status_code == 400

    res_spoof = client.post(
        "/api/invoices/upload",
        files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")},
    )
    assert res_spoof.status_code == 400


def test_full_upload_edit_duplicate_approve_history_delete_workflow(client: TestClient):
    pdf_a = _make_pdf_bytes(
        [
            "Cedar Ridge Landscaping LLC",
            "Invoice Number: CR-2026-1001",
            "Invoice Date: 2026-11-20",
            "Due Date: 2026-12-20",
            "Description                        Qty   Unit Price   Amount",
            "Lawn Maintenance                     2       200.00   500.00",
            "Subtotal: $500.00",
            "Tax (10.0%): $50.00",
            "Total Due: $550.00",
        ]
    )

    up1 = client.post(
        "/api/invoices/upload",
        files={"file": ("cedar_1.pdf", pdf_a, "application/pdf")},
        data={"actor": "Alex Reviewer"},
    )
    assert up1.status_code == 201, up1.text
    inv1 = up1.json()
    assert inv1["is_ai_extracted"] is False
    assert inv1["extraction_method"] == "heuristic_fallback"
    assert inv1["invoice_number"] == "CR-2026-1001"
    assert any(i["code"] == "LINE_ITEM_MATH_MISMATCH" for i in inv1["validation_issues"])

    # Edit line item to fix math error and re-validate
    upd = client.put(
        f"/api/invoices/{inv1['id']}",
        json={
            "actor": "Alex Reviewer",
            "notes": "Corrected unit price to match contract",
            "vendor_name": inv1["vendor_name"],
            "vendor_address": None,
            "vendor_tax_id": None,
            "invoice_number": inv1["invoice_number"],
            "invoice_date": inv1["invoice_date"],
            "due_date": inv1["due_date"],
            "currency": "USD",
            "purchase_order_number": None,
            "subtotal": 500.00,
            "tax_rate": 10.0,
            "tax_amount": 50.00,
            "total_amount": 550.00,
            "line_items": [
                {"description": "Lawn Maintenance", "quantity": 2, "unit_price": 250.00, "line_total": 500.00}
            ],
        },
    )
    assert upd.status_code == 200
    inv1_after = upd.json()
    assert not any(i["code"] == "LINE_ITEM_MATH_MISMATCH" for i in inv1_after["validation_issues"])
    assert any(ev["action"] == "fields_edited" for ev in inv1_after["audit_events"])

    # Upload duplicate (different bytes, same vendor & invoice number)
    pdf_b = _make_pdf_bytes(
        [
            "Cedar Ridge Landscaping LLC",
            "Invoice Number: CR-2026-1001",
            "Invoice Date: 2026-11-20",
            "Due Date: 2026-12-20",
            "Subtotal: $500.00",
            "Tax (10.0%): $50.00",
            "Total Due: $550.00",
            "Duplicate Copy",
        ]
    )
    up2 = client.post(
        "/api/invoices/upload",
        files={"file": ("cedar_dup.pdf", pdf_b, "application/pdf")},
    )
    assert up2.status_code == 201
    inv2 = up2.json()
    assert any(i["code"] == "DUPLICATE_VENDOR_INVOICE_NUMBER" for i in inv2["validation_issues"])

    # Human decision: approve inv1, flag inv2 as duplicate
    dec1 = client.post(
        f"/api/invoices/{inv1['id']}/decision",
        json={"decision": "approved", "reviewer_name": "Jordan Mayor", "review_notes": "Verified PO."},
    )
    assert dec1.status_code == 200
    assert dec1.json()["status"] == "approved"

    dec2 = client.post(
        f"/api/invoices/{inv2['id']}/decision",
        json={"decision": "flagged_duplicate", "reviewer_name": "Jordan Mayor", "review_notes": "Matches first."},
    )
    assert dec2.status_code == 200
    assert dec2.json()["status"] == "flagged_duplicate"

    # Dashboard & history checks
    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    assert dash.json()["approved_count"] == 1
    assert dash.json()["flagged_duplicate_count"] == 1

    hist = client.get("/api/history")
    assert hist.status_code == 200
    assert len(hist.json()["audit_events"]) >= 5
    assert len(hist.json()["processing_runs"]) >= 6

    # File preview & download endpoints
    prev = client.get(f"/api/invoices/{inv1['id']}/preview/1")
    assert prev.status_code == 200
    assert prev.headers["content-type"] == "image/png"

    # Delete inv2
    del_res = client.delete(f"/api/invoices/{inv2['id']}")
    assert del_res.status_code == 204
    assert client.get(f"/api/invoices/{inv2['id']}").status_code == 404


def test_duplicate_identical_decision_is_idempotent(client: TestClient):
    pdf = _make_pdf_bytes(
        [
            "Northside Water Utility",
            "Invoice Number: NW-2026-2201",
            "Invoice Date: 2026-12-01",
            "Due Date: 2026-12-31",
            "Subtotal: $100.00",
            "Tax (0.0%): $0.00",
            "Total Due: $100.00",
        ]
    )
    up = client.post("/api/invoices/upload", files={"file": ("water.pdf", pdf, "application/pdf")})
    assert up.status_code == 201
    inv_id = up.json()["id"]

    # 1. Initial decision records 1 audit event and sets reviewed_at
    d1 = client.post(
        f"/api/invoices/{inv_id}/decision",
        json={"decision": "approved", "reviewer_name": "Council AP Officer", "review_notes": "PO verified."},
    )
    assert d1.status_code == 200
    body1 = d1.json()
    assert body1["status"] == "approved"
    decision_events_1 = [e for e in body1["audit_events"] if e["action"] != "uploaded"]
    assert len(decision_events_1) == 1
    first_reviewed_at = body1["reviewed_at"]
    first_updated_at = body1["updated_at"]

    # 2. Exact repeat submission (even with outer whitespace) is a no-op
    d2 = client.post(
        f"/api/invoices/{inv_id}/decision",
        json={"decision": "approved", "reviewer_name": "Council AP Officer", "review_notes": "  PO verified.  "},
    )
    assert d2.status_code == 200
    body2 = d2.json()
    decision_events_2 = [e for e in body2["audit_events"] if e["action"] != "uploaded"]
    assert len(decision_events_2) == 1
    assert body2["reviewed_at"] == first_reviewed_at
    assert body2["updated_at"] == first_updated_at

    # 3. Same status with updated notes DOES record a new audit event
    d3 = client.post(
        f"/api/invoices/{inv_id}/decision",
        json={"decision": "approved", "reviewer_name": "Council AP Officer", "review_notes": "PO verified and receipt attached."},
    )
    assert d3.status_code == 200
    body3 = d3.json()
    decision_events_3 = [e for e in body3["audit_events"] if e["action"] != "uploaded"]
    assert len(decision_events_3) == 2
    assert body3["review_notes"] == "PO verified and receipt attached."

    # 4. Different decisions (Hold, Flag Duplicate, Reject) all persist & record audit events
    for next_status in ("on_hold", "flagged_duplicate", "rejected"):
        dr = client.post(
            f"/api/invoices/{inv_id}/decision",
            json={"decision": next_status, "reviewer_name": "Council AP Officer", "review_notes": f"Changed to {next_status}."},
        )
        assert dr.status_code == 200
        assert dr.json()["status"] == next_status

    final_events = [e for e in client.get(f"/api/invoices/{inv_id}").json()["audit_events"] if e["action"] != "uploaded"]
    assert len(final_events) == 5
    assert {e["action"] for e in final_events} == {"approved", "on_hold", "flagged_duplicate", "rejected"}
