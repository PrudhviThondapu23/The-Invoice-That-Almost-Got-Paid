import { Link } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  Calendar,
  Calculator,
  CheckCircle2,
  CopyX,
  Info,
  Sparkles,
} from 'lucide-react';
import type { IssueCategory, ValidationIssue } from '../types/invoice';
import { SeverityBadge } from './StatusBadge';

const CATEGORY_META: Record<IssueCategory, { label: string; icon: typeof AlertCircle }> = {
  duplicate: { label: 'Duplicate Detection', icon: CopyX },
  arithmetic: { label: 'Arithmetic Check', icon: Calculator },
  missing_field: { label: 'Missing Field', icon: AlertTriangle },
  date: { label: 'Date Check', icon: Calendar },
  anomaly: { label: 'Anomaly Signal', icon: Sparkles },
  extraction: { label: 'Extraction Source', icon: Info },
};

export function ValidationPanel({ issues }: { issues: ValidationIssue[] }) {
  const criticalCount = issues.filter((i) => i.severity === 'critical').length;
  const warningCount = issues.filter((i) => i.severity === 'warning').length;
  const infoCount = issues.filter((i) => i.severity === 'info').length;

  if (issues.length === 0) {
    return (
      <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 flex items-center gap-3">
        <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
        <div>
          <p className="text-sm font-semibold text-emerald-900">All automated checks passed</p>
          <p className="text-xs text-emerald-700 mt-0.5">
            No missing required fields, arithmetic mismatches, date errors, or duplicate matches were detected.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">Validation Findings</h3>
        <div className="flex items-center gap-2 text-xs tabular-nums">
          {criticalCount > 0 && (
            <span className="rounded-full bg-rose-100 text-rose-800 px-2 py-0.5 font-semibold">
              {criticalCount} critical
            </span>
          )}
          {warningCount > 0 && (
            <span className="rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 font-semibold">
              {warningCount} warning
            </span>
          )}
          {infoCount > 0 && (
            <span className="rounded-full bg-slate-200 text-slate-700 px-2 py-0.5 font-medium">
              {infoCount} info
            </span>
          )}
        </div>
      </div>

      <ul className="divide-y divide-slate-100 max-h-[340px] overflow-y-auto">
        {issues.map((issue) => {
          const meta = CATEGORY_META[issue.category] ?? CATEGORY_META.extraction;
          const Icon = meta.icon;
          const bgClass =
            issue.severity === 'critical'
              ? 'bg-rose-50/40'
              : issue.severity === 'warning'
              ? 'bg-amber-50/30'
              : 'bg-white';

          return (
            <li key={issue.id} className={`px-4 py-3 ${bgClass}`}>
              <div className="flex items-start gap-2.5">
                <Icon
                  className={`h-4 w-4 shrink-0 mt-0.5 ${
                    issue.severity === 'critical'
                      ? 'text-rose-600'
                      : issue.severity === 'warning'
                      ? 'text-amber-600'
                      : 'text-slate-500'
                  }`}
                />
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2 mb-1">
                    <SeverityBadge severity={issue.severity} />
                    <span className="text-[11px] font-medium text-slate-500">{meta.label}</span>
                    {issue.field_path && (
                      <code className="text-[11px] bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded font-mono">
                        {issue.field_path}
                      </code>
                    )}
                  </div>
                  <p className="text-xs text-slate-800 leading-relaxed">{issue.message}</p>
                  {(issue.expected_value || issue.actual_value) && (
                    <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] font-mono text-slate-600">
                      {issue.expected_value && <span>Expected: {issue.expected_value}</span>}
                      {issue.actual_value && <span>Actual: {issue.actual_value}</span>}
                    </div>
                  )}
                  {issue.related_invoice_id && (
                    <Link
                      to={`/invoices/${issue.related_invoice_id}`}
                      className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-navy-700 hover:text-teal-700 underline underline-offset-2"
                    >
                      Inspect matched invoice ({issue.related_invoice_public_id || `#${issue.related_invoice_id}`}
                      {issue.related_invoice_number ? ` · ${issue.related_invoice_number}` : ''})
                    </Link>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
