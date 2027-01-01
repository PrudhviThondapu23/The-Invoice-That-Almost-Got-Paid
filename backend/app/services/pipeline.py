from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.config import Settings
from app.repositories import invoice_repo
from app.schemas import ExtractedInvoiceData
from app.services.fallback_parser import parse_invoice_text_fallback
from app.services.file_service import SavedUpload
from app.services.gemini_service import GeminiExtractionError, extract_with_gemini
from app.services.ocr_service import OcrResult, extract_document_text_and_previews
from app.services.validator import normalize_invoice_number, normalize_vendor, validate_invoice


@dataclass
class ExtractionOutcome:
    data: ExtractedInvoiceData
    method: str  # gemini_multimodal | gemini_text | heuristic_fallback | manual_entry
    model: Optional[str]
    is_ai_extracted: bool
    note: str
    run_stage: str
    run_status: str
    run_error: Optional[str]
    duration_ms: int
    metadata: Dict[str, Any]


def _run_structured_extraction(ocr: OcrResult, settings: Settings) -> ExtractionOutcome:
    gemini_error: Optional[str] = None

    if settings.gemini_configured:
        try:
            ai_res = extract_with_gemini(ocr.raw_text, ocr.multimodal_images, settings)
            return ExtractionOutcome(
                data=ai_res.data,
                method=ai_res.method,
                model=ai_res.model,
                is_ai_extracted=True,
                note=ai_res.data.confidence_notes
                or f"Structured extraction completed via Gemini API ({ai_res.model}).",
                run_stage="gemini_extraction",
                run_status="success",
                run_error=None,
                duration_ms=ai_res.duration_ms,
                metadata={
                    "usage": ai_res.usage,
                    "images_sent": len(ocr.multimodal_images),
                    "line_items_found": len(ai_res.data.line_items),
                },
            )
        except GeminiExtractionError as exc:
            gemini_error = str(exc)

    if settings.enable_heuristic_fallback:
        started = time.perf_counter()
        fb_data = parse_invoice_text_fallback(ocr.raw_text)
        duration_ms = int((time.perf_counter() - started) * 1000)
        reason = (
            f"Gemini unavailable ({gemini_error}). "
            if gemini_error
            else "GEMINI_API_KEY is not configured. "
        )
        note = (
            f"{reason}Used deterministic non-AI heuristic fallback parser on extracted text. "
            "Review all fields carefully."
        )
        return ExtractionOutcome(
            data=fb_data,
            method="heuristic_fallback",
            model=None,
            is_ai_extracted=False,
            note=note,
            run_stage="heuristic_fallback",
            run_status="warning",
            run_error=gemini_error,
            duration_ms=duration_ms,
            metadata={
                "reason": "gemini_error" if gemini_error else "gemini_not_configured",
                "line_items_found": len(fb_data.line_items),
            },
        )

    return ExtractionOutcome(
        data=ExtractedInvoiceData(
            confidence_notes="AI extraction unavailable and heuristic fallback disabled; manual entry required."
        ),
        method="manual_entry",
        model=None,
        is_ai_extracted=False,
        note=gemini_error or "GEMINI_API_KEY is not configured and fallback parser is disabled.",
        run_stage="gemini_extraction",
        run_status="failed",
        run_error=gemini_error or "GEMINI_API_KEY not configured",
        duration_ms=0,
        metadata={},
    )


def count_previews(public_id: str, settings: Settings) -> int:
    preview_dir = settings.previews_path / public_id
    if not preview_dir.exists():
        return 0
    return sum(1 for p in preview_dir.iterdir() if p.is_file() and p.name.startswith("page_") and p.suffix == ".png")


