from __future__ import annotations

import io
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageEnhance, ImageOps

from app.config import Settings

try:
    import fitz  # PyMuPDF

    PYMUPDF_AVAILABLE = True
except Exception:
    fitz = None
    PYMUPDF_AVAILABLE = False

try:
    import pytesseract

    PYTESSERACT_IMPORTED = True
except Exception:
    pytesseract = None
    PYTESSERACT_IMPORTED = False


@dataclass
class OcrResult:
    raw_text: str
    page_count: int
    text_source: str  # pymupdf_text | tesseract_ocr | hybrid | none
    ocr_confidence: Optional[float] = None
    preview_paths: List[Path] = field(default_factory=list)
    multimodal_images: List[Tuple[bytes, str]] = field(default_factory=list)
    tesseract_used: bool = False
    warnings: List[str] = field(default_factory=list)
    duration_ms: int = 0


def is_tesseract_ready(settings: Settings) -> Tuple[bool, Optional[str]]:
    if not PYTESSERACT_IMPORTED:
        return False, None
    cmd = settings.detect_tesseract_cmd()
    return (cmd is not None), cmd


def _preprocess_for_ocr(image: Image.Image) -> Image.Image:
    """Improve contrast and legibility for scanned or photographed invoices."""
    rgb = ImageOps.exif_transpose(image).convert("RGB")
    gray = ImageOps.grayscale(rgb)
    # Upscale small images for better Tesseract accuracy
    if gray.width < 1200:
        scale = min(2.5, 1600 / max(gray.width, 1))
        gray = gray.resize(
            (int(gray.width * scale), int(gray.height * scale)),
            Image.Resampling.LANCZOS,
        )
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = ImageEnhance.Sharpness(gray).enhance(1.6)
    return gray


def _run_tesseract(image: Image.Image, tesseract_cmd: str) -> Tuple[str, Optional[float]]:
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    processed = _preprocess_for_ocr(image)
    config = "--oem 3 --psm 6"
    text = pytesseract.image_to_string(processed, config=config) or ""

    confidence_values: List[float] = []
    try:
        data = pytesseract.image_to_data(
            processed,
            output_type=pytesseract.Output.DICT,
            config=config,
        )
        for conf_raw, word in zip(data.get("conf", []), data.get("text", [])):
            if not str(word).strip():
                continue
            try:
                conf = float(conf_raw)
                if conf >= 0:
                    confidence_values.append(conf)
            except (TypeError, ValueError):
                continue
    except Exception:
        pass

    avg_conf = round(sum(confidence_values) / len(confidence_values), 1) if confidence_values else None
    return text.strip(), avg_conf


