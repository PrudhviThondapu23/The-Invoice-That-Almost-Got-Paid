import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { api, formatDateTime } from '../api/client';
import type { HistoryFeed } from '../types/invoice';

export function HistoryPage() {
  const [feed, setFeed] = useState<HistoryFeed | null>(null);
  const [tab, setTab] = useState<'audit' | 'runs'>('audit');
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setError(null);
    api
      .getHistory(150)
      .then(setFeed)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load history'));
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">
            Processing History & Audit Log
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Complete traceability across uploads, OCR/Gemini extractions, fallback runs, manual edits, and approvals.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="flex border-b border-slate-200 bg-slate-50 px-3 pt-2 gap-1">
          <button
            type="button"
            onClick={() => setTab('audit')}
            className={`px-4 py-2 text-xs font-semibold rounded-t-lg border-b-2 ${
              tab === 'audit'
                ? 'bg-white text-navy-900 border-teal-600'
                : 'text-slate-500 border-transparent hover:text-slate-800'
            }`}
          >
            Human Audit Events ({feed?.audit_events.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setTab('runs')}
            className={`px-4 py-2 text-xs font-semibold rounded-t-lg border-b-2 ${
              tab === 'runs'
                ? 'bg-white text-navy-900 border-teal-600'
                : 'text-slate-500 border-transparent hover:text-slate-800'
            }`}
          >
            Pipeline Processing Runs ({feed?.processing_runs.length ?? 0})
          </button>
        </div>

        {!feed ? (
          <div className="p-10 text-center text-xs text-slate-500">Loading history…</div>
        ) : tab === 'audit' ? (
          feed.audit_events.length === 0 ? (
            <div className="p-10 text-center text-xs text-slate-500">No audit events recorded yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="text-left font-semibold px-4 py-2.5">Timestamp</th>
                    <th className="text-left font-semibold px-4 py-2.5">Invoice</th>
                    <th className="text-left font-semibold px-4 py-2.5">Action</th>
                    <th className="text-left font-semibold px-4 py-2.5">Actor</th>
                    <th className="text-left font-semibold px-4 py-2.5">Transition</th>
                    <th className="text-left font-semibold px-4 py-2.5">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {feed.audit_events.map((ev) => (
                    <tr key={ev.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 whitespace-nowrap text-slate-500 tabular-nums">
                        {formatDateTime(ev.created_at)}
                      </td>
                      <td className="px-4 py-2.5">
                        <Link
                          to={`/invoices/${ev.invoice_id}`}
                          className="font-mono font-semibold text-navy-800 hover:text-teal-700"
                        >
                          {ev.invoice_public_id}
                        </Link>
                      </td>
                      <td className="px-4 py-2.5 font-medium capitalize text-slate-900">
                        {ev.action.replace(/_/g, ' ')}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">{ev.actor}</td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600">
                        {ev.from_status ? `${ev.from_status} → ` : ''}
                        {ev.to_status || '—'}
                      </td>
                      <td className="px-4 py-2.5 text-slate-600 max-w-[340px]">{ev.notes || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : feed.processing_runs.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-500">No processing runs recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                <tr>
                  <th className="text-left font-semibold px-4 py-2.5">Timestamp</th>
                  <th className="text-left font-semibold px-4 py-2.5">Invoice</th>
                  <th className="text-left font-semibold px-4 py-2.5">Stage</th>
                  <th className="text-left font-semibold px-4 py-2.5">Engine / Model</th>
                  <th className="text-left font-semibold px-4 py-2.5">Status</th>
                  <th className="text-right font-semibold px-4 py-2.5">Duration</th>
                  <th className="text-left font-semibold px-4 py-2.5">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {feed.processing_runs.map((run) => (
                  <tr key={run.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 whitespace-nowrap text-slate-500 tabular-nums">
                      {formatDateTime(run.created_at)}
                    </td>
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/invoices/${run.invoice_id}`}
                        className="font-mono font-semibold text-navy-800 hover:text-teal-700"
                      >
                        {run.invoice_public_id}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 font-medium capitalize text-slate-900">
                      {run.stage.replace(/_/g, ' ')}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-700">
                      {run.engine}
                      {run.model ? ` · ${run.model}` : ''}
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                          run.status === 'success'
                            ? 'bg-emerald-100 text-emerald-800'
                            : run.status === 'failed'
                            ? 'bg-rose-100 text-rose-800'
                            : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {run.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-600">
                      {run.duration_ms}ms
                    </td>
                    <td className="px-4 py-2.5 text-slate-600 max-w-[360px]">
                      {run.summary}
                      {run.error_message && (
                        <div className="mt-1 text-rose-700 font-mono text-[11px]">
                          {run.error_message}
                        </div>
                      )}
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