def process_uploaded_invoice(
    conn: sqlite3.Connection,
    saved: SavedUpload,
    settings: Settings,
    actor: str = "Council AP User",
) -> int:
    public_id = f"INV-{uuid.uuid4().hex[:8].upper()}"

    # 1. Text extraction & OCR + preview generation
    ocr = extract_document_text_and_previews(saved.file_path, saved.mime_type, public_id, settings)

    # 2. Structured extraction (Gemini AI or transparent non-AI fallback)
    extraction = _run_structured_extraction(ocr, settings)

    # 3. Validation (duplicate checks compare against all existing rows)
    existing = invoice_repo.get_other_invoices_for_duplicate_check(conn)
    candidate_dict = {
        "id": None,
        "file_sha256": saved.file_sha256,
        "vendor_name": extraction.data.vendor_name,
        "invoice_number": extraction.data.invoice_number,
        "invoice_date": extraction.data.invoice_date,
        "due_date": extraction.data.due_date,
        "subtotal": extraction.data.subtotal,
        "tax_amount": extraction.data.tax_amount,
        "total_amount": extraction.data.total_amount,
    }
    line_item_dicts = [it.model_dump() for it in extraction.data.line_items]

    val_started = time.perf_counter()
    val = validate_invoice(
        candidate_dict,
        line_item_dicts,
        existing,
        tolerance=settings.arithmetic_tolerance,
        is_ai_extracted=extraction.is_ai_extracted,
        extraction_method=extraction.method,
        ai_observations=extraction.data.suspicious_observations,
        raw_text=ocr.raw_text,
    )
    val_ms = int((time.perf_counter() - val_started) * 1000)

    # 4. Persist invoice + child records
    invoice_id = invoice_repo.create_invoice_record(
        conn,
        {
            "public_id": public_id,
            "original_filename": saved.original_filename,
            "stored_filename": saved.stored_filename,
            "file_sha256": saved.file_sha256,
            "mime_type": saved.mime_type,
            "file_size_bytes": saved.file_size_bytes,
            "page_count": ocr.page_count,
            "status": val.recommended_status,
            "extraction_method": extraction.method,
            "extraction_model": extraction.model,
            "extraction_note": extraction.note,
            "is_ai_extracted": extraction.is_ai_extracted,
            "text_source": ocr.text_source,
            "ocr_confidence": ocr.ocr_confidence,
            "raw_text": ocr.raw_text,
            "ai_observations": extraction.data.suspicious_observations,
            "vendor_name": extraction.data.vendor_name,
            "invoice_number": extraction.data.invoice_number,
            "invoice_date": extraction.data.invoice_date,
            "due_date": extraction.data.due_date,
            "currency": extraction.data.currency or "USD",
            "purchase_order_number": extraction.data.purchase_order_number,
            "vendor_tax_id": extraction.data.vendor_tax_id,
            "vendor_address": extraction.data.vendor_address,
            "subtotal": extraction.data.subtotal,
            "tax_rate": extraction.data.tax_rate,
            "tax_amount": extraction.data.tax_amount,
            "total_amount": extraction.data.total_amount,
            "risk_score": val.risk_score,
            "risk_level": val.risk_level,
            "issue_count": len(val.issues),
        },
    )
    invoice_repo.replace_line_items(conn, invoice_id, extraction.data.line_items)
    invoice_repo.replace_validation_issues(conn, invoice_id, val.issues, val.risk_score, val.risk_level)

    # 5. Record full processing history
    invoice_repo.add_processing_run(
        conn,
        invoice_id=invoice_id,
        stage="upload",
        status="success",
        engine="file_service",
        summary=f"Validated and stored {saved.original_filename} ({saved.file_size_bytes} bytes).",
        metadata={"sha256_prefix": saved.file_sha256[:12], "mime_type": saved.mime_type},
    )
    ocr_status = "warning" if ocr.warnings else ("success" if ocr.raw_text else "warning")
    invoice_repo.add_processing_run(
        conn,
        invoice_id=invoice_id,
        stage="ocr" if ocr.tesseract_used else "text_extraction",
        status=ocr_status,
        engine=ocr.text_source,
        duration_ms=ocr.duration_ms,
        summary=(
            f"Extracted {len(ocr.raw_text)} characters across {ocr.page_count} page(s) via {ocr.text_source}."
        ),
        error_message="; ".join(ocr.warnings) if ocr.warnings else None,
        metadata={"ocr_confidence": ocr.ocr_confidence, "previews_created": len(ocr.preview_paths)},
    )
    if extraction.run_stage == "heuristic_fallback" and extraction.run_error:
        invoice_repo.add_processing_run(
            conn,
            invoice_id=invoice_id,
            stage="gemini_extraction",
            status="failed",
            engine="gemini_api",
            model=settings.gemini_model,
            is_ai_extracted=False,
            summary="Gemini API call failed; fell back to non-AI parser.",
            error_message=extraction.run_error,
        )
    invoice_repo.add_processing_run(
        conn,
        invoice_id=invoice_id,
        stage=extraction.run_stage,
        status=extraction.run_status,
        engine=extraction.method,
        model=extraction.model,
        is_ai_extracted=extraction.is_ai_extracted,
        duration_ms=extraction.duration_ms,
        summary=extraction.note,
        error_message=extraction.run_error if extraction.run_stage == "gemini_extraction" else None,
        metadata=extraction.metadata,
    )
    invoice_repo.add_processing_run(
        conn,
        invoice_id=invoice_id,
        stage="validation",
        status="warning" if any(i.severity in ("warning", "critical") for i in val.issues) else "success",
        engine="decimal_validator",
        duration_ms=val_ms,
        summary=f"Found {len(val.issues)} validation signal(s). Risk: {val.risk_level.upper()} ({val.risk_score}/100).",
        metadata={"risk_score": val.risk_score, "risk_level": val.risk_level},
    )

    invoice_repo.add_audit_event(
        conn,
        invoice_id=invoice_id,
        action="uploaded",
        actor=actor,
        from_status=None,
        to_status=val.recommended_status,
        notes=(
            f"Uploaded {saved.original_filename}. Extraction: {extraction.method}"
            f"{f' ({extraction.model})' if extraction.model else ''}."
        ),
        changes={"is_ai_extracted": extraction.is_ai_extracted, "risk_level": val.risk_level},
    )

    return invoice_id


