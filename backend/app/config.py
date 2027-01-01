from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and backend/.env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "The Invoice That Almost Got Paid"
    app_version: str = "1.0.0"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    gemini_connect_timeout_seconds: float = 10.0
    gemini_timeout_seconds: float = 45.0
    gemini_max_retries: int = 2
    gemini_api_base: str = "https://generativelanguage.googleapis.com/v1beta"

    enable_heuristic_fallback: bool = True
    tesseract_cmd: str = ""

    max_upload_mb: int = 15
    max_preview_pages: int = 5
    max_multimodal_pages: int = 3

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_path: str = "data/invoices.db"
    upload_dir: str = "data/uploads"
    preview_dir: str = "data/previews"

    arithmetic_tolerance: float = 0.02

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path

    @property
    def db_file(self) -> Path:
        return self.resolve_path(self.database_path)

    @property
    def uploads_path(self) -> Path:
        return self.resolve_path(self.upload_dir)

    @property
    def previews_path(self) -> Path:
        return self.resolve_path(self.preview_dir)

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.max_upload_mb) * 1024 * 1024

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    def detect_tesseract_cmd(self) -> Optional[str]:
        """Locate tesseract binary from config, PATH, or standard Windows install paths."""
        if self.tesseract_cmd and Path(self.tesseract_cmd).is_file():
            return self.tesseract_cmd

        in_path = shutil.which("tesseract")
        if in_path:
            return in_path

        if os.name == "nt":
            candidates = [
                Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
                Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
                Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")),
            ]
            for candidate in candidates:
                if candidate.is_file():
                    return str(candidate)
        return None

    def ensure_directories(self) -> None:
        self.db_file.parent.mkdir(parents=True, exist_ok=True)
        self.uploads_path.mkdir(parents=True, exist_ok=True)
        self.previews_path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings


def redact_secret(text: str, secret: Optional[str] = None) -> str:
    """Mask any occurrence of the configured API key in error strings or logs."""
    if not text:
        return ""
    value = text
    candidate = secret if secret is not None else get_settings().gemini_api_key
    if candidate and len(candidate.strip()) >= 8:
        value = value.replace(candidate.strip(), "[REDACTED]")
    return value
