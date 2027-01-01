from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.database import get_db
from app.schemas import GeminiTestResultOut, SystemStatusOut
from app.services.gemini_service import test_gemini_connection
from app.services.ocr_service import PYMUPDF_AVAILABLE, is_tesseract_ready

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health_check() -> dict:
    return {"status": "ok"}


@router.get("/system/status", response_model=SystemStatusOut)
def system_status() -> SystemStatusOut:
    settings = get_settings()
    db_ok = True
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception:
        db_ok = False

    tess_ok, tess_path = is_tesseract_ready(settings)

    return SystemStatusOut(
        app_name=settings.app_name,
        app_version=settings.app_version,
        database_ok=db_ok,
        pymupdf_available=PYMUPDF_AVAILABLE,
        tesseract_available=tess_ok,
        tesseract_path=tess_path,
        gemini_configured=settings.gemini_configured,
        gemini_model=settings.gemini_model,
        heuristic_fallback_enabled=settings.enable_heuristic_fallback,
        max_upload_mb=settings.max_upload_mb,
    )


@router.post("/system/test-gemini", response_model=GeminiTestResultOut)
def verify_gemini() -> GeminiTestResultOut:
    settings = get_settings()
    ok, latency_ms, message = test_gemini_connection(settings)
    return GeminiTestResultOut(
        ok=ok,
        configured=settings.gemini_configured,
        model=settings.gemini_model,
        latency_ms=latency_ms,
        message=message,
    )
