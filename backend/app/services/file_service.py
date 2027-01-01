from __future__ import annotations

import hashlib
import mimetypes
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Set

from app.config import Settings

ALLOWED_EXTENSIONS: Set[str] = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}

EXTENSION_TO_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


class FileValidationError(ValueError):
    """Raised when an uploaded file fails safety or format validation."""


@dataclass(frozen=True)
class SavedUpload:
    original_filename: str
    stored_filename: str
    file_path: Path
    file_sha256: str
    mime_type: str
    file_size_bytes: int


def _sanitize_original_filename(name: str) -> str:
    base = Path(name or "invoice").name
    cleaned = "".join(ch for ch in base if ch.isalnum() or ch in (" ", ".", "-", "_", "(", ")")).strip()
    return cleaned[:180] or "invoice"


def _matches_magic_bytes(ext: str, content: bytes) -> bool:
    if len(content) < 4:
        return False
    if ext == ".pdf":
        return content[:5] == b"%PDF-" or b"%PDF-" in content[:1024]
    if ext == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return content.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    if ext in (".tif", ".tiff"):
        return content.startswith((b"II*\x00", b"MM\x00*"))
    return False


def validate_and_save_upload(
    filename: str,
    content_type: str | None,
    data: bytes,
    settings: Settings,
) -> SavedUpload:
    if not data:
        raise FileValidationError("Uploaded file is empty.")

    if len(data) > settings.max_upload_bytes:
        raise FileValidationError(
            f"File exceeds the maximum allowed size of {settings.max_upload_mb} MB."
        )

    safe_name = _sanitize_original_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise FileValidationError(f"Unsupported file format '{ext or 'unknown'}'. Allowed: {allowed}.")

    if not _matches_magic_bytes(ext, data):
        raise FileValidationError(
            f"File content does not match the '{ext}' format. Please upload a valid PDF or image invoice."
        )

    expected_mime = EXTENSION_TO_MIME[ext]
    resolved_mime = expected_mime
    if content_type and content_type in EXTENSION_TO_MIME.values() and content_type == expected_mime:
        resolved_mime = content_type
    elif not resolved_mime:
        guessed, _ = mimetypes.guess_type(safe_name)
        resolved_mime = guessed or "application/octet-stream"

    sha256_hash = hashlib.sha256(data).hexdigest()
    stored_filename = f"{uuid.uuid4().hex}{ext}"

    settings.ensure_directories()
    destination = (settings.uploads_path / stored_filename).resolve()
    if settings.uploads_path.resolve() not in destination.parents:
        raise FileValidationError("Invalid upload storage path.")

    destination.write_bytes(data)

    return SavedUpload(
        original_filename=safe_name,
        stored_filename=stored_filename,
        file_path=destination,
        file_sha256=sha256_hash,
        mime_type=resolved_mime,
        file_size_bytes=len(data),
    )


def delete_stored_files(stored_filename: str, public_id: str, settings: Settings) -> None:
    """Best-effort cleanup of stored invoice file and rendered page previews."""
    upload_path = (settings.uploads_path / Path(stored_filename).name).resolve()
    if settings.uploads_path.resolve() in upload_path.parents and upload_path.exists():
        try:
            upload_path.unlink()
        except OSError:
            pass

    preview_dir = (settings.previews_path / Path(public_id).name).resolve()
    if settings.previews_path.resolve() in preview_dir.parents and preview_dir.exists():
        for child in preview_dir.iterdir():
            try:
                if child.is_file():
                    child.unlink()
            except OSError:
                pass
        try:
            preview_dir.rmdir()
        except OSError:
            pass
