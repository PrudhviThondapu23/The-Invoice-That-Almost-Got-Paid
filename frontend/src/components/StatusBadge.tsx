import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  CopyX,
  FileWarning,
  PauseCircle,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import type { InvoiceStatus, IssueSeverity, RiskLevel } from '../types/invoice';

const STATUS_CONFIG: Record<
  InvoiceStatus,
  { label: string; className: string; icon: typeof CheckCircle2 }
> = {
  approved: {
    label: 'Approved',
    className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    icon: CheckCircle2,
  },
  ready_for_approval: {
    label: 'Ready to Approve',
    className: 'bg-teal-50 text-teal-700 border-teal-200',
    icon: CheckCircle2,
  },
  needs_review: {
    label: 'Needs Review',
    className: 'bg-amber-50 text-amber-800 border-amber-200',
    icon: Clock,
  },
  on_hold: {
    label: 'On Hold',
    className: 'bg-sky-50 text-sky-800 border-sky-200',
    icon: PauseCircle,
  },
  rejected: {
    label: 'Rejected',
    className: 'bg-rose-50 text-rose-700 border-rose-200',
    icon: XCircle,
  },
  flagged_duplicate: {
    label: 'Flagged Duplicate',
    className: 'bg-rose-100 text-rose-800 border-rose-300',
    icon: CopyX,
  },
};

export function StatusBadge({ status }: { status: InvoiceStatus }) {
  const cfg = STATUS_CONFIG[status] ?? STATUS_CONFIG.needs_review;
  const Icon = cfg.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.className}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" />
      {cfg.label}
    </span>
  );
}

const RISK_CONFIG: Record<RiskLevel, { label: string; className: string }> = {
  low: { label: 'Low Risk', className: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  medium: { label: 'Medium Risk', className: 'bg-amber-50 text-amber-800 border-amber-200' },
  high: { label: 'High Risk', className: 'bg-orange-50 text-orange-800 border-orange-200' },
  critical: { label: 'Critical Risk', className: 'bg-rose-50 text-rose-800 border-rose-300' },
};

export function RiskBadge({ level, score }: { level: RiskLevel; score?: number }) {
  const cfg = RISK_CONFIG[level] ?? RISK_CONFIG.low;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-semibold tabular-nums whitespace-nowrap ${cfg.className}`}
    >
      {level === 'critical' || level === 'high' ? (
        <ShieldAlert className="h-3 w-3 shrink-0" />
      ) : level === 'medium' ? (
        <AlertTriangle className="h-3 w-3 shrink-0" />
      ) : null}
      {cfg.label}
      {typeof score === 'number' ? <span className="opacity-75">· {score}</span> : null}
    </span>
  );
}

export function ExtractionSourceBadge({
  isAiExtracted,
  method,
  model,
}: {
  isAiExtracted: boolean;
  method: string;
  model?: string | null;
}) {
  if (isAiExtracted) {
    return (
      <span
        title={`Extracted via ${method}${model ? ` (${model})` : ''}`}
        className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700 whitespace-nowrap"
      >
        <Bot className="h-3 w-3 shrink-0" />
        Gemini AI{model ? ` · ${model}` : ''}
      </span>
    );
  }
  return (
    <span
      title={`Non-AI extraction method: ${method}`}
      className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 whitespace-nowrap"
    >
      <FileWarning className="h-3 w-3 shrink-0 text-amber-600" />
      {method === 'heuristic_fallback' ? 'Fallback Parser (Non-AI)' : 'Manual Entry'}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: IssueSeverity }) {
  if (severity === 'critical') {
    return (
      <span className="inline-flex items-center rounded border border-rose-200 bg-rose-50 px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-rose-700">
        Critical
      </span>
    );
  }
  if (severity === 'warning') {
    return (
      <span className="inline-flex items-center rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-amber-800">
        Warning
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
      Info
    </span>
  );
}
