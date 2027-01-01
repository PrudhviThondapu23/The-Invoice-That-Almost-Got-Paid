import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { RefreshCw, Search, Trash2, Upload } from 'lucide-react';
import { api, formatCurrency, formatDateTime } from '../api/client';
import type { InvoiceSummary } from '../types/invoice';
import { ExtractionSourceBadge, RiskBadge, StatusBadge } from '../components/StatusBadge';

export function QueuePage() {
  const [invoices, setInvoices] = useState<InvoiceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [riskFilter, setRiskFilter] = useState('all');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listInvoices({
        search: search.trim() || undefined,
        status: statusFilter,
        risk_level: riskFilter,
        extraction_source: sourceFilter,
      });
      setInvoices(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load review queue');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, riskFilter, sourceFilter]);

  useEffect(() => {
    const timer = setTimeout(load, 180);
    return () => clearTimeout(timer);
  }, [load]);

  const handleDelete = async (inv: InvoiceSummary) => {
    const confirmed = window.confirm(
      `Delete invoice ${inv.public_id} (${inv.original_filename})? This removes its database record, history, and uploaded file.`
    );
    if (!confirmed) return;
    setDeletingId(inv.id);
    try {
      await api.deleteInvoice(inv.id);
      setInvoices((prev) => prev.filter((item) => item.id !== inv.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete invoice');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">Invoice Review Queue</h1>
          <p className="text-sm text-slate-600 mt-1">
            Filter by workflow status, risk level, or extraction engine to triage flagged submissions first.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <Link
            to="/upload"
            className="inline-flex items-center gap-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white px-3.5 py-2 text-xs font-medium"
          >
            <Upload className="h-3.5 w-3.5" /> Upload Invoice
          </Link>
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search vendor, invoice #, filename, or ID…"
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-xs focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700 focus:border-teal-600 focus:outline-none"
        >
          <option value="all">All Statuses</option>
          <option value="needs_review">Needs Review</option>
          <option value="ready_for_approval">Ready to Approve</option>
          <option value="approved">Approved</option>
          <option value="on_hold">On Hold</option>
          <option value="rejected">Rejected</option>
          <option value="flagged_duplicate">Flagged Duplicate</option>
        </select>

        <select
          value={riskFilter}
          onChange={(e) => setRiskFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700 focus:border-teal-600 focus:outline-none"
        >
          <option value="all">All Risk Levels</option>
          <option value="critical">Critical Risk</option>
          <option value="high">High Risk</option>
          <option value="medium">Medium Risk</option>
          <option value="low">Low Risk</option>
        </select>

        <select
          value={sourceFilter}
          onChange={(e) => setSourceFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700 focus:border-teal-600 focus:outline-none"
        >
          <option value="all">All Sources</option>
          <option value="ai">Gemini AI Only</option>
          <option value="fallback">Fallback / Non-AI Only</option>
        </select>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-xs text-slate-500">Loading invoices…</div>
        ) : invoices.length === 0 ? (
          <div className="p-12 text-center">
            <p className="text-sm font-medium text-slate-800">No matching invoices found</p>
            <p className="text-xs text-slate-500 mt-1">
              Try adjusting filters or upload a new invoice document.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="text-left font-semibold px-4 py-2.5">Invoice # / ID</th>
                  <th className="text-left font-semibold px-4 py-2.5">Vendor</th>
                  <th className="text-left font-semibold px-4 py-2.5">Dates</th>
                  <th className="text-right font-semibold px-4 py-2.5">Total</th>
                  <th className="text-left font-semibold px-4 py-2.5">Issues</th>
                  <th className="text-left font-semibold px-4 py-2.5">Extraction</th>
                  <th className="text-left font-semibold px-4 py-2.5">Risk</th>
                  <th className="text-left font-semibold px-4 py-2.5">Status</th>
                  <th className="text-right font-semibold px-4 py-2.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-4 py-3">
                      <Link
                        to={`/invoices/${inv.id}`}
                        className="font-semibold text-navy-800 hover:text-teal-700 block"
                      >
                        {inv.invoice_number || 'Missing #'}
                      </Link>
                      <span className="text-[11px] text-slate-500 font-mono">{inv.public_id}</span>
                    </td>
                    <td className="px-4 py-3 max-w-[200px]">
                      <p className="truncate font-medium text-slate-800">
                        {inv.vendor_name || <span className="italic text-rose-600">Missing vendor</span>}
                      </p>
                      <p className="truncate text-[11px] text-slate-500" title={inv.original_filename}>
                        {inv.original_filename}
                      </p>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-600 tabular-nums">
                      <div>Inv: {inv.invoice_date || '—'}</div>
                      <div className="text-[11px] text-slate-500">Due: {inv.due_date || '—'}</div>
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums font-semibold text-slate-900">
                      {formatCurrency(inv.total_amount, inv.currency)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap tabular-nums">
                      {inv.critical_count > 0 && (
                        <span className="inline-block mr-1 rounded bg-rose-100 text-rose-800 px-1.5 py-0.5 text-[10px] font-semibold">
                          {inv.critical_count} crit
                        </span>
                      )}
                      {inv.warning_count > 0 && (
                        <span className="inline-block rounded bg-amber-100 text-amber-800 px-1.5 py-0.5 text-[10px] font-semibold">
                          {inv.warning_count} warn
                        </span>
                      )}
                      {inv.critical_count === 0 && inv.warning_count === 0 && (
                        <span className="text-slate-400">Clean</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <ExtractionSourceBadge
                        isAiExtracted={inv.is_ai_extracted}
                        method={inv.extraction_method}
                        model={inv.extraction_model}
                      />
                    </td>
                    <td className="px-4 py-3">
                      <RiskBadge level={inv.risk_level} score={inv.risk_score} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.status} />
                      <div className="text-[10px] text-slate-400 mt-0.5">
                        {formatDateTime(inv.updated_at)}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        <Link
                          to={`/invoices/${inv.id}`}
                          className="rounded-md bg-navy-900 hover:bg-navy-800 text-white px-2.5 py-1.5 text-[11px] font-medium"
                        >
                          Review
                        </Link>
                        <button
                          type="button"
                          onClick={() => handleDelete(inv)}
                          disabled={deletingId === inv.id}
                          className="p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 disabled:opacity-40"
                          title="Delete invoice"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
