from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.config import get_settings, redact_secret
from app.database import get_db
from app.repositories import invoice_repo
from app.schemas import (
    DashboardStatsOut,
    HistoryFeedOut,
    InvoiceDecisionRequest,
    InvoiceDetailOut,
    InvoiceSummaryOut,
    InvoiceUpdateRequest,
)
from app.services.file_service import (
    FileValidationError,
    delete_stored_files,
    validate_and_save_upload,
)
from app.services.pipeline import (
    count_previews,
    process_uploaded_invoice,
    reextract_invoice,
    revalidate_existing_invoice,
)

router = APIRouter(prefix="/api", tags=["invoices"])


@router.get("/dashboard", response_model=DashboardStatsOut)
def get_dashboard() -> DashboardStatsOut:
    with get_db() as conn:
        return invoice_repo.get_dashboard_stats(conn)


@router.get("/history", response_model=HistoryFeedOut)
def get_history(limit: int = Query(default=120, ge=1, le=500)) -> HistoryFeedOut:
    with get_db() as conn:
        runs, audits = invoice_repo.get_history_feed(conn, limit=limit)
        return HistoryFeedOut(processing_runs=runs, audit_events=audits)


@router.get("/invoices", response_model=List[InvoiceSummaryOut])
def list_invoices(
    search: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    extraction_source: Optional[str] = Query(default=None),
) -> List[InvoiceSummaryOut]:
    with get_db() as conn:
        return invoice_repo.list_invoices(
            conn,
            search=search,
            status=status,
            risk_level=risk_level,
            extraction_source=extraction_source,
        )


