import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  CopyX,
  FileWarning,
  PauseCircle,
  RefreshCw,
  Save,
  Trash2,
  XCircle,
} from 'lucide-react';
import { api, formatDateTime, formatFileSize } from '../api/client';
import type { InvoiceDetail, LineItem, ReviewDecision } from '../types/invoice';
import { InvoiceViewer } from '../components/InvoiceViewer';
import { LineItemsEditor } from '../components/LineItemsEditor';
import { ExtractionSourceBadge, RiskBadge, StatusBadge } from '../components/StatusBadge';
import { AuditEventsList, ProcessingRunsList } from '../components/Timeline';
import { ValidationPanel } from '../components/ValidationPanel';

interface FormState {
  vendor_name: string;
  vendor_address: string;
  vendor_tax_id: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  currency: string;
  purchase_order_number: string;
  subtotal: string;
  tax_rate: string;
  tax_amount: string;
  total_amount: string;
  line_items: LineItem[];
}

function toFormState(inv: InvoiceDetail): FormState {
  return {
    vendor_name: inv.vendor_name ?? '',
    vendor_address: inv.vendor_address ?? '',
    vendor_tax_id: inv.vendor_tax_id ?? '',
    invoice_number: inv.invoice_number ?? '',
    invoice_date: inv.invoice_date ?? '',
    due_date: inv.due_date ?? '',
    currency: inv.currency || 'USD',
    purchase_order_number: inv.purchase_order_number ?? '',
    subtotal: inv.subtotal !== null && inv.subtotal !== undefined ? String(inv.subtotal) : '',
    tax_rate: inv.tax_rate !== null && inv.tax_rate !== undefined ? String(inv.tax_rate) : '',
    tax_amount: inv.tax_amount !== null && inv.tax_amount !== undefined ? String(inv.tax_amount) : '',
    total_amount:
      inv.total_amount !== null && inv.total_amount !== undefined ? String(inv.total_amount) : '',
    line_items: inv.line_items.map((it) => ({
      description: it.description,
      quantity: it.quantity,
      unit_price: it.unit_price,
      line_total: it.line_total,
    })),
  };
}

function parseOptionalNumber(raw: string): number | null {
  const cleaned = raw.trim();
  if (!cleaned) return null;
  const num = Number(cleaned);
  return Number.isFinite(num) ? num : null;
}

