import { useRef, useState } from 'react';
import { Link, useNavigate, useOutletContext } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileText,
  Loader2,
  Upload,
} from 'lucide-react';
import { api, formatCurrency, formatFileSize } from '../api/client';
import type { InvoiceDetail, SystemStatus } from '../types/invoice';
import { ExtractionSourceBadge, RiskBadge, StatusBadge } from '../components/StatusBadge';

interface UploadResult {
  filename: string;
  size: number;
  status: 'uploading' | 'done' | 'error';
  invoice?: InvoiceDetail;
  error?: string;
}

export function UploadPage() {
  const { systemStatus } = useOutletContext<{ systemStatus: SystemStatus | null }>();
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [actor, setActor] = useState('Council AP Clerk');
  const [dragging, setDragging] = useState(false);
  const [results, setResults] = useState<UploadResult[]>([]);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);

    const initial: UploadResult[] = files.map((f) => ({
      filename: f.name,
      size: f.size,
      status: 'uploading',
    }));
    setResults((prev) => [...initial, ...prev]);

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      try {
        const created = await api.uploadInvoice(file, actor.trim() || 'Council AP Clerk');
        setResults((prev) =>
          prev.map((r) =>
            r.filename === file.name && r.size === file.size && r.status === 'uploading'
              ? { ...r, status: 'done', invoice: created }
              : r
          )
        );
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Upload failed';
        setResults((prev) =>
          prev.map((r) =>
            r.filename === file.name && r.size === file.size && r.status === 'uploading'
              ? { ...r, status: 'error', error: msg }
              : r
          )
        );
      }
    }

    if (inputRef.current) inputRef.current.value = '';
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-navy-900">Upload Invoices</h1>
        <p className="text-sm text-slate-600 mt-1">
          Submit PDF or image invoices (PNG, JPG, WebP, TIFF). Each file goes through text extraction, OCR when needed,{' '}
          {systemStatus?.gemini_configured
            ? `Gemini AI (${systemStatus.gemini_model}) structured extraction`
            : 'non-AI heuristic fallback parsing (Gemini key not configured)'}
          , and automated fraud/math validation.
        </p>
      </div>

      {/* Reviewer / Submitter identity */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <label htmlFor="actor" className="block text-xs font-semibold text-slate-700">
            Submitted By (recorded in Audit Log)
          </label>
          <p className="text-[11px] text-slate-500">Used to attribute the upload event in processing history.</p>
        </div>
        <input
          id="actor"
          type="text"
          value={actor}
          onChange={(e) => setActor(e.target.value)}
          className="w-64 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          placeholder="Your name or role"
        />
      </div>

      {/* Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFiles(e.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
        className={`cursor-pointer rounded-2xl border-2 border-dashed p-12 text-center transition-colors ${
          dragging
            ? 'border-teal-600 bg-teal-50'
            : 'border-slate-300 bg-white hover:border-navy-700 hover:bg-slate-50'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff"
          multiple
          onChange={(e) => handleFiles(e.target.files)}
          className="hidden"
        />
        <div className="mx-auto h-14 w-14 rounded-2xl bg-navy-100 text-navy-800 flex items-center justify-center mb-4">
          <Upload className="h-7 w-7" />
        </div>
        <p className="text-base font-semibold text-navy-900">
          Drop PDF or image invoices here, or click to browse
        </p>
        <p className="mt-1.5 text-xs text-slate-500">
          Supported: PDF, PNG, JPG, JPEG, WebP, TIFF · Max {systemStatus?.max_upload_mb ?? 15} MB per file · Multiple files allowed
        </p>
      </div>

      {/* Upload Pipeline Results */}
      {results.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">Processing Results</h2>
          {results.map((res, idx) => (
            <div
              key={`${res.filename}-${idx}`}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  {res.status === 'uploading' ? (
                    <Loader2 className="h-5 w-5 text-teal-600 animate-spin shrink-0" />
                  ) : res.status === 'done' ? (
                    <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
                  ) : (
                    <AlertCircle className="h-5 w-5 text-rose-600 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-900 truncate flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                      {res.filename}
                    </p>
                    <p className="text-xs text-slate-500">
                      {formatFileSize(res.size)}
                      {res.status === 'uploading' ? ' · Extracting & validating…' : ''}
                    </p>
                  </div>
                </div>

                {res.invoice && (
                  <button
                    type="button"
                    onClick={() => navigate(`/invoices/${res.invoice!.id}`)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white px-3.5 py-2 text-xs font-medium transition-colors"
                  >
                    Open Review
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>

              {res.status === 'error' && (
                <p className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                  {res.error}
                </p>
              )}

              {res.invoice && (
                <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <ExtractionSourceBadge
                      isAiExtracted={res.invoice.is_ai_extracted}
                      method={res.invoice.extraction_method}
                      model={res.invoice.extraction_model}
                    />
                    <RiskBadge level={res.invoice.risk_level} score={res.invoice.risk_score} />
                    <StatusBadge status={res.invoice.status} />
                  </div>
                  <div className="flex flex-wrap items-center gap-4 text-slate-700 tabular-nums">
                    <span>
                      <strong>Vendor:</strong> {res.invoice.vendor_name || '—'}
                    </span>
                    <span>
                      <strong>Invoice #:</strong> {res.invoice.invoice_number || '—'}
                    </span>
                    <span>
                      <strong>Total:</strong> {formatCurrency(res.invoice.total_amount, res.invoice.currency)}
                    </span>
                    <span>
                      <strong>Issues:</strong> {res.invoice.issue_count}
                    </span>
                  </div>
                </div>
              )}
            </div>
          ))}

          <div className="text-right">
            <Link
              to="/queue"
              className="inline-flex items-center gap-1 text-xs font-medium text-navy-700 hover:text-teal-700"
            >
              Go to Review Queue <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