@router.post("/invoices/upload", response_model=InvoiceDetailOut, status_code=201)
async def upload_invoice(
    file: UploadFile = File(...),
    actor: str = Form(default="Council AP User"),
) -> InvoiceDetailOut:
    settings = get_settings()
    data = await file.read()

    try:
        saved = validate_and_save_upload(
            filename=file.filename or "invoice",
            content_type=file.content_type,
            data=data,
            settings=settings,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        with get_db() as conn:
            invoice_id = process_uploaded_invoice(
                conn,
                saved=saved,
                settings=settings,
                actor=(actor.strip() or "Council AP User")[:120],
            )
            detail = invoice_repo.get_invoice_detail(
                conn,
                invoice_id,
                preview_count=count_previews(
                    invoice_repo.get_invoice_row(conn, invoice_id)["public_id"],
                    settings,
                ),
            )
    except ValueError as exc:
        saved.file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        saved.file_path.unlink(missing_ok=True)
        safe_err = redact_secret(str(exc), settings.gemini_api_key)
        raise HTTPException(status_code=500, detail=f"Invoice processing failed: {safe_err}") from exc

    assert detail is not None
    return detail


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetailOut)
def get_invoice(invoice_id: int) -> InvoiceDetailOut:
    settings = get_settings()
    with get_db() as conn:
        row = invoice_repo.get_invoice_row(conn, invoice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        detail = invoice_repo.get_invoice_detail(
            conn, invoice_id, preview_count=count_previews(row["public_id"], settings)
        )
        assert detail is not None
        return detail


@router.get("/invoices/{invoice_id}/file")
def get_invoice_file(invoice_id: int) -> FileResponse:
    settings = get_settings()
    with get_db() as conn:
        row = invoice_repo.get_invoice_row(conn, invoice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        path = (settings.uploads_path / Path(row["stored_filename"]).name).resolve()
        if settings.uploads_path.resolve() not in path.parents or not path.is_file():
            raise HTTPException(status_code=404, detail="Stored invoice file not found.")
        return FileResponse(
            path=str(path),
            media_type=row["mime_type"],
            filename=row["original_filename"],
            headers={"Content-Disposition": f'inline; filename="{row["original_filename"]}"'},
        )


@router.get("/invoices/{invoice_id}/preview/{page_number}")
def get_invoice_preview(invoice_id: int, page_number: int) -> FileResponse:
    settings = get_settings()
    if page_number < 1 or page_number > settings.max_preview_pages:
        raise HTTPException(status_code=404, detail="Preview page not found.")
    with get_db() as conn:
        row = invoice_repo.get_invoice_row(conn, invoice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        preview_path = (settings.previews_path / Path(row["public_id"]).name / f"page_{page_number}.png").resolve()
        if settings.previews_path.resolve() not in preview_path.parents or not preview_path.is_file():
            raise HTTPException(status_code=404, detail="Preview image not available.")
        return FileResponse(path=str(preview_path), media_type="image/png")


@router.put("/invoices/{invoice_id}", response_model=InvoiceDetailOut)
def update_invoice(invoice_id: int, payload: InvoiceUpdateRequest) -> InvoiceDetailOut:
    settings = get_settings()
    with get_db() as conn:
        row = invoice_repo.get_invoice_row(conn, invoice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Invoice not found.")

        fields = payload.model_dump(exclude={"actor", "notes", "line_items"})
        changes = invoice_repo.update_invoice_fields(conn, invoice_id, fields, payload.line_items)
        revalidate_existing_invoice(conn, invoice_id, settings)

        updated_row = invoice_repo.get_invoice_row(conn, invoice_id)
        invoice_repo.add_processing_run(
            conn,
            invoice_id=invoice_id,
            stage="validation",
            status="success",
            engine="decimal_validator",
            summary=f"Re-validated after manual edit ({len(changes)} field group(s) changed).",
            metadata={"changed_fields": list(changes.keys())},
        )
        invoice_repo.add_audit_event(
            conn,
            invoice_id=invoice_id,
            action="fields_edited",
            actor=payload.actor.strip(),
            from_status=row["status"],
            to_status=updated_row["status"],
            notes=payload.notes or "Updated extracted invoice fields and re-ran validations.",
            changes=changes,
        )

        detail = invoice_repo.get_invoice_detail(
            conn, invoice_id, preview_count=count_previews(row["public_id"], settings)
        )
        assert detail is not None
        return detail


@router.post("/invoices/{invoice_id}/decision", response_model=InvoiceDetailOut)
def submit_decision(invoice_id: int, payload: InvoiceDecisionRequest) -> InvoiceDetailOut:
    settings = get_settings()
    with get_db() as conn:
        row = invoice_repo.get_invoice_row(conn, invoice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Invoice not found.")

        old_status = row["status"]
        incoming_notes = (payload.review_notes or "").strip()
        existing_notes = (row["review_notes"] or "").strip()
        existing_reviewer = (row["reviewer_name"] or "").strip()

        # No-op idempotency: skip duplicate audit events and timestamp churn on identical re-submissions
        if (
            old_status == payload.decision
            and existing_reviewer == payload.reviewer_name.strip()
            and existing_notes == incoming_notes
        ):
            detail = invoice_repo.get_invoice_detail(
                conn, invoice_id, preview_count=count_previews(row["public_id"], settings)
            )
            assert detail is not None
            return detail

        invoice_repo.update_invoice_status(
            conn,
            invoice_id,
            new_status=payload.decision,
            reviewer_name=payload.reviewer_name,
            review_notes=incoming_notes or None,
            mark_reviewed=True,
        )
        invoice_repo.add_audit_event(
            conn,
            invoice_id=invoice_id,
            action=payload.decision,
            actor=payload.reviewer_name,
            from_status=old_status,
            to_status=payload.decision,
            notes=incoming_notes or f"Reviewer marked invoice as {payload.decision}.",
        )
        detail = invoice_repo.get_invoice_detail(
            conn, invoice_id, preview_count=count_previews(row["public_id"], settings)
        )
        assert detail is not None
        return detail


@router.post("/invoices/{invoice_id}/reextract", response_model=InvoiceDetailOut)
def reextract(
    invoice_id: int,
    actor: str = Query(default="Council AP Reviewer"),
) -> InvoiceDetailOut:
    settings = get_settings()
    with get_db() as conn:
        row = invoice_repo.get_invoice_row(conn, invoice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        try:
            reextract_invoice(conn, invoice_id, settings, actor=actor)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        detail = invoice_repo.get_invoice_detail(
            conn, invoice_id, preview_count=count_previews(row["public_id"], settings)
        )
        assert detail is not None
        return detail


@router.delete("/invoices/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int) -> None:
    settings = get_settings()
    with get_db() as conn:
        deleted = invoice_repo.delete_invoice_record(conn, invoice_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        stored_filename, public_id = deleted
    delete_stored_files(stored_filename, public_id, settings)
