from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

InvoiceStatus = Literal[
    "needs_review",
    "ready_for_approval",
    "approved",
    "rejected",
    "on_hold",
    "flagged_duplicate",
]

ReviewDecision = Literal["approved", "rejected", "on_hold", "flagged_duplicate"]

IssueSeverity = Literal["info", "warning", "critical"]

IssueCategory = Literal[
    "missing_field",
    "arithmetic",
    "duplicate",
    "date",
    "anomaly",
    "extraction",
]

RiskLevel = Literal["low", "medium", "high", "critical"]


class LineItemIn(BaseModel):
    description: str = Field(..., min_length=1, max_length=500)
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    line_total: Optional[float] = None

    @field_validator("description")
    @classmethod
    def strip_description(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Line item description cannot be empty")
        return cleaned


class LineItemOut(LineItemIn):
    id: Optional[int] = None
    position: int = 0


class ExtractedInvoiceData(BaseModel):
    vendor_name: Optional[str] = None
    vendor_address: Optional[str] = None
    vendor_tax_id: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    currency: Optional[str] = "USD"
    purchase_order_number: Optional[str] = None
    line_items: List[LineItemIn] = Field(default_factory=list)
    subtotal: Optional[float] = None
    tax_rate: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    suspicious_observations: List[str] = Field(default_factory=list)
    confidence_notes: Optional[str] = None


class ValidationIssueOut(BaseModel):
    id: int
    code: str
    category: IssueCategory
    severity: IssueSeverity
    field_path: Optional[str] = None
    message: str
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    related_invoice_id: Optional[int] = None
    related_invoice_public_id: Optional[str] = None
    related_invoice_number: Optional[str] = None
    created_at: str


class ProcessingRunOut(BaseModel):
    id: int
    invoice_id: int
    invoice_public_id: Optional[str] = None
    invoice_filename: Optional[str] = None
    stage: str
    status: str
    engine: str
    model: Optional[str] = None
    is_ai_extracted: bool
    duration_ms: int
    summary: str
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: str


class AuditEventOut(BaseModel):
    id: int
    invoice_id: int
    invoice_public_id: Optional[str] = None
    invoice_filename: Optional[str] = None
    action: str
    actor: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    notes: Optional[str] = None
    changes: Dict[str, Any] = Field(default_factory=dict)
    created_at: str


class InvoiceSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    public_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    page_count: int
    status: InvoiceStatus
    extraction_method: str
    extraction_model: Optional[str] = None
    is_ai_extracted: bool
    text_source: str
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    currency: str = "USD"
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    risk_score: int
    risk_level: RiskLevel
    issue_count: int
    critical_count: int = 0
    warning_count: int = 0
    reviewer_name: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: str
    updated_at: str


class InvoiceDetailOut(InvoiceSummaryOut):
    file_sha256: str
    extraction_note: Optional[str] = None
    ocr_confidence: Optional[float] = None
    raw_text: Optional[str] = None
    ai_observations: List[str] = Field(default_factory=list)
    purchase_order_number: Optional[str] = None
    vendor_tax_id: Optional[str] = None
    vendor_address: Optional[str] = None
    tax_rate: Optional[float] = None
    review_notes: Optional[str] = None
    preview_urls: List[str] = Field(default_factory=list)
    file_url: str
    line_items: List[LineItemOut] = Field(default_factory=list)
    validation_issues: List[ValidationIssueOut] = Field(default_factory=list)
    processing_runs: List[ProcessingRunOut] = Field(default_factory=list)
    audit_events: List[AuditEventOut] = Field(default_factory=list)


class InvoiceUpdateRequest(BaseModel):
    actor: str = Field(default="Council AP Reviewer", min_length=1, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=1000)

    vendor_name: Optional[str] = Field(default=None, max_length=255)
    vendor_address: Optional[str] = Field(default=None, max_length=500)
    vendor_tax_id: Optional[str] = Field(default=None, max_length=100)
    invoice_number: Optional[str] = Field(default=None, max_length=120)
    invoice_date: Optional[str] = Field(default=None, max_length=32)
    due_date: Optional[str] = Field(default=None, max_length=32)
    currency: Optional[str] = Field(default="USD", max_length=10)
    purchase_order_number: Optional[str] = Field(default=None, max_length=120)
    subtotal: Optional[float] = None
    tax_rate: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    line_items: List[LineItemIn] = Field(default_factory=list)


class InvoiceDecisionRequest(BaseModel):
    decision: ReviewDecision
    reviewer_name: str = Field(..., min_length=1, max_length=120)
    review_notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("reviewer_name")
    @classmethod
    def clean_reviewer(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Reviewer name is required")
        return cleaned


class DashboardStatsOut(BaseModel):
    total_invoices: int
    pending_review: int
    ready_for_approval: int
    approved_count: int
    rejected_count: int
    on_hold_count: int
    flagged_duplicate_count: int
    ai_extracted_count: int
    fallback_extracted_count: int
    critical_issues_open: int
    total_value_pending: float
    total_value_approved: float
    total_value_flagged: float
    risk_breakdown: Dict[str, int]
    recent_invoices: List[InvoiceSummaryOut]


class SystemStatusOut(BaseModel):
    app_name: str
    app_version: str
    database_ok: bool
    pymupdf_available: bool
    tesseract_available: bool
    tesseract_path: Optional[str] = None
    gemini_configured: bool
    gemini_model: str
    heuristic_fallback_enabled: bool
    max_upload_mb: int


class GeminiTestResultOut(BaseModel):
    ok: bool
    configured: bool
    model: str
    latency_ms: Optional[int] = None
    message: str


class HistoryFeedOut(BaseModel):
    processing_runs: List[ProcessingRunOut]
    audit_events: List[AuditEventOut]
