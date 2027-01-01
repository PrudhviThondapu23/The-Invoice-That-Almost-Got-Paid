import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  Bot,
  CheckCircle2,
  ClipboardCheck,
  Database,
  History,
  LayoutDashboard,
  RefreshCw,
  ScanText,
  ShieldCheck,
  Upload,
  AlertCircle,
} from 'lucide-react';
import { api } from '../api/client';
import type { GeminiTestResult, SystemStatus } from '../types/invoice';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/upload', label: 'Upload Invoice', icon: Upload, end: false },
  { to: '/queue', label: 'Review Queue', icon: ClipboardCheck, end: false },
  { to: '/history', label: 'History & Audit', icon: History, end: false },
];

export function Layout() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<GeminiTestResult | null>(null);

  const loadStatus = () => {
    api
      .getSystemStatus()
      .then(setStatus)
      .catch(() => setStatus(null));
  };

  useEffect(() => {
    loadStatus();
  }, []);

  const handleTestGemini = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testGemini();
      setTestResult(res);
    } catch (err) {
      setTestResult({
        ok: false,
        configured: false,
        model: status?.gemini_model ?? 'gemini-flash-latest',
        latency_ms: null,
        message: err instanceof Error ? err.message : 'Unable to reach backend',
      });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 bg-navy-900 text-slate-100 flex flex-col border-r border-navy-800">
        <Link to="/" className="px-5 py-5 border-b border-white/10 block">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-teal-600/90 flex items-center justify-center shadow-inner">
              <ShieldCheck className="h-5 w-5 text-white" />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-semibold leading-tight text-white truncate">
                City Council AP
              </p>
              <p className="text-[11px] text-slate-300 leading-tight mt-0.5">
                Invoice Guard · Vector
              </p>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-slate-400 leading-snug">
            The Invoice That Almost Got Paid
          </p>
        </Link>

        <nav className="flex-1 px-3 py-4 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-white/15 text-white shadow-sm'
                      : 'text-slate-300 hover:bg-white/5 hover:text-white'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        {/* Runtime Status Panel */}
        <div className="px-4 py-4 border-t border-white/10 bg-navy-950/40 text-xs space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-300 uppercase tracking-wider text-[10px] flex items-center gap-1.5">
              <Activity className="h-3 w-3" /> System Status
            </span>
            <button
              onClick={loadStatus}
              title="Refresh system status"
              className="text-slate-400 hover:text-white transition-colors"
            >
              <RefreshCw className="h-3 w-3" />
            </button>
          </div>

          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-300 flex items-center gap-1.5">
              <Bot className="h-3.5 w-3.5" /> Gemini API
            </span>
            {status?.gemini_configured ? (
              <span className="text-emerald-300 font-medium">Configured</span>
            ) : (
              <span className="text-amber-300 font-medium">Not Set</span>
            )}
          </div>

          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-300 flex items-center gap-1.5">
              <ScanText className="h-3.5 w-3.5" /> Tesseract OCR
            </span>
            {status?.tesseract_available ? (
              <span className="text-emerald-300 font-medium">Ready</span>
            ) : (
              <span className="text-rose-300 font-medium">Missing</span>
            )}
          </div>

          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-300 flex items-center gap-1.5">
              <Database className="h-3.5 w-3.5" /> SQLite DB
            </span>
            {status?.database_ok ? (
              <span className="text-emerald-300 font-medium">Online</span>
            ) : (
              <span className="text-rose-300 font-medium">Offline</span>
            )}
          </div>

          {status && (
            <button
              onClick={handleTestGemini}
              disabled={testing}
              className="w-full mt-2 py-1.5 px-2.5 rounded-md bg-white/10 hover:bg-white/15 disabled:opacity-50 text-slate-100 font-medium transition-colors flex items-center justify-center gap-1.5"
            >
              {testing ? (
                <>
                  <RefreshCw className="h-3 w-3 animate-spin" /> Testing...
                </>
              ) : (
                'Test Gemini Connection'
              )}
            </button>
          )}

          {testResult && (
            <div
              role="status"
              className={`rounded-md px-2.5 py-2 text-[11px] leading-snug break-words ${
                testResult.ok
                  ? 'bg-emerald-950/70 border border-emerald-500/30 text-emerald-200'
                  : 'bg-rose-950/70 border border-rose-500/40 text-rose-100'
              }`}
            >
              <div className="flex items-start gap-1.5">
                {testResult.ok ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 mt-0.5 text-emerald-400" />
                ) : (
                  <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-rose-400" />
                )}
                <div className="min-w-0 space-y-0.5">
                  <p className="font-semibold">
                    {testResult.ok ? 'Gemini Connected' : 'Gemini Unavailable'}
                  </p>
                  <p className="opacity-95">
                    {testResult.message}
                    {testResult.latency_ms !== null ? ` (${testResult.latency_ms}ms)` : ''}
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {status && !status.gemini_configured && (
          <div className="bg-amber-50 border-b border-amber-200 px-6 py-2.5 text-xs text-amber-900 flex items-center justify-between gap-4">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 text-amber-600 shrink-0" />
              <span>
                <strong>Gemini API key not configured on backend.</strong> Uploads currently use
                PyMuPDF/Tesseract OCR + the deterministic <strong>non-AI fallback parser</strong>{' '}
                (clearly flagged on every invoice). Add <code className="bg-amber-100 px-1 rounded">GEMINI_API_KEY</code>{' '}
                in <code className="bg-amber-100 px-1 rounded">backend/.env</code> to enable real AI extraction.
              </span>
            </div>
          </div>
        )}

        <main className="flex-1 px-6 lg:px-8 py-6 max-w-[1480px] w-full mx-auto">
          <Outlet context={{ systemStatus: status, refreshStatus: loadStatus }} />
        </main>
      </div>
    </div>
  );
}