export function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const invoiceId = Number(id);

  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [reextracting, setReextracting] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [reviewerName, setReviewerName] = useState('Council AP Officer');
  const [reviewNotes, setReviewNotes] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [activeTab, setActiveTab] = useState<'fields' | 'raw_text' | 'history'>('fields');
  const [toast, setToast] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const load = useCallback(async () => {
    if (!Number.isFinite(invoiceId)) return;
    setLoading(true);
    try {
      const data = await api.getInvoice(invoiceId);
      setInvoice(data);
      setForm(toFormState(data));
      if (data.reviewer_name) setReviewerName(data.reviewer_name);
      if (data.review_notes) setReviewNotes(data.review_notes);
    } catch (err) {
      setToast({
        type: 'error',
        text: err instanceof Error ? err.message : 'Failed to load invoice',
      });
    } finally {
      setLoading(false);
    }
  }, [invoiceId]);

  useEffect(() => {
    load();
  }, [load]);

  const showToast = (type: 'success' | 'error', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => {
      setToast((curr) => (curr?.text === text ? null : curr));
    }, 5000);
  };

  const handleSave = async () => {
    if (!form || !invoice) return;
    setSaving(true);
    try {
      const cleanedItems = form.line_items.filter((it) => it.description.trim().length > 0);
      const updated = await api.updateInvoice(invoice.id, {
        actor: reviewerName.trim() || 'Council AP Officer',
        notes: editNotes.trim() || undefined,
        vendor_name: form.vendor_name.trim() || null,
        vendor_address: form.vendor_address.trim() || null,
        vendor_tax_id: form.vendor_tax_id.trim() || null,
        invoice_number: form.invoice_number.trim() || null,
        invoice_date: form.invoice_date.trim() || null,
        due_date: form.due_date.trim() || null,
        currency: (form.currency.trim() || 'USD').toUpperCase(),
        purchase_order_number: form.purchase_order_number.trim() || null,
        subtotal: parseOptionalNumber(form.subtotal),
        tax_rate: parseOptionalNumber(form.tax_rate),
        tax_amount: parseOptionalNumber(form.tax_amount),
        total_amount: parseOptionalNumber(form.total_amount),
        line_items: cleanedItems,
      });
      setInvoice(updated);
      setForm(toFormState(updated));
      setEditNotes('');
      showToast('success', 'Changes saved and validations recalculated.');
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : 'Failed to save changes');
    } finally {
      setSaving(false);
    }
  };

  const handleDecision = async (decision: ReviewDecision) => {
    if (!invoice) return;
    if (!reviewerName.trim()) {
      showToast('error', 'Please enter a reviewer name before submitting a decision.');
      return;
    }
    setDeciding(true);
    try {
      const updated = await api.submitDecision(
        invoice.id,
        decision,
        reviewerName.trim(),
        reviewNotes.trim()
      );
      setInvoice(updated);
      showToast('success', `Invoice marked as ${decision.replace(/_/g, ' ')}.`);
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : 'Decision submission failed');
    } finally {
      setDeciding(false);
    }
  };

  const handleReextract = async () => {
    if (!invoice) return;
    setReextracting(true);
    try {
      const updated = await api.reextractInvoice(
        invoice.id,
        reviewerName.trim() || 'Council AP Officer'
      );
      setInvoice(updated);
      setForm(toFormState(updated));
      showToast(
        'success',
        updated.is_ai_extracted
          ? `Re-extracted with Gemini AI (${updated.extraction_model}).`
          : 'Re-extracted using non-AI fallback parser (Gemini unavailable).'
      );
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : 'Re-extraction failed');
    } finally {
      setReextracting(false);
    }
  };

  const handleDelete = async () => {
    if (!invoice) return;
    if (!window.confirm(`Permanently delete ${invoice.public_id} (${invoice.original_filename})?`)) {
      return;
    }
    try {
      await api.deleteInvoice(invoice.id);
      navigate('/queue');
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : 'Failed to delete invoice');
    }
  };

  if (loading) {
    return <div className="py-12 text-sm text-slate-500">Loading invoice workspace…</div>;
  }

  if (!invoice || !form) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800 space-y-3">
        <p>{toast?.text || 'Invoice not found.'}</p>
        <Link to="/queue" className="inline-flex items-center gap-1 underline font-medium">
          <ArrowLeft className="h-4 w-4" /> Back to Review Queue
        </Link>
      </div>
    );
  }

  const subVal = parseOptionalNumber(form.subtotal);
  const taxVal = parseOptionalNumber(form.tax_amount);
  const totVal = parseOptionalNumber(form.total_amount);
  const expectedTotal = subVal !== null ? Number((subVal + (taxVal ?? 0)).toFixed(2)) : null;
  const liveMathMismatch =
    expectedTotal !== null && totVal !== null && Math.abs(expectedTotal - totVal) > 0.02;

  return (
    <div className="space-y-4">
      {/* Header Bar */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1.5">
          <Link
            to="/queue"
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-navy-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Review Queue
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-bold text-navy-900">
              {invoice.invoice_number ? `Invoice ${invoice.invoice_number}` : invoice.public_id}
            </h1>
            <StatusBadge status={invoice.status} />
            <RiskBadge level={invoice.risk_level} score={invoice.risk_score} />
            <ExtractionSourceBadge
              isAiExtracted={invoice.is_ai_extracted}
              method={invoice.extraction_method}
              model={invoice.extraction_model}
            />
          </div>
          <p className="text-xs text-slate-500 font-mono">
            {invoice.public_id} · {invoice.original_filename} ({formatFileSize(invoice.file_size_bytes)}) ·
            Text: {invoice.text_source}
            {invoice.ocr_confidence !== null ? ` (${invoice.ocr_confidence}% OCR conf)` : ''} ·
            SHA-256: {invoice.file_sha256.slice(0, 12)}…
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleReextract}
            disabled={reextracting}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${reextracting ? 'animate-spin' : ''}`} />
            {reextracting ? 'Re-extracting…' : 'Re-run Extraction'}
          </button>
          <button
            type="button"
            onClick={handleDelete}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white hover:bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700"
          >
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </button>
        </div>
      </div>

      {/* Feedback Banner */}
      {toast && (
        <div
          className={`rounded-lg border px-4 py-2.5 text-xs font-medium ${
            toast.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : 'border-rose-200 bg-rose-50 text-rose-800'
          }`}
        >
          {toast.text}
        </div>
      )}

      {/* Non-AI Transparency Banner */}
      {!invoice.is_ai_extracted && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 flex items-start gap-2.5">
          <FileWarning className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Non-AI Extraction Notice</p>
            <p className="mt-0.5 leading-relaxed">
              {invoice.extraction_note ||
                'These fields were parsed by the deterministic heuristic fallback parser (NOT Gemini AI). Verify every value against the original invoice image before approving.'}
            </p>
          </div>
        </div>
      )}

      {/* Main Split Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left: Original Document Viewer */}
        <div className="xl:col-span-5 xl:sticky xl:top-5 h-[calc(100vh-140px)] min-h-[580px]">
          <InvoiceViewer
            previewUrls={invoice.preview_urls}
            fileUrl={invoice.file_url}
            originalFilename={invoice.original_filename}
            mimeType={invoice.mime_type}
            pageCount={invoice.page_count}
          />
        </div>

        {/* Right: Findings + Editable Form + Decision */}
        <div className="xl:col-span-7 space-y-5">
          {/* Validation Findings */}
          <ValidationPanel issues={invoice.validation_issues} />

          {/* Tabs */}
          <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            <div className="flex border-b border-slate-200 bg-slate-50 px-2 pt-2 gap-1">
              {[
                { key: 'fields' as const, label: 'Extracted Fields (Editable)' },
                { key: 'raw_text' as const, label: 'OCR / PDF Raw Text' },
                {
                  key: 'history' as const,
                  label: `Audit & Runs (${invoice.audit_events.length + invoice.processing_runs.length})`,
                },
              ].map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setActiveTab(t.key)}
                  className={`px-3.5 py-2 text-xs font-semibold rounded-t-lg border-b-2 transition-colors ${
                    activeTab === t.key
                      ? 'bg-white text-navy-900 border-teal-600'
                      : 'text-slate-500 border-transparent hover:text-slate-800'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {activeTab === 'fields' && (
              <div className="p-5 space-y-5">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="sm:col-span-2">
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      Vendor Name *
                    </label>
                    <input
                      type="text"
                      value={form.vendor_name}
                      onChange={(e) => setForm({ ...form, vendor_name: e.target.value })}
                      placeholder="Vendor legal name"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      Invoice Number *
                    </label>
                    <input
                      type="text"
                      value={form.invoice_number}
                      onChange={(e) => setForm({ ...form, invoice_number: e.target.value })}
                      placeholder="e.g. INV-2026-1042"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      PO Number
                    </label>
                    <input
                      type="text"
                      value={form.purchase_order_number}
                      onChange={(e) => setForm({ ...form, purchase_order_number: e.target.value })}
                      placeholder="Optional"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      Invoice Date (YYYY-MM-DD)
                    </label>
                    <input
                      type="text"
                      value={form.invoice_date}
                      onChange={(e) => setForm({ ...form, invoice_date: e.target.value })}
                      placeholder="YYYY-MM-DD"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      Due Date (YYYY-MM-DD)
                    </label>
                    <input
                      type="text"
                      value={form.due_date}
                      onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                      placeholder="YYYY-MM-DD"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      Vendor Tax ID / EIN / ABN
                    </label>
                    <input
                      type="text"
                      value={form.vendor_tax_id}
                      onChange={(e) => setForm({ ...form, vendor_tax_id: e.target.value })}
                      placeholder="Optional"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      Currency
                    </label>
                    <input
                      type="text"
                      value={form.currency}
                      onChange={(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })}
                      maxLength={10}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                      Vendor Address
                    </label>
                    <input
                      type="text"
                      value={form.vendor_address}
                      onChange={(e) => setForm({ ...form, vendor_address: e.target.value })}
                      placeholder="Optional mailing address"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                    />
                  </div>
                </div>

                {/* Line Items */}
                <div className="pt-3 border-t border-slate-200">
                  <LineItemsEditor
                    items={form.line_items}
                    onChange={(next) => setForm({ ...form, line_items: next })}
                  />
                </div>

                {/* Totals */}
                <div className="pt-3 border-t border-slate-200 space-y-3">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div>
                      <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                        Subtotal
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        value={form.subtotal}
                        onChange={(e) => setForm({ ...form, subtotal: e.target.value })}
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-right font-mono tabular-nums focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                        Tax Rate (%)
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        value={form.tax_rate}
                        onChange={(e) => setForm({ ...form, tax_rate: e.target.value })}
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-right font-mono tabular-nums focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                        Tax Amount
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        value={form.tax_amount}
                        onChange={(e) => setForm({ ...form, tax_amount: e.target.value })}
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-right font-mono tabular-nums focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                        Total Amount *
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        value={form.total_amount}
                        onChange={(e) => setForm({ ...form, total_amount: e.target.value })}
                        className={`w-full rounded-lg border px-3 py-2 text-sm text-right font-mono tabular-nums font-bold focus:outline-none focus:ring-1 ${
                          liveMathMismatch
                            ? 'border-rose-400 bg-rose-50 text-rose-900 focus:border-rose-600 focus:ring-rose-600'
                            : 'border-slate-300 text-navy-900 focus:border-teal-600 focus:ring-teal-600'
                        }`}
                      />
                    </div>
                  </div>

                  {liveMathMismatch && (
                    <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 flex items-center gap-2">
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                      <span>
                        Live arithmetic mismatch: Subtotal + Tax ={' '}
                        <strong className="font-mono">{expectedTotal?.toFixed(2)}</strong>, but Total
                        is <strong className="font-mono">{totVal?.toFixed(2)}</strong>.
                      </span>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                    <input
                      type="text"
                      value={editNotes}
                      onChange={(e) => setEditNotes(e.target.value)}
                      placeholder="Optional note describing manual corrections…"
                      className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-teal-600 focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={handleSave}
                      disabled={saving}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white px-4 py-2 text-xs font-semibold disabled:opacity-50"
                    >
                      <Save className="h-3.5 w-3.5" />
                      {saving ? 'Saving & Re-validating…' : 'Save & Re-validate'}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'raw_text' && (
              <div className="p-5 space-y-2">
                <div className="flex items-center justify-between text-xs text-slate-600">
                  <span>Source: <strong className="font-mono">{invoice.text_source}</strong></span>
                  {invoice.ocr_confidence !== null && (
                    <span>Average OCR Confidence: <strong>{invoice.ocr_confidence}%</strong></span>
                  )}
                </div>
                <pre className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs font-mono text-slate-800 whitespace-pre-wrap max-h-[420px] overflow-auto leading-relaxed">
                  {invoice.raw_text || '(No text extracted from this document.)'}
                </pre>
              </div>
            )}

            {activeTab === 'history' && (
              <div className="p-5 space-y-5">
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600 mb-2.5">
                    Human Audit Trail
                  </h4>
                  <AuditEventsList events={invoice.audit_events} />
                </div>
                <div className="pt-4 border-t border-slate-200">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600 mb-2.5">
                    Extraction & Validation Runs
                  </h4>
                  <ProcessingRunsList runs={invoice.processing_runs} />
                </div>
              </div>
            )}
          </div>

          {/* Human Approval Decision Card */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-navy-900">Human Review Decision</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Payment approval requires an explicit city council officer sign-off.
                </p>
              </div>
              {invoice.reviewed_at && (
                <span className="text-[11px] text-slate-500">
                  Last decision by <strong>{invoice.reviewer_name}</strong> ·{' '}
                  {formatDateTime(invoice.reviewed_at)}
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                  Reviewer Name *
                </label>
                <input
                  type="text"
                  value={reviewerName}
                  onChange={(e) => setReviewerName(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1">
                  Decision Notes / Rationale
                </label>
                <input
                  type="text"
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Document approval justification, vendor query, or fraud concern…"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                />
              </div>
            </div>

            {(() => {
              const savedInputsMatch =
                (invoice.reviewer_name ?? '').trim() === reviewerName.trim() &&
                (invoice.review_notes ?? '').trim() === reviewNotes.trim();
              const isSaved = (d: ReviewDecision) => invoice.status === d;
              const isNoop = (d: ReviewDecision) => isSaved(d) && savedInputsMatch;
              const buttonClass = (d: ReviewDecision, activeColor: string, ringColor: string) =>
                `inline-flex items-center justify-center gap-1.5 rounded-lg ${activeColor} text-white px-3 py-2.5 text-xs font-semibold disabled:opacity-50 ${
                  isSaved(d) ? `ring-2 ring-offset-2 ${ringColor}` : ''
                }`;
              const buttonTitle = (d: ReviewDecision) =>
                isNoop(d)
                  ? 'Already saved with the current reviewer and notes'
                  : isSaved(d)
                  ? 'Click to save updated reviewer name or notes'
                  : undefined;

              return (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  <button
                    type="button"
                    disabled={deciding || isNoop('approved')}
                    onClick={() => handleDecision('approved')}
                    title={buttonTitle('approved')}
                    className={buttonClass('approved', 'bg-emerald-700 hover:bg-emerald-600', 'ring-emerald-600')}
                  >
                    <CheckCircle2 className="h-4 w-4" /> Approve{isSaved('approved') ? ' (Current)' : ''}
                  </button>
                  <button
                    type="button"
                    disabled={deciding || isNoop('on_hold')}
                    onClick={() => handleDecision('on_hold')}
                    title={buttonTitle('on_hold')}
                    className={buttonClass('on_hold', 'bg-sky-700 hover:bg-sky-600', 'ring-sky-600')}
                  >
                    <PauseCircle className="h-4 w-4" /> Hold / Query{isSaved('on_hold') ? ' (Current)' : ''}
                  </button>
                  <button
                    type="button"
                    disabled={deciding || isNoop('flagged_duplicate')}
                    onClick={() => handleDecision('flagged_duplicate')}
                    title={buttonTitle('flagged_duplicate')}
                    className={buttonClass('flagged_duplicate', 'bg-amber-700 hover:bg-amber-600', 'ring-amber-600')}
                  >
                    <CopyX className="h-4 w-4" /> Flag Duplicate{isSaved('flagged_duplicate') ? ' (Current)' : ''}
                  </button>
                  <button
                    type="button"
                    disabled={deciding || isNoop('rejected')}
                    onClick={() => handleDecision('rejected')}
                    title={buttonTitle('rejected')}
                    className={buttonClass('rejected', 'bg-rose-700 hover:bg-rose-600', 'ring-rose-600')}
                  >
                    <XCircle className="h-4 w-4" /> Reject{isSaved('rejected') ? ' (Current)' : ''}
                  </button>
                </div>
              );
            })()}
          </div>
        </div>
      </div>
    </div>
  );
}