def _image_to_png_bytes(image: Image.Image, max_width: int = 1600) -> bytes:
    rgb = ImageOps.exif_transpose(image).convert("RGB")
    if rgb.width > max_width:
        ratio = max_width / float(rgb.width)
        rgb = rgb.resize((max_width, int(rgb.height * ratio)), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgb.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def extract_document_text_and_previews(
    file_path: Path,
    mime_type: str,
    public_id: str,
    settings: Settings,
) -> OcrResult:
    started = time.perf_counter()
    warnings: List[str] = []
    preview_dir = settings.previews_path / public_id
    preview_dir.mkdir(parents=True, exist_ok=True)

    tess_ok, tess_cmd = is_tesseract_ready(settings)

    preview_paths: List[Path] = []
    multimodal_images: List[Tuple[bytes, str]] = []
    tesseract_used = False
    confidences: List[float] = []

    if mime_type == "application/pdf":
        if not PYMUPDF_AVAILABLE:
            return OcrResult(
                raw_text="",
                page_count=1,
                text_source="none",
                warnings=["PyMuPDF is not installed; cannot parse PDF pages."],
                duration_ms=int((time.perf_counter() - started) * 1000),
            )

        try:
            doc = fitz.open(str(file_path))
        except Exception as exc:
            raise ValueError(f"Could not open PDF file: {exc}") from exc

        try:
            page_count = max(1, len(doc))
            if len(doc) == 0:
                raise ValueError("The uploaded PDF contains zero pages.")

            pymupdf_pages_text: List[str] = []
            ocr_pages_text: List[str] = []
            used_native = False

            for idx, page in enumerate(doc):
                if idx >= 15:
                    warnings.append("PDF exceeds 15 pages; extraction focused on the first 15 pages.")
                    break

                native_text = (page.get_text("text") or "").strip()
                alpha_count = sum(1 for ch in native_text if ch.isalnum())

                page_image: Optional[Image.Image] = None
                if idx < settings.max_preview_pages or (alpha_count < 40 and idx < 5):
                    matrix = fitz.Matrix(200 / 72.0, 200 / 72.0)
                    pix = page.get_pixmap(matrix=matrix, alpha=False)
                    png_bytes = pix.tobytes("png")
                    page_image = Image.open(io.BytesIO(png_bytes))

                    if idx < settings.max_preview_pages:
                        preview_file = preview_dir / f"page_{idx + 1}.png"
                        preview_file.write_bytes(png_bytes)
                        preview_paths.append(preview_file)

                    if idx < settings.max_multimodal_pages:
                        multimodal_images.append((_image_to_png_bytes(page_image), "image/png"))

                if alpha_count >= 40:
                    used_native = True
                    pymupdf_pages_text.append(f"--- Page {idx + 1} ---\n{native_text}")
                elif page_image is not None:
                    if tess_ok and tess_cmd:
                        ocr_text, conf = _run_tesseract(page_image, tess_cmd)
                        tesseract_used = True
                        if conf is not None:
                            confidences.append(conf)
                        if ocr_text:
                            ocr_pages_text.append(f"--- Page {idx + 1} (OCR) ---\n{ocr_text}")
                        elif native_text:
                            used_native = True
                            pymupdf_pages_text.append(f"--- Page {idx + 1} ---\n{native_text}")
                    else:
                        warnings.append(
                            f"Page {idx + 1} appears scanned (sparse embedded text), and Tesseract OCR is not available."
                        )
                        if native_text:
                            used_native = True
                            pymupdf_pages_text.append(f"--- Page {idx + 1} ---\n{native_text}")

            combined_parts = pymupdf_pages_text + ocr_pages_text
            raw_text = "\n\n".join(combined_parts).strip()

            if used_native and tesseract_used:
                text_source = "hybrid"
            elif tesseract_used:
                text_source = "tesseract_ocr"
            elif used_native:
                text_source = "pymupdf_text"
            else:
                text_source = "none"

            avg_conf = round(sum(confidences) / len(confidences), 1) if confidences else None

            return OcrResult(
                raw_text=raw_text,
                page_count=page_count,
                text_source=text_source,
                ocr_confidence=avg_conf,
                preview_paths=preview_paths,
                multimodal_images=multimodal_images,
                tesseract_used=tesseract_used,
                warnings=warnings,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        finally:
            doc.close()

    # Image file workflow
    try:
        img = Image.open(str(file_path))
        img.load()
    except Exception as exc:
        raise ValueError(f"Could not read image file: {exc}") from exc

    png_bytes = _image_to_png_bytes(img, max_width=1800)
    preview_file = preview_dir / "page_1.png"
    preview_file.write_bytes(png_bytes)
    preview_paths.append(preview_file)
    multimodal_images.append((_image_to_png_bytes(img, max_width=1600), "image/png"))

    raw_text = ""
    avg_conf: Optional[float] = None
    text_source = "none"

    if tess_ok and tess_cmd:
        raw_text, avg_conf = _run_tesseract(img, tess_cmd)
        tesseract_used = True
        text_source = "tesseract_ocr" if raw_text else "none"
        if not raw_text:
            warnings.append("Tesseract OCR completed but detected no readable text on the image.")
    else:
        warnings.append(
            "Tesseract OCR is not installed; image text could not be OCR-extracted locally."
        )

    return OcrResult(
        raw_text=raw_text,
        page_count=1,
        text_source=text_source,
        ocr_confidence=avg_conf,
        preview_paths=preview_paths,
        multimodal_images=multimodal_images,
        tesseract_used=tesseract_used,
        warnings=warnings,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
