from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import Settings, redact_secret
from app.schemas import ExtractedInvoiceData, LineItemIn

INVOICE_RESPONSE_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "vendor_name": {"type": "STRING", "nullable": True, "description": "Supplier or vendor legal name"},
        "vendor_address": {"type": "STRING", "nullable": True, "description": "Vendor street/mailing address"},
        "vendor_tax_id": {"type": "STRING", "nullable": True, "description": "Vendor ABN/EIN/VAT/tax ID"},
        "invoice_number": {"type": "STRING", "nullable": True, "description": "Unique invoice identifier"},
        "invoice_date": {"type": "STRING", "nullable": True, "description": "ISO date YYYY-MM-DD if present"},
        "due_date": {"type": "STRING", "nullable": True, "description": "Payment due date YYYY-MM-DD if present"},
        "currency": {"type": "STRING", "nullable": True, "description": "3-letter ISO currency code e.g. USD"},
        "purchase_order_number": {"type": "STRING", "nullable": True, "description": "PO number if referenced"},
        "line_items": {
            "type": "ARRAY",
            "description": "All billed line items exactly as printed on the invoice",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "description": {"type": "STRING"},
                    "quantity": {"type": "NUMBER", "nullable": True},
                    "unit_price": {"type": "NUMBER", "nullable": True},
                    "line_total": {"type": "NUMBER", "nullable": True},
                },
                "required": ["description"],
            },
        },
        "subtotal": {"type": "NUMBER", "nullable": True},
        "tax_rate": {"type": "NUMBER", "nullable": True, "description": "Tax percentage e.g. 8.5 for 8.5%"},
        "tax_amount": {"type": "NUMBER", "nullable": True},
        "total_amount": {"type": "NUMBER", "nullable": True},
        "suspicious_observations": {
            "type": "ARRAY",
            "description": "Short factual notes about suspicious, altered, urgent, or ambiguous elements visible on the invoice",
            "items": {"type": "STRING"},
        },
        "confidence_notes": {
            "type": "STRING",
            "nullable": True,
            "description": "Brief note on legibility or extraction uncertainty",
        },
    },
    "required": ["line_items", "suspicious_observations"],
}

SYSTEM_PROMPT = (
    "You are an expert Accounts Payable document auditor reviewing invoices submitted to a city council. "
    "Extract ONLY facts explicitly visible in the invoice image(s) and/or extracted text. "
    "Rules: "
    "1) Do NOT invent, guess, or auto-correct arithmetic errors — copy the exact printed numbers so our validator can catch discrepancies. "
    "2) Return null for any field that is missing or unreadable. "
    "3) Format invoice_date and due_date as YYYY-MM-DD when unambiguous. "
    "4) For line_items, include every billed row with its exact description, quantity, unit_price, and line_total when printed. "
    "5) In suspicious_observations, list objective anomalies only (e.g. bank account change notice, urgent wire request, overwritten/handwritten figures, mismatched letterhead, missing tax ID, unusually vague descriptions)."
)


