import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  ClipboardList,
  DollarSign,
  FileWarning,
  ShieldAlert,
  Upload,
} from 'lucide-react';
import { api, formatCurrency, formatDateTime } from '../api/client';
import type { DashboardStats } from '../types/invoice';
import { ExtractionSourceBadge, RiskBadge, StatusBadge } from '../components/StatusBadge';

export function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getDashboard()
      .then(setStats)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load dashboard'));
  }, []);

  if (error) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error}
      </div>
    );
  }

  if (!stats) {
    return <div className="py-12 text-sm text-slate-500">Loading AP overview…</div>;
  }

  const totalForBars = Math.max(1, stats.total_invoices);
  const riskItems = [
    { key: 'critical', label: 'Critical', count: stats.risk_breakdown.critical ?? 0, color: 'bg-rose-500' },
    { key: 'high', label: 'High', count: stats.risk_breakdown.high ?? 0, color: 'bg-orange-500' },
    { key: 'medium', label: 'Medium', count: stats.risk_breakdown.medium ?? 0, color: 'bg-amber-400' },
    { key: 'low', label: 'Low', count: stats.risk_breakdown.low ?? 0, color: 'bg-emerald-500' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">
            Accounts Payable Triage Dashboard
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Automated screening for duplicate billing, arithmetic errors, missing fields, and payment fraud signals.
          </p>
        </div>
        <Link
          to="/upload"
          className="inline-flex items-center gap-2 rounded-lg bg-navy-900 hover:bg-navy-800 text-white px-4 py-2.5 text-sm font-medium shadow-sm transition-colors"
        >
          <Upload className="h-4 w-4" />
          Upload Invoice
        </Link>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Total Invoices
            </span>
            <ClipboardList className="h-4 w-4 text-navy-700" />
          </div>
          <p className="mt-2 text-3xl font-bold tabular-nums text-navy-900">{stats.total_invoices}</p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            {stats.pending_review} pending review · {stats.ready_for_approval} ready
          </p>
        </div>

        <div className="rounded-xl border border-rose-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-rose-700">
              Open Critical Alerts
            </span>
            <ShieldAlert className="h-4 w-4 text-rose-600" />
          </div>
          <p className="mt-2 text-3xl font-bold tabular-nums text-rose-700">
            {stats.critical_issues_open}
          </p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            {stats.flagged_duplicate_count} flagged duplicate · {stats.rejected_count} rejected
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Pending Value
            </span>
            <DollarSign className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
            {formatCurrency(stats.total_value_pending)}
          </p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            Blocked/Flagged: {formatCurrency(stats.total_value_flagged)}
          </p>
        </div>

        <div className="rounded-xl border border-emerald-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
              Approved Value
            </span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold tabular-nums text-emerald-700">
            {formatCurrency(stats.total_value_approved)}
          </p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            {stats.approved_count} invoice(s) approved
          </p>
        </div>
      </div>

      {/* Risk Distribution + Extraction Provenance */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              Risk Distribution
            </h2>
            <span className="text-xs text-slate-500 tabular-nums">
              {stats.total_invoices} processed
            </span>
          </div>
          <div className="space-y-3">
            {riskItems.map((item) => {
              const pct = Math.round((item.count / totalForBars) * 100);
              return (
                <div key={item.key} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-700">{item.label}</span>
                    <span className="tabular-nums text-slate-600">
                      {item.count} ({stats.total_invoices ? pct : 0}%)
                    </span>
                  </div>
                  <div className="h-2.5 rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${item.color} transition-all duration-300`}
                      style={{ width: `${stats.total_invoices ? pct : 0}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 mb-3">
              Extraction Transparency
            </h2>
            <p className="text-xs text-slate-600 leading-relaxed mb-4">
              Every invoice explicitly records whether fields came from live Gemini AI extraction or the deterministic non-AI fallback parser.
            </p>
            <div className="space-y-3">
              <div className="flex items-center justify-between rounded-lg border border-indigo-100 bg-indigo-50/70 px-3 py-2.5">
                <span className="flex items-center gap-2 text-xs font-medium text-indigo-900">
                  <Bot className="h-4 w-4 text-indigo-600" />
                  Gemini AI Extracted
                </span>
                <span className="text-sm font-bold tabular-nums text-indigo-900">
                  {stats.ai_extracted_count}
                </span>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
                <span className="flex items-center gap-2 text-xs font-medium text-slate-800">
                  <FileWarning className="h-4 w-4 text-amber-600" />
                  Non-AI Fallback / Manual
                </span>
                <span className="text-sm font-bold tabular-nums text-slate-900">
                  {stats.fallback_extracted_count}
                </span>
              </div>
            </div>
          </div>

          <Link
            to="/history"
            className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-navy-700 hover:text-teal-700"
          >
            Inspect full processing history <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {/* Recent Invoices */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Recent Submissions</h2>
          <Link
            to="/queue"
            className="text-xs font-medium text-navy-700 hover:text-teal-700 inline-flex items-center gap-1"
          >
            View full queue <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {stats.recent_invoices.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm font-medium text-slate-800">No invoices uploaded yet</p>
            <p className="text-xs text-slate-500 mt-1">
              Upload a PDF or image invoice (or try the sample fixtures in <code className="bg-slate-100 px-1 rounded">sample_invoices/</code>) to test extraction and validation.
            </p>
            <Link
              to="/upload"
              className="mt-4 inline-flex items-center gap-2 rounded-lg bg-teal-700 hover:bg-teal-600 text-white px-4 py-2 text-xs font-medium"
            >
              <Upload className="h-3.5 w-3.5" /> Upload Your First Invoice
            </Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="text-left font-semibold px-4 py-2.5">Invoice</th>
                  <th className="text-left font-semibold px-4 py-2.5">Vendor</th>
                  <th className="text-right font-semibold px-4 py-2.5">Total</th>
                  <th className="text-left font-semibold px-4 py-2.5">Extraction</th>
                  <th className="text-left font-semibold px-4 py-2.5">Risk</th>
                  <th className="text-left font-semibold px-4 py-2.5">Status</th>
                  <th className="text-right font-semibold px-4 py-2.5">Uploaded</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {stats.recent_invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-4 py-3">
                      <Link
                        to={`/invoices/${inv.id}`}
                        className="font-semibold text-navy-800 hover:text-teal-700"
                      >
                        {inv.invoice_number || 'Missing #'}
                      </Link>
                      <p className="text-[11px] text-slate-500 font-mono">{inv.public_id}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-800">
                      {inv.vendor_name || <span className="italic text-rose-600">Missing vendor</span>}
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums font-medium text-slate-900">
                      {formatCurrency(inv.total_amount, inv.currency)}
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
                    </td>
                    <td className="px-4 py-3 text-right text-slate-500 whitespace-nowrap">
                      {formatDateTime(inv.created_at)}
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
