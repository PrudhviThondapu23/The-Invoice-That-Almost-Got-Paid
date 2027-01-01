from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.schemas import (
    AuditEventOut,
    DashboardStatsOut,
    InvoiceDetailOut,
    InvoiceSummaryOut,
    LineItemIn,
    LineItemOut,
    ProcessingRunOut,
    ValidationIssueOut,
)
from app.services.validator import IssueDraft, normalize_invoice_number, normalize_vendor


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _safe_json_loads(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return fallback


def _row_to_summary(row: sqlite3.Row) -> InvoiceSummaryOut:
    keys = row.keys()
    return InvoiceSummaryOut(
        id=row["id"],
        public_id=row["public_id"],
        original_filename=row["original_filename"],
        mime_type=row["mime_type"],
        file_size_bytes=row["file_size_bytes"],
        page_count=row["page_count"],
        status=row["status"],
        extraction_method=row["extraction_method"],
        extraction_model=row["extraction_model"],
        is_ai_extracted=bool(row["is_ai_extracted"]),
        text_source=row["text_source"],
        vendor_name=row["vendor_name"],
        invoice_number=row["invoice_number"],
        invoice_date=row["invoice_date"],
        due_date=row["due_date"],
        currency=row["currency"] or "USD",
        subtotal=row["subtotal"],
        tax_amount=row["tax_amount"],
        total_amount=row["total_amount"],
        risk_score=row["risk_score"],
        risk_level=row["risk_level"],
        issue_count=row["issue_count"],
        critical_count=row["critical_count"] if "critical_count" in keys else 0,
        warning_count=row["warning_count"] if "warning_count" in keys else 0,
        reviewer_name=row["reviewer_name"],
        reviewed_at=row["reviewed_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_invoice_record(conn: sqlite3.Connection, payload: Dict[str, Any]) -> int:
    now = utc_now_iso()
    norm_vendor = normalize_vendor(payload.get("vendor_name"))
    norm_inv = normalize_invoice_number(payload.get("invoice_number"))
    cur = conn.execute(
        """
        INSERT INTO invoices (
            public_id, original_filename, stored_filename, file_sha256, mime_type,
            file_size_bytes, page_count, status, extraction_method, extraction_model,
            extraction_note, is_ai_extracted, text_source, ocr_confidence, raw_text,
            ai_observations_json, vendor_name, normalized_vendor, invoice_number,
            normalized_invoice_number, invoice_date, due_date, currency,
            purchase_order_number, vendor_tax_id, vendor_address, subtotal,
            tax_rate, tax_amount, total_amount, risk_score, risk_level, issue_count,
            created_at, updated_at
        ) VALUES (
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?
        )
        """,
        (
            payload["public_id"],
            payload["original_filename"],
            payload["stored_filename"],
            payload["file_sha256"],
            payload["mime_type"],
            payload["file_size_bytes"],
            payload.get("page_count", 1),
            payload.get("status", "needs_review"),
            payload["extraction_method"],
            payload.get("extraction_model"),
            payload.get("extraction_note"),
            1 if payload.get("is_ai_extracted") else 0,
            payload.get("text_source", "none"),
            payload.get("ocr_confidence"),
            payload.get("raw_text"),
            json.dumps(payload.get("ai_observations") or []),
            payload.get("vendor_name"),
            norm_vendor,
            payload.get("invoice_number"),
            norm_inv,
            payload.get("invoice_date"),
            payload.get("due_date"),
            payload.get("currency") or "USD",
            payload.get("purchase_order_number"),
            payload.get("vendor_tax_id"),
            payload.get("vendor_address"),
            payload.get("subtotal"),
            payload.get("tax_rate"),
            payload.get("tax_amount"),
            payload.get("total_amount"),
            payload.get("risk_score", 0),
            payload.get("risk_level", "low"),
            payload.get("issue_count", 0),
            now,
            now,
        ),
    )
    return int(cur.lastrowid)


def replace_line_items(conn: sqlite3.Connection, invoice_id: int, items: List[LineItemIn]) -> None:
    conn.execute("DELETE FROM invoice_line_items WHERE invoice_id = ?", (invoice_id,))
    for idx, item in enumerate(items):
        conn.execute(
            """
            INSERT INTO invoice_line_items (
                invoice_id, position, description, quantity, unit_price, line_total
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (invoice_id, idx, item.description, item.quantity, item.unit_price, item.line_total),
        )


def replace_validation_issues(
    conn: sqlite3.Connection,
    invoice_id: int,
    issues: List[IssueDraft],
    risk_score: int,
    risk_level: str,
) -> None:
    now = utc_now_iso()
    conn.execute("DELETE FROM validation_issues WHERE invoice_id = ?", (invoice_id,))
    for issue in issues:
        conn.execute(
            """
            INSERT INTO validation_issues (
                invoice_id, code, category, severity, field_path, message,
                expected_value, actual_value, related_invoice_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invoice_id,
                issue.code,
                issue.category,
                issue.severity,
                issue.field_path,
                issue.message,
                issue.expected_value,
                issue.actual_value,
                issue.related_invoice_id,
                now,
            ),
        )
    conn.execute(
        """
        UPDATE invoices
        SET risk_score = ?, risk_level = ?, issue_count = ?, updated_at = ?
        WHERE id = ?
        """,
        (risk_score, risk_level, len(issues), now, invoice_id),
    )


def add_processing_run(
    conn: sqlite3.Connection,
    *,
    invoice_id: int,
    stage: str,
    status: str,
    engine: str,
    summary: str,
    model: Optional[str] = None,
    is_ai_extracted: bool = False,
    duration_ms: int = 0,
    error_message: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    conn.execute(
        """
        INSERT INTO processing_runs (
            invoice_id, stage, status, engine, model, is_ai_extracted,
            duration_ms, summary, error_message, metadata_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            invoice_id,
            stage,
            status,
            engine,
            model,
            1 if is_ai_extracted else 0,
            int(duration_ms),
            summary,
            error_message,
            json.dumps(metadata or {}),
            utc_now_iso(),
        ),
    )


def add_audit_event(
    conn: sqlite3.Connection,
    *,
    invoice_id: int,
    action: str,
    actor: str,
    from_status: Optional[str] = None,
    to_status: Optional[str] = None,
    notes: Optional[str] = None,
    changes: Optional[Dict[str, Any]] = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_events (
            invoice_id, action, actor, from_status, to_status, notes, changes_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            invoice_id,
            action,
            actor,
            from_status,
            to_status,
            notes,
            json.dumps(changes or {}),
            utc_now_iso(),
        ),
    )


def get_other_invoices_for_duplicate_check(
    conn: sqlite3.Connection, exclude_invoice_id: Optional[int] = None
) -> List[Dict[str, Any]]:
    if exclude_invoice_id is None:
        rows = conn.execute(
            """
            SELECT id, public_id, original_filename, file_sha256, vendor_name,
                   normalized_vendor, invoice_number, normalized_invoice_number,
                   invoice_date, total_amount, status
            FROM invoices
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id, public_id, original_filename, file_sha256, vendor_name,
                   normalized_vendor, invoice_number, normalized_invoice_number,
                   invoice_date, total_amount, status
            FROM invoices
            WHERE id != ?
            """,
            (exclude_invoice_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_invoices(
    conn: sqlite3.Connection,
    *,
    search: Optional[str] = None,
    status: Optional[str] = None,
    risk_level: Optional[str] = None,
    extraction_source: Optional[str] = None,
    limit: int = 200,
) -> List[InvoiceSummaryOut]:
    clauses: List[str] = []
    params: List[Any] = []

    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append(
            "(i.vendor_name LIKE ? OR i.invoice_number LIKE ? OR i.original_filename LIKE ? OR i.public_id LIKE ?)"
        )
        params.extend([like, like, like, like])

    if status and status != "all":
        clauses.append("i.status = ?")
        params.append(status)

    if risk_level and risk_level != "all":
        clauses.append("i.risk_level = ?")
        params.append(risk_level)

    if extraction_source == "ai":
        clauses.append("i.is_ai_extracted = 1")
    elif extraction_source == "fallback":
        clauses.append("i.is_ai_extracted = 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT
            i.*,
            COALESCE(SUM(CASE WHEN v.severity = 'critical' THEN 1 ELSE 0 END), 0) AS critical_count,
            COALESCE(SUM(CASE WHEN v.severity = 'warning' THEN 1 ELSE 0 END), 0) AS warning_count
        FROM invoices i
        LEFT JOIN validation_issues v ON v.invoice_id = i.id
        {where_sql}
        GROUP BY i.id
        ORDER BY i.created_at DESC, i.id DESC
        LIMIT ?
    """
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return [_row_to_summary(r) for r in rows]


def get_invoice_row(conn: sqlite3.Connection, invoice_id: int) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()


def get_invoice_detail(
    conn: sqlite3.Connection,
    invoice_id: int,
    preview_count: int = 0,
) -> Optional[InvoiceDetailOut]:
    row = conn.execute(
        """
        SELECT
            i.*,
            COALESCE(SUM(CASE WHEN v.severity = 'critical' THEN 1 ELSE 0 END), 0) AS critical_count,
            COALESCE(SUM(CASE WHEN v.severity = 'warning' THEN 1 ELSE 0 END), 0) AS warning_count
        FROM invoices i
        LEFT JOIN validation_issues v ON v.invoice_id = i.id
        WHERE i.id = ?
        GROUP BY i.id
        """,
        (invoice_id,),
    ).fetchone()
    if not row:
        return None

    item_rows = conn.execute(
        "SELECT * FROM invoice_line_items WHERE invoice_id = ? ORDER BY position ASC, id ASC",
        (invoice_id,),
    ).fetchall()
    line_items = [
        LineItemOut(
            id=r["id"],
            position=r["position"],
            description=r["description"],
            quantity=r["quantity"],
            unit_price=r["unit_price"],
            line_total=r["line_total"],
        )
        for r in item_rows
    ]

    issue_rows = conn.execute(
        """
        SELECT v.*, rel.public_id AS rel_public_id, rel.invoice_number AS rel_invoice_number
        FROM validation_issues v
        LEFT JOIN invoices rel ON rel.id = v.related_invoice_id
        WHERE v.invoice_id = ?
        ORDER BY
            CASE v.severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END,
            v.id ASC
        """,
        (invoice_id,),
    ).fetchall()
    issues = [
        ValidationIssueOut(
            id=r["id"],
            code=r["code"],
            category=r["category"],
            severity=r["severity"],
            field_path=r["field_path"],
            message=r["message"],
            expected_value=r["expected_value"],
            actual_value=r["actual_value"],
            related_invoice_id=r["related_invoice_id"],
            related_invoice_public_id=r["rel_public_id"],
            related_invoice_number=r["rel_invoice_number"],
            created_at=r["created_at"],
        )
        for r in issue_rows
    ]

    run_rows = conn.execute(
        """
        SELECT * FROM processing_runs
        WHERE invoice_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (invoice_id,),
    ).fetchall()
    runs = [
        ProcessingRunOut(
            id=r["id"],
            invoice_id=r["invoice_id"],
            invoice_public_id=row["public_id"],
            invoice_filename=row["original_filename"],
            stage=r["stage"],
            status=r["status"],
            engine=r["engine"],
            model=r["model"],
            is_ai_extracted=bool(r["is_ai_extracted"]),
            duration_ms=r["duration_ms"],
            summary=r["summary"],
            error_message=r["error_message"],
            metadata=_safe_json_loads(r["metadata_json"], {}),
            created_at=r["created_at"],
        )
        for r in run_rows
    ]

    audit_rows = conn.execute(
        """
        SELECT * FROM audit_events
        WHERE invoice_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (invoice_id,),
    ).fetchall()
    audits = [
        AuditEventOut(
            id=r["id"],
            invoice_id=r["invoice_id"],
            invoice_public_id=row["public_id"],
            invoice_filename=row["original_filename"],
            action=r["action"],
            actor=r["actor"],
            from_status=r["from_status"],
            to_status=r["to_status"],
            notes=r["notes"],
            changes=_safe_json_loads(r["changes_json"], {}),
            created_at=r["created_at"],
        )
        for r in audit_rows
    ]

    base = _row_to_summary(row)
    preview_urls = [f"/api/invoices/{invoice_id}/preview/{i + 1}" for i in range(preview_count)]

    return InvoiceDetailOut(
        **base.model_dump(),
        file_sha256=row["file_sha256"],
        extraction_note=row["extraction_note"],
        ocr_confidence=row["ocr_confidence"],
        raw_text=row["raw_text"],
        ai_observations=_safe_json_loads(row["ai_observations_json"], []),
        purchase_order_number=row["purchase_order_number"],
        vendor_tax_id=row["vendor_tax_id"],
        vendor_address=row["vendor_address"],
        tax_rate=row["tax_rate"],
        review_notes=row["review_notes"],
        preview_urls=preview_urls,
        file_url=f"/api/invoices/{invoice_id}/file",
        line_items=line_items,
        validation_issues=issues,
        processing_runs=runs,
        audit_events=audits,
    )


def update_invoice_fields(
    conn: sqlite3.Connection,
    invoice_id: int,
    fields: Dict[str, Any],
    items: List[LineItemIn],
) -> Dict[str, Any]:
    """Update editable invoice fields and return field-level diff dict."""
    current = get_invoice_row(conn, invoice_id)
    if not current:
        raise KeyError("Invoice not found")

    editable_keys = [
        "vendor_name",
        "vendor_address",
        "vendor_tax_id",
        "invoice_number",
        "invoice_date",
        "due_date",
        "currency",
        "purchase_order_number",
        "subtotal",
        "tax_rate",
        "tax_amount",
        "total_amount",
    ]
    changes: Dict[str, Any] = {}
    for key in editable_keys:
        old_val = current[key]
        new_val = fields.get(key)
        if old_val != new_val:
            changes[key] = {"from": old_val, "to": new_val}

    old_items_rows = conn.execute(
        "SELECT description, quantity, unit_price, line_total FROM invoice_line_items WHERE invoice_id = ? ORDER BY position",
        (invoice_id,),
    ).fetchall()
    old_items = [dict(r) for r in old_items_rows]
    new_items = [it.model_dump() for it in items]
    if old_items != new_items:
        changes["line_items"] = {
            "from_count": len(old_items),
            "to_count": len(new_items),
        }

    norm_vendor = normalize_vendor(fields.get("vendor_name"))
    norm_inv = normalize_invoice_number(fields.get("invoice_number"))
    now = utc_now_iso()

    conn.execute(
        """
        UPDATE invoices SET
            vendor_name = ?,
            normalized_vendor = ?,
            vendor_address = ?,
            vendor_tax_id = ?,
            invoice_number = ?,
            normalized_invoice_number = ?,
            invoice_date = ?,
            due_date = ?,
            currency = ?,
            purchase_order_number = ?,
            subtotal = ?,
            tax_rate = ?,
            tax_amount = ?,
            total_amount = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            fields.get("vendor_name"),
            norm_vendor,
            fields.get("vendor_address"),
            fields.get("vendor_tax_id"),
            fields.get("invoice_number"),
            norm_inv,
            fields.get("invoice_date"),
            fields.get("due_date"),
            (fields.get("currency") or "USD").upper()[:10],
            fields.get("purchase_order_number"),
            fields.get("subtotal"),
            fields.get("tax_rate"),
            fields.get("tax_amount"),
            fields.get("total_amount"),
            now,
            invoice_id,
        ),
    )
    replace_line_items(conn, invoice_id, items)
    return changes


def update_invoice_status(
    conn: sqlite3.Connection,
    invoice_id: int,
    new_status: str,
    reviewer_name: Optional[str] = None,
    review_notes: Optional[str] = None,
    mark_reviewed: bool = False,
) -> None:
    now = utc_now_iso()
    if mark_reviewed:
        conn.execute(
            """
            UPDATE invoices
            SET status = ?, reviewer_name = ?, review_notes = ?, reviewed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, reviewer_name, review_notes, now, now, invoice_id),
        )
    else:
        conn.execute(
            "UPDATE invoices SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, now, invoice_id),
        )


def delete_invoice_record(conn: sqlite3.Connection, invoice_id: int) -> Optional[Tuple[str, str]]:
    row = conn.execute(
        "SELECT stored_filename, public_id FROM invoices WHERE id = ?", (invoice_id,)
    ).fetchone()
    if not row:
        return None
    conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
    return row["stored_filename"], row["public_id"]


def get_dashboard_stats(conn: sqlite3.Connection) -> DashboardStatsOut:
    totals = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            COALESCE(SUM(CASE WHEN status IN ('needs_review', 'on_hold') THEN 1 ELSE 0 END), 0) AS pending_review,
            COALESCE(SUM(CASE WHEN status = 'ready_for_approval' THEN 1 ELSE 0 END), 0) AS ready_for_approval,
            COALESCE(SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END), 0) AS approved_count,
            COALESCE(SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END), 0) AS rejected_count,
            COALESCE(SUM(CASE WHEN status = 'on_hold' THEN 1 ELSE 0 END), 0) AS on_hold_count,
            COALESCE(SUM(CASE WHEN status = 'flagged_duplicate' THEN 1 ELSE 0 END), 0) AS flagged_duplicate_count,
            COALESCE(SUM(CASE WHEN is_ai_extracted = 1 THEN 1 ELSE 0 END), 0) AS ai_extracted_count,
            COALESCE(SUM(CASE WHEN is_ai_extracted = 0 THEN 1 ELSE 0 END), 0) AS fallback_extracted_count,
            COALESCE(SUM(CASE WHEN status IN ('needs_review', 'ready_for_approval', 'on_hold') THEN COALESCE(total_amount, 0) ELSE 0 END), 0) AS value_pending,
            COALESCE(SUM(CASE WHEN status = 'approved' THEN COALESCE(total_amount, 0) ELSE 0 END), 0) AS value_approved,
            COALESCE(SUM(CASE WHEN status IN ('rejected', 'flagged_duplicate') THEN COALESCE(total_amount, 0) ELSE 0 END), 0) AS value_flagged
        FROM invoices
        """
    ).fetchone()

    crit_row = conn.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM validation_issues v
        JOIN invoices i ON i.id = v.invoice_id
        WHERE v.severity = 'critical' AND i.status NOT IN ('approved', 'rejected', 'flagged_duplicate')
        """
    ).fetchone()

    risk_rows = conn.execute(
        "SELECT risk_level, COUNT(*) AS cnt FROM invoices GROUP BY risk_level"
    ).fetchall()
    risk_breakdown = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    for r in risk_rows:
        if r["risk_level"] in risk_breakdown:
            risk_breakdown[r["risk_level"]] = r["cnt"]

    recent = list_invoices(conn, limit=6)

    return DashboardStatsOut(
        total_invoices=totals["total"],
        pending_review=totals["pending_review"],
        ready_for_approval=totals["ready_for_approval"],
        approved_count=totals["approved_count"],
        rejected_count=totals["rejected_count"],
        on_hold_count=totals["on_hold_count"],
        flagged_duplicate_count=totals["flagged_duplicate_count"],
        ai_extracted_count=totals["ai_extracted_count"],
        fallback_extracted_count=totals["fallback_extracted_count"],
        critical_issues_open=crit_row["cnt"],
        total_value_pending=round(float(totals["value_pending"] or 0.0), 2),
        total_value_approved=round(float(totals["value_approved"] or 0.0), 2),
        total_value_flagged=round(float(totals["value_flagged"] or 0.0), 2),
        risk_breakdown=risk_breakdown,
        recent_invoices=recent,
    )


def get_history_feed(
    conn: sqlite3.Connection, limit: int = 120
) -> Tuple[List[ProcessingRunOut], List[AuditEventOut]]:
    run_rows = conn.execute(
        """
        SELECT r.*, i.public_id, i.original_filename
        FROM processing_runs r
        JOIN invoices i ON i.id = r.invoice_id
        ORDER BY r.created_at DESC, r.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    runs = [
        ProcessingRunOut(
            id=r["id"],
            invoice_id=r["invoice_id"],
            invoice_public_id=r["public_id"],
            invoice_filename=r["original_filename"],
            stage=r["stage"],
            status=r["status"],
            engine=r["engine"],
            model=r["model"],
            is_ai_extracted=bool(r["is_ai_extracted"]),
            duration_ms=r["duration_ms"],
            summary=r["summary"],
            error_message=r["error_message"],
            metadata=_safe_json_loads(r["metadata_json"], {}),
            created_at=r["created_at"],
        )
        for r in run_rows
    ]

    audit_rows = conn.execute(
        """
        SELECT a.*, i.public_id, i.original_filename
        FROM audit_events a
        JOIN invoices i ON i.id = a.invoice_id
        ORDER BY a.created_at DESC, a.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    audits = [
        AuditEventOut(
            id=r["id"],
            invoice_id=r["invoice_id"],
            invoice_public_id=r["public_id"],
            invoice_filename=r["original_filename"],
            action=r["action"],
            actor=r["actor"],
            from_status=r["from_status"],
            to_status=r["to_status"],
            notes=r["notes"],
            changes=_safe_json_loads(r["changes_json"], {}),
            created_at=r["created_at"],
        )
        for r in audit_rows
    ]

    return runs, audits