class GeminiExtractionError(RuntimeError):
    """Raised when the Gemini API call fails or returns unusable output."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class GeminiExtractionResult:
    data: ExtractedInvoiceData
    model: str
    method: str  # gemini_multimodal | gemini_text
    duration_ms: int
    usage: Dict[str, Any]


def _extract_json_text(payload: Dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        block_reason = (payload.get("promptFeedback") or {}).get("blockReason")
        raise GeminiExtractionError(
            f"Gemini returned no candidates{f' (reason: {block_reason})' if block_reason else ''}."
        )
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text_chunks = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
    combined = "\n".join(text_chunks).strip()
    if not combined:
        raise GeminiExtractionError("Gemini returned an empty response body.")
    return combined


def _normalize_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace(",", "").replace("$", "").strip()
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _coerce_extracted_data(raw_obj: Dict[str, Any]) -> ExtractedInvoiceData:
    line_items: List[LineItemIn] = []
    for item in raw_obj.get("line_items") or []:
        if not isinstance(item, dict):
            continue
        desc = str(item.get("description") or "").strip()
        if not desc:
            continue
        line_items.append(
            LineItemIn(
                description=desc[:500],
                quantity=_normalize_float(item.get("quantity")),
                unit_price=_normalize_float(item.get("unit_price")),
                line_total=_normalize_float(item.get("line_total")),
            )
        )

    observations = [
        str(obs).strip()
        for obs in (raw_obj.get("suspicious_observations") or [])
        if str(obs).strip()
    ]

    def _clean_str(key: str) -> Optional[str]:
        v = raw_obj.get(key)
        if v is None:
            return None
        s = str(v).strip()
        return s or None

    return ExtractedInvoiceData(
        vendor_name=_clean_str("vendor_name"),
        vendor_address=_clean_str("vendor_address"),
        vendor_tax_id=_clean_str("vendor_tax_id"),
        invoice_number=_clean_str("invoice_number"),
        invoice_date=_clean_str("invoice_date"),
        due_date=_clean_str("due_date"),
        currency=(_clean_str("currency") or "USD").upper()[:10],
        purchase_order_number=_clean_str("purchase_order_number"),
        line_items=line_items,
        subtotal=_normalize_float(raw_obj.get("subtotal")),
        tax_rate=_normalize_float(raw_obj.get("tax_rate")),
        tax_amount=_normalize_float(raw_obj.get("tax_amount")),
        total_amount=_normalize_float(raw_obj.get("total_amount")),
        suspicious_observations=observations,
        confidence_notes=_clean_str("confidence_notes"),
    )


RETRYABLE_STATUS_CODES = (429, 500, 502, 503, 504)


def _build_timeout(connect_seconds: float, read_seconds: float) -> httpx.Timeout:
    return httpx.Timeout(
        connect=max(3.0, float(connect_seconds)),
        read=max(10.0, float(read_seconds)),
        write=30.0,
        pool=10.0,
    )


def _retry_delay_seconds(attempt: int, retry_after_header: Optional[str] = None) -> float:
    """Compute exponential backoff delay (1s, 2s, 4s...), honoring Retry-After when valid."""
    if retry_after_header:
        try:
            parsed = float(retry_after_header.strip())
            if parsed > 0:
                return min(parsed, 10.0)
        except ValueError:
            pass
    return min(1.0 * (2 ** attempt), 8.0)


def _format_timeout_error(exc: httpx.TimeoutException, connect_s: float, read_s: float, model: str) -> str:
    if isinstance(exc, httpx.ConnectTimeout):
        return (
            f"Could not connect to Gemini API within {connect_s:.0f}s. "
            "Check network/firewall access and try again."
        )
    if isinstance(exc, httpx.ReadTimeout):
        return (
            f"Gemini model '{model}' did not respond within {read_s:.0f}s (read timeout). "
            "The model may be overloaded — retry or switch GEMINI_MODEL in backend/.env."
        )
    return f"Gemini API request timed out while calling '{model}'."


def _format_http_error(response: httpx.Response, model: str, api_key: str) -> str:
    detail = ""
    try:
        err_json = response.json()
        detail = (err_json.get("error") or {}).get("message") or ""
    except Exception:
        detail = response.text[:240]
    detail = redact_secret(detail, api_key).strip()
    if response.status_code in (401, 403):
        return f"Gemini API authentication failed (HTTP {response.status_code}). Check GEMINI_API_KEY."
    if response.status_code == 404:
        return f"Gemini model '{model}' was not found (HTTP 404). Check GEMINI_MODEL in backend/.env."
    if response.status_code == 429:
        return f"Gemini API rate limit exceeded (HTTP 429). {detail}".strip()
    if response.status_code == 503:
        return (
            f"Gemini model '{model}' is temporarily overloaded (HTTP 503). "
            f"{detail or 'Please retry later or switch GEMINI_MODEL in backend/.env.'}"
        )
    return f"Gemini API returned HTTP {response.status_code}: {detail}".strip()


def _post_with_retry(
    url: str,
    headers: Dict[str, str],
    body: Dict[str, Any],
    *,
    model: str,
    api_key: str,
    connect_timeout_s: float,
    read_timeout_s: float,
    max_retries: int,
) -> Tuple[Optional[httpx.Response], Optional[str], Optional[int], int]:
    """
    POST to Gemini with explicit connect/read timeouts and exponential backoff retries
    for temporary network/overload failures (429/5xx/timeouts).
    Returns: (response, error_message, status_code, attempts_made)
    """
    timeout = _build_timeout(connect_timeout_s, read_timeout_s)
    total_attempts = max(1, max_retries + 1)
    last_error: Optional[str] = None
    last_status: Optional[int] = None

    with httpx.Client(timeout=timeout) as client:
        for attempt in range(total_attempts):
            try:
                response = client.post(url, headers=headers, json=body)
            except httpx.TimeoutException as exc:
                last_error = _format_timeout_error(exc, connect_timeout_s, read_timeout_s, model)
                last_status = None
                if attempt < total_attempts - 1:
                    time.sleep(_retry_delay_seconds(attempt))
                    continue
                return None, last_error, None, attempt + 1
            except httpx.HTTPError as exc:
                last_error = redact_secret(
                    f"Network error contacting Gemini API: {exc}", api_key
                )
                last_status = None
                if isinstance(exc, httpx.ConnectError) and attempt < total_attempts - 1:
                    time.sleep(_retry_delay_seconds(attempt))
                    continue
                return None, last_error, None, attempt + 1

            if response.status_code in RETRYABLE_STATUS_CODES:
                last_status = response.status_code
                last_error = _format_http_error(response, model, api_key)
                if attempt < total_attempts - 1:
                    delay = _retry_delay_seconds(attempt, response.headers.get("Retry-After"))
                    time.sleep(delay)
                    continue
                return response, last_error, last_status, attempt + 1

            if response.status_code >= 400:
                return response, _format_http_error(response, model, api_key), response.status_code, attempt + 1

            return response, None, response.status_code, attempt + 1

    return None, last_error or "Gemini API request failed.", last_status, total_attempts


def extract_with_gemini(
    raw_text: str,
    images: List[Tuple[bytes, str]],
    settings: Settings,
) -> GeminiExtractionResult:
    """Call Gemini REST API with x-goog-api-key header and strict structured JSON schema."""
    if not settings.gemini_configured:
        raise GeminiExtractionError("GEMINI_API_KEY is not configured on the backend.")

    parts: List[Dict[str, Any]] = []
    if images:
        for img_bytes, img_mime in images[: settings.max_multimodal_pages]:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": img_mime,
                        "data": base64.b64encode(img_bytes).decode("ascii"),
                    }
                }
            )

    text_prompt = "Extract all structured invoice fields from this document."
    if raw_text and raw_text.strip():
        truncated = raw_text.strip()[:24000]
        text_prompt += (
            "\n\nExtracted text from PyMuPDF/Tesseract OCR (cross-check against images if attached):\n"
            f"---\n{truncated}\n---"
        )
    parts.append({"text": text_prompt})

    body: Dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "responseSchema": INVOICE_RESPONSE_SCHEMA,
        },
    }

    url = f"{settings.gemini_api_base.rstrip('/')}/models/{settings.gemini_model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": settings.gemini_api_key.strip(),
    }

    started = time.perf_counter()
    response, err_msg, status_code, attempts = _post_with_retry(
        url,
        headers,
        body,
        model=settings.gemini_model,
        api_key=settings.gemini_api_key,
        connect_timeout_s=settings.gemini_connect_timeout_seconds,
        read_timeout_s=settings.gemini_timeout_seconds,
        max_retries=settings.gemini_max_retries,
    )
    duration_ms = int((time.perf_counter() - started) * 1000)

    if err_msg is not None or response is None:
        suffix = f" (after {attempts} attempts)" if attempts > 1 else ""
        raise GeminiExtractionError(f"{err_msg or 'Gemini API request failed.'}{suffix}", status_code=status_code)

    try:
        payload = response.json()
        json_str = _extract_json_text(payload)
        parsed = json.loads(json_str)
        if not isinstance(parsed, dict):
            raise GeminiExtractionError("Gemini structured output was not a JSON object.")
    except GeminiExtractionError:
        raise
    except Exception as exc:
        raise GeminiExtractionError(
            redact_secret(f"Failed to parse Gemini JSON output: {exc}", settings.gemini_api_key)
        ) from exc

    data = _coerce_extracted_data(parsed)
    method = "gemini_multimodal" if images else "gemini_text"
    usage = payload.get("usageMetadata") or {}

    return GeminiExtractionResult(
        data=data,
        model=payload.get("modelVersion") or settings.gemini_model,
        method=method,
        duration_ms=duration_ms,
        usage=usage,
    )


def test_gemini_connection(settings: Settings) -> Tuple[bool, Optional[int], str]:
    """Perform a minimal live check against Gemini without leaking the API key."""
    if not settings.gemini_configured:
        return False, None, "GEMINI_API_KEY is not configured in backend/.env."

    url = f"{settings.gemini_api_base.rstrip('/')}/models/{settings.gemini_model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": settings.gemini_api_key.strip(),
    }
    body = {
        "contents": [{"role": "user", "parts": [{"text": "Reply with the single word OK."}]}],
        # Allow enough tokens for models that spend a few reasoning tokens before text output
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 64},
    }

    read_timeout = min(max(settings.gemini_timeout_seconds, 20.0), 45.0)
    started = time.perf_counter()
    response, err_msg, _status_code, attempts = _post_with_retry(
        url,
        headers,
        body,
        model=settings.gemini_model,
        api_key=settings.gemini_api_key,
        connect_timeout_s=settings.gemini_connect_timeout_seconds,
        read_timeout_s=read_timeout,
        max_retries=1,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    if err_msg is not None or response is None:
        suffix = f" [retried {attempts}x]" if attempts > 1 else ""
        return False, latency_ms, f"{err_msg or 'Connection failed.'}{suffix}"

    try:
        payload = response.json()
        text = _extract_json_text(payload)
        resolved_model = payload.get("modelVersion") or settings.gemini_model
        return True, latency_ms, f"Connected to {resolved_model} (response: '{text[:20]}')."
    except GeminiExtractionError as exc:
        return False, latency_ms, f"Gemini responded HTTP 200 but returned no usable text: {exc}"
    except Exception as exc:
        safe_err = redact_secret(str(exc), settings.gemini_api_key)
        return False, latency_ms, f"Unexpected Gemini response format: {safe_err}"
