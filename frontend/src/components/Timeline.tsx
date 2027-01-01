import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Edit3,
  FileText,
  UserCheck,
  XCircle,
} from 'lucide-react';
import { formatDateTime } from '../api/client';
import type { AuditEvent, ProcessingRun } from '../types/invoice';

export function ProcessingRunsList({ runs }: { runs: ProcessingRun[] }) {
  if (runs.length === 0) {
    return <p className="text-xs text-slate-500 py-4 text-center">No processing runs recorded yet.</p>;
  }

  return (
    <ol className="space-y-2.5">
      {runs.map((run) => {
        const icon =
          run.status === 'success' ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          ) : run.status === 'failed' ? (
            <XCircle className="h-4 w-4 text-rose-600" />
          ) : (
            <AlertTriangle className="h-4 w-4 text-amber-600" />
          );

        return (
          <li
            key={run.id}
            className="rounded-lg border border-slate-200 bg-white px-3.5 py-2.5 text-xs flex items-start gap-2.5"
          >
            <span className="mt-0.5 shrink-0">{icon}</span>
            <div className="flex-1 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-slate-900 capitalize">
                    {run.stage.replace(/_/g, ' ')}
                  </span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                    {run.engine}
                    {run.model ? ` · ${run.model}` : ''}
                  </span>
                  {run.is_ai_extracted && (
                    <span className="inline-flex items-center gap-1 rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-medium text-indigo-700">
                      <Bot className="h-3 w-3" /> AI
                    </span>
                  )}
                </div>
                <span className="text-[11px] text-slate-500 tabular-nums">
                  {run.duration_ms}ms · {formatDateTime(run.created_at)}
                </span>
              </div>
              <p className="mt-1 text-slate-700 leading-relaxed">{run.summary}</p>
              {run.error_message && (
                <p className="mt-1 text-rose-700 bg-rose-50 border border-rose-200 rounded px-2 py-1 font-mono text-[11px]">
                  {run.error_message}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function AuditEventsList({ events }: { events: AuditEvent[] }) {
  if (events.length === 0) {
    return <p className="text-xs text-slate-500 py-4 text-center">No audit events recorded yet.</p>;
  }

  return (
    <ol className="space-y-2.5">
      {events.map((ev) => {
        const Icon =
          ev.action === 'fields_edited'
            ? Edit3
            : ev.action === 'approved' || ev.action === 'rejected' || ev.action === 'on_hold' || ev.action === 'flagged_duplicate'
            ? UserCheck
            : ev.action === 'uploaded'
            ? FileText
            : Clock;

        const changeKeys = Object.keys(ev.changes || {});

        return (
          <li
            key={ev.id}
            className="rounded-lg border border-slate-200 bg-white px-3.5 py-2.5 text-xs flex items-start gap-2.5"
          >
            <span className="mt-0.5 shrink-0 text-navy-700">
              <Icon className="h-4 w-4" />
            </span>
            <div className="flex-1 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-slate-900 capitalize">
                    {ev.action.replace(/_/g, ' ')}
                  </span>
                  <span className="text-slate-500">by</span>
                  <span className="font-medium text-slate-800">{ev.actor}</span>
                  {ev.to_status && (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-700">
                      {ev.from_status ? `${ev.from_status} → ` : ''}
                      {ev.to_status}
                    </span>
                  )}
                </div>
                <span className="text-[11px] text-slate-500 tabular-nums">
                  {formatDateTime(ev.created_at)}
                </span>
              </div>
              {ev.notes && <p className="mt-1 text-slate-700">{ev.notes}</p>}
              {changeKeys.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {changeKeys.map((k) => (
                    <code
                      key={k}
                      className="rounded bg-slate-50 border border-slate-200 px-1.5 py-0.5 text-[10px] font-mono text-slate-600"
                    >
                      {k}
                    </code>
                  ))}
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
