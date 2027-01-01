export type InvoiceStatus =
  | 'needs_review'
  | 'ready_for_approval'
  | 'approved'
  | 'rejected'
  | 'on_hold'
  | 'flagged_duplicate';

export type ReviewDecision = 'approved' | 'rejected' | 'on_hold' | 'flagged_duplicate';

export type IssueSeverity = 'info' | 'warning' | 'critical';

export type IssueCategory =
  | 'missing_field'
  | 'arithmetic'
  | 'duplicate'
  | 'date'
  | 'anomaly'
  | 'extraction';

export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';

export interface LineItem {
  id?: number | null;
  position?: number;
  description: string;
  quantity: number | null;
  unit_price: number | null;
  line_total: number | null;
}

export interface ValidationIssue {
  id: number;
  code: string;
  category: IssueCategory;
  severity: IssueSeverity;
  field_path: string | null;
  message: string;
  expected_value: string | null;
  actual_value: string | null;
  related_invoice_id: number | null;
  related_invoice_public_id: string | null;
  related_invoice_number: string | null;
  created_at: string;
}

export interface ProcessingRun {
  id: number;
  invoice_id: number;
  invoice_public_id: string | null;
  invoice_filename: string | null;
  stage: string;
  status: string;
  engine: string;
  model: string | null;
  is_ai_extracted: boolean;
  duration_ms: number;
  summary: string;
  error_message: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AuditEvent {
  id: number;
  invoice_id: number;
  invoice_public_id: string | null;
  invoice_filename: string | null;
  action: string;
  actor: string;
  from_status: string | null;
  to_status: string | null;
  notes: string | null;
  changes: Record<string, unknown>;
  created_at: string;
}

export interface InvoiceSummary {
  id: number;
  public_id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  page_count: number;
  status: InvoiceStatus;
  extraction_method: string;
  extraction_model: string | null;
  is_ai_extracted: boolean;
  text_source: string;
  vendor_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string;
  subtotal: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  risk_score: number;
  risk_level: RiskLevel;
  issue_count: number;
  critical_count: number;
  warning_count: number;
  reviewer_name: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface InvoiceDetail extends InvoiceSummary {
  file_sha256: string;
  extraction_note: string | null;
  ocr_confidence: number | null;
  raw_text: string | null;
  ai_observations: string[];
  purchase_order_number: string | null;
  vendor_tax_id: string | null;
  vendor_address: string | null;
  tax_rate: number | null;
  review_notes: string | null;
  preview_urls: string[];
  file_url: string;
  line_items: LineItem[];
  validation_issues: ValidationIssue[];
  processing_runs: ProcessingRun[];
  audit_events: AuditEvent[];
}

export interface InvoiceUpdatePayload {
  actor: string;
  notes?: string;
  vendor_name: string | null;
  vendor_address: string | null;
  vendor_tax_id: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string;
  purchase_order_number: string | null;
  subtotal: number | null;
  tax_rate: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  line_items: LineItem[];
}

export interface DashboardStats {
  total_invoices: number;
  pending_review: number;
  ready_for_approval: number;
  approved_count: number;
  rejected_count: number;
  on_hold_count: number;
  flagged_duplicate_count: number;
  ai_extracted_count: number;
  fallback_extracted_count: number;
  critical_issues_open: number;
  total_value_pending: number;
  total_value_approved: number;
  total_value_flagged: number;
  risk_breakdown: Record<RiskLevel, number>;
  recent_invoices: InvoiceSummary[];
}

export interface SystemStatus {
  app_name: string;
  app_version: string;
  database_ok: boolean;
  pymupdf_available: boolean;
  tesseract_available: boolean;
  tesseract_path: string | null;
  gemini_configured: boolean;
  gemini_model: string;
  heuristic_fallback_enabled: boolean;
  max_upload_mb: number;
}

export interface GeminiTestResult {
  ok: boolean;
  configured: boolean;
  model: string;
  latency_ms: number | null;
  message: string;
}

export interface HistoryFeed {
  processing_runs: ProcessingRun[];
  audit_events: AuditEvent[];
}