def reextract_invoice(
    conn: sqlite3.Connection,
    invoice_id: int,
    settings: Settings,
    actor: str = "Council AP Reviewer",
) -> None:
    row = invoice_repo.get_invoice_row(conn, invoice_id)
    if not row:
        raise KeyError("Invoice not found")

    file_path = settings.uploads_path / row["stored_filename"]
    if not file_path.is_file():
        raise FileNotFoundError("Original uploaded invoice file is missing from storage.")

    ocr = extract_document_text_and_previews(file_path, row["mime_type"], row["public_id"], settings)
    extraction = _run_structured_extraction(ocr, settings)

    existing = invoice_repo.get_other_invoices_for_duplicate_check(conn, exclude_invoice_id=invoice_id)
    candidate_dict = {
        "id": invoice_id,
        "file_sha256": row["file_sha256"],
        "vendor_name": extraction.data.vendor_name,
        "invoice_number": extraction.data.invoice_number,
        "invoice_date": extraction.data.invoice_date,
        "due_date": extraction.data.due_date,
        "subtotal": extraction.data.subtotal,
        "tax_amount": extraction.data.tax_amount,
        "total_amount": extraction.data.total_amount,
    }
    val = validate_invoice(
        candidate_dict,
        [it.model_dump() for it in extraction.data.line_items],
        existing,
        tolerance=settings.arithmetic_tolerance,
        is_ai_extracted=extraction.is_ai_extracted,
        extraction_method=extraction.method,
        ai_observations=extraction.data.suspicious_observations,
        raw_text=ocr.raw_text,
    )

    old_status = row["status"]
    now = invoice_repo.utc_now_iso()
    conn.execute(
        """
        UPDATE invoices SET
            extraction_method = ?,
            extraction_model = ?,
            extraction_note = ?,
            is_ai_extracted = ?,
            text_source = ?,
            ocr_confidence = ?,
            raw_text = ?,
            ai_observations_json = ?,
            vendor_name = ?,
            normalized_vendor = ?,
            invoice_number = ?,
            normalized_invoice_number = ?,
            invoice_date = ?,
            due_date = ?,
            currency = ?,
            purchase_order_number = ?,
            vendor_tax_id = ?,
            vendor_address = ?,
            subtotal = ?,
            tax_rate = ?,
            tax_amount = ?,
            total_amount = ?,
            status = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            extraction.method,
            extraction.model,
            extraction.note,
            1 if extraction.is_ai_extracted else 0,
            ocr.text_source,
            ocr.ocr_confidence,
            ocr.raw_text,
            json.dumps(extraction.data.suspicious_observations),
            extraction.data.vendor_name,
            normalize_vendor(extraction.data.vendor_name),
            extraction.data.invoice_number,
            normalize_invoice_number(extraction.data.invoice_number),
            extraction.data.invoice_date,
            extraction.data.due_date,
            extraction.data.currency or "USD",
            extraction.data.purchase_order_number,
            extraction.data.vendor_tax_id,
            extraction.data.vendor_address,
            extraction.data.subtotal,
            extraction.data.tax_rate,
            extraction.data.tax_amount,
            extraction.data.total_amount,
            val.recommended_status,
            now,
            invoice_id,
        ),
    )
    invoice_repo.replace_line_items(conn, invoice_id, extraction.data.line_items)
    invoice_repo.replace_validation_issues(conn, invoice_id, val.issues, val.risk_score, val.risk_level)

    invoice_repo.add_processing_run(
        conn,
        invoice_id=invoice_id,
        stage=extraction.run_stage,
        status=extraction.run_status,
        engine=extraction.method,
        model=extraction.model,
        is_ai_extracted=extraction.is_ai_extracted,
        duration_ms=extraction.duration_ms,
        summary=f"Re-extraction: {extraction.note}",
        error_message=extraction.run_error,
        metadata=extraction.metadata,
    )
    invoice_repo.add_audit_event(
        conn,
        invoice_id=invoice_id,
        action="re_extracted",
        actor=actor,
        from_status=old_status,
        to_status=val.recommended_status,
        notes=f"Re-ran extraction via {extraction.method}.",
        changes={"is_ai_extracted": extraction.is_ai_extracted, "model": extraction.model},
    )


def revalidate_existing_invoice(conn: sqlite3.Connection, invoice_id: int, settings: Settings) -> None:
    row = invoice_repo.get_invoice_row(conn, invoice_id)
    if not row:
        raise KeyError("Invoice not found")
    items = conn.execute(
        "SELECT description, quantity, unit_price, line_total FROM invoice_line_items WHERE invoice_id = ? ORDER BY position",
        (invoice_id,),
    ).fetchall()
    existing = invoice_repo.get_other_invoices_for_duplicate_check(conn, exclude_invoice_id=invoice_id)
    observations = json.loads(row["ai_observations_json"] or "[]")
    val = validate_invoice(
        dict(row),
        [dict(i) for i in items],
        existing,
        tolerance=settings.arithmetic_tolerance,
        is_ai_extracted=bool(row["is_ai_extracted"]),
        extraction_method=row["extraction_method"],
        ai_observations=observations,
        raw_text=row["raw_text"],
    )
    invoice_repo.replace_validation_issues(conn, invoice_id, val.issues, val.risk_score, val.risk_level)
    if row["status"] in ("needs_review", "ready_for_approval"):
        invoice_repo.update_invoice_status(conn, invoice_id, val.recommended_status)
