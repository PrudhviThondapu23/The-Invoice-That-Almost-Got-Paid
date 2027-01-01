import { useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';

interface InvoiceViewerProps {
  previewUrls: string[];
  fileUrl: string;
  originalFilename: string;
  mimeType: string;
  pageCount: number;
}

export function InvoiceViewer({
  previewUrls,
  fileUrl,
  originalFilename,
  mimeType,
  pageCount,
}: InvoiceViewerProps) {
  const [pageIdx, setPageIdx] = useState(0);
  const [zoom, setZoom] = useState(1);

  const hasPreviews = previewUrls.length > 0;
  const activePreview = hasPreviews ? previewUrls[Math.min(pageIdx, previewUrls.length - 1)] : null;

  return (
    <div className="flex flex-col rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden h-full min-h-[560px]">
      <div className="flex items-center justify-between gap-3 px-4 py-2.5 bg-slate-50 border-b border-slate-200 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <FileText className="h-4 w-4 text-slate-500 shrink-0" />
          <span className="font-medium text-slate-800 truncate" title={originalFilename}>
            {originalFilename}
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {hasPreviews && previewUrls.length > 1 && (
            <div className="flex items-center gap-1 mr-2 border-r border-slate-200 pr-2">
              <button
                type="button"
                onClick={() => setPageIdx((i) => Math.max(0, i - 1))}
                disabled={pageIdx === 0}
                className="p-1 rounded hover:bg-slate-200 disabled:opacity-35"
                title="Previous page"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <span className="tabular-nums text-slate-600 px-1">
                {pageIdx + 1} / {previewUrls.length}
                {pageCount > previewUrls.length ? ` (${pageCount} total)` : ''}
              </span>
              <button
                type="button"
                onClick={() => setPageIdx((i) => Math.min(previewUrls.length - 1, i + 1))}
                disabled={pageIdx >= previewUrls.length - 1}
                className="p-1 rounded hover:bg-slate-200 disabled:opacity-35"
                title="Next page"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {hasPreviews && (
            <>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.2).toFixed(1))))}
                className="p-1 rounded hover:bg-slate-200 text-slate-700"
                title="Zoom out"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <span className="tabular-nums w-10 text-center text-slate-600">
                {Math.round(zoom * 100)}%
              </span>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(2.2, Number((z + 0.2).toFixed(1))))}
                className="p-1 rounded hover:bg-slate-200 text-slate-700"
                title="Zoom in"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
            </>
          )}

          <a
            href={fileUrl}
            target="_blank"
            rel="noreferrer"
            className="ml-1 inline-flex items-center gap-1 rounded px-2 py-1 text-navy-800 hover:bg-navy-50 font-medium"
            title="Open original file in new tab"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Open
          </a>
        </div>
      </div>

      <div className="flex-1 bg-slate-200/70 overflow-auto p-4 flex items-start justify-center">
        {activePreview ? (
          <img
            src={activePreview}
            alt={`Invoice page ${pageIdx + 1}`}
            style={{ width: `${Math.round(zoom * 100)}%` }}
            className="max-w-none rounded shadow-md bg-white border border-slate-300 transition-[width] duration-150"
          />
        ) : mimeType === 'application/pdf' ? (
          <iframe
            src={fileUrl}
            title={originalFilename}
            className="w-full h-[640px] rounded border border-slate-300 bg-white"
          />
        ) : (
          <img
            src={fileUrl}
            alt={originalFilename}
            className="max-w-full rounded shadow-md bg-white border border-slate-300"
          />
        )}
      </div>
    </div>
  );
}
