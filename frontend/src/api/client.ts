import type {
  DashboardStats,
  GeminiTestResult,
  HistoryFeed,
  InvoiceDetail,
  InvoiceSummary,
  InvoiceUpdatePayload,
  ReviewDecision,
  SystemStatus,
} from '../types/invoice';

const API_BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: string };
      if (data?.detail) {
        message = data.detail;
      }
    } catch {
      const text = await response.text().catch(() => '');
      if (text) message = text.slice(0, 240);
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  getSystemStatus(): Promise<SystemStatus> {
    return request<SystemStatus>('/system/status');
  },

  testGemini(): Promise<GeminiTestResult> {
    return request<GeminiTestResult>('/system/test-gemini', { method: 'POST' });
  },

  getDashboard(): Promise<DashboardStats> {
    return request<DashboardStats>('/dashboard');
  },

  getHistory(limit = 150): Promise<HistoryFeed> {
    return request<HistoryFeed>(`/history?limit=${limit}`);
  },

  listInvoices(params?: {
    search?: string;
    status?: string;
    risk_level?: string;
    extraction_source?: string;
  }): Promise<InvoiceSummary[]> {
    const query = new URLSearchParams();
    if (params?.search) query.set('search', params.search);
    if (params?.status && params.status !== 'all') query.set('status', params.status);
    if (params?.risk_level && params.risk_level !== 'all') query.set('risk_level', params.risk_level);
    if (params?.extraction_source && params.extraction_source !== 'all') {
      query.set('extraction_source', params.extraction_source);
    }
    const qs = query.toString();
    return request<InvoiceSummary[]>(`/invoices${qs ? `?${qs}` : ''}`);
  },

  uploadInvoice(file: File, actor: string): Promise<InvoiceDetail> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('actor', actor || 'Council AP User');
    return request<InvoiceDetail>('/invoices/upload', {
      method: 'POST',
      body: formData,
    });
  },

  getInvoice(id: number): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}`);
  },

  updateInvoice(id: number, payload: InvoiceUpdatePayload): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  submitDecision(
    id: number,
    decision: ReviewDecision,
    reviewerName: string,
    reviewNotes: string
  ): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}/decision`, {
      method: 'POST',
      body: JSON.stringify({
        decision,
        reviewer_name: reviewerName,
        review_notes: reviewNotes || null,
      }),
    });
  },

  reextractInvoice(id: number, actor = 'Council AP Reviewer'): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(
      `/invoices/${id}/reextract?actor=${encodeURIComponent(actor)}`,
      { method: 'POST' }
    );
  },

  deleteInvoice(id: number): Promise<void> {
    return request<void>(`/invoices/${id}`, { method: 'DELETE' });
  },
};

export function formatCurrency(value: number | null | undefined, currency = 'USD'): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(value);
  } catch {
    return `${currency} ${value.toFixed(2)}`;
  }
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
