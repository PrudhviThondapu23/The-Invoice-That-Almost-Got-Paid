import { Plus, Trash2, AlertTriangle } from 'lucide-react';
import type { LineItem } from '../types/invoice';

interface LineItemsEditorProps {
  items: LineItem[];
  onChange: (next: LineItem[]) => void;
}

function parseNullableNumber(raw: string): number | null {
  const cleaned = raw.trim();
  if (!cleaned) return null;
  const num = Number(cleaned);
  return Number.isFinite(num) ? num : null;
}

export function LineItemsEditor({ items, onChange }: LineItemsEditorProps) {
  const updateRow = (index: number, patch: Partial<LineItem>) => {
    const next = items.map((item, idx) => (idx === index ? { ...item, ...patch } : item));
    onChange(next);
  };

  const addRow = () => {
    onChange([...items, { description: '', quantity: null, unit_price: null, line_total: null }]);
  };

  const removeRow = (index: number) => {
    onChange(items.filter((_, idx) => idx !== index));
  };

  const computedSum = items.reduce((acc, it) => {
    if (it.line_total !== null && Number.isFinite(it.line_total)) return acc + it.line_total;
    if (it.quantity !== null && it.unit_price !== null) return acc + it.quantity * it.unit_price;
    return acc;
  }, 0);

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between">
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
            Line Items ({items.length})
          </h4>
          <p className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
            Sum of rows: <strong className="font-mono text-slate-800">{computedSum.toFixed(2)}</strong>
          </p>
        </div>
        <button
          type="button"
          onClick={addRow}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Line Item
        </button>
      </div>

      {items.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-5 text-center text-xs text-slate-500">
          No line items extracted. Click “Add Line Item” to enter rows manually.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="text-left font-semibold px-2.5 py-2">Description</th>
                <th className="text-right font-semibold px-2 py-2 w-20">Qty</th>
                <th className="text-right font-semibold px-2 py-2 w-24">Unit Price</th>
                <th className="text-right font-semibold px-2 py-2 w-24">Line Total</th>
                <th className="w-9 px-1 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {items.map((item, idx) => {
                const expected =
                  item.quantity !== null && item.unit_price !== null
                    ? Number((item.quantity * item.unit_price).toFixed(2))
                    : null;
                const mismatch =
                  expected !== null &&
                  item.line_total !== null &&
                  Math.abs(expected - item.line_total) > 0.02;

                return (
                  <tr key={idx} className={mismatch ? 'bg-rose-50/40' : ''}>
                    <td className="px-2 py-1.5 align-top">
                      <input
                        type="text"
                        value={item.description}
                        onChange={(e) => updateRow(idx, { description: e.target.value })}
                        placeholder="Service or item description"
                        className="w-full rounded border border-slate-200 px-2 py-1 text-xs focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                      />
                      {mismatch && (
                        <p className="mt-1 flex items-center gap-1 text-[11px] text-rose-700 font-medium">
                          <AlertTriangle className="h-3 w-3 shrink-0" />
                          Qty × Unit = {expected.toFixed(2)} (printed {item.line_total?.toFixed(2)})
                        </p>
                      )}
                    </td>
                    <td className="px-1.5 py-1.5 align-top">
                      <input
                        type="number"
                        step="any"
                        value={item.quantity ?? ''}
                        onChange={(e) => updateRow(idx, { quantity: parseNullableNumber(e.target.value) })}
                        placeholder="—"
                        className="w-full rounded border border-slate-200 px-2 py-1 text-right font-mono tabular-nums focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                      />
                    </td>
                    <td className="px-1.5 py-1.5 align-top">
                      <input
                        type="number"
                        step="0.01"
                        value={item.unit_price ?? ''}
                        onChange={(e) => updateRow(idx, { unit_price: parseNullableNumber(e.target.value) })}
                        placeholder="—"
                        className="w-full rounded border border-slate-200 px-2 py-1 text-right font-mono tabular-nums focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                      />
                    </td>
                    <td className="px-1.5 py-1.5 align-top">
                      <input
                        type="number"
                        step="0.01"
                        value={item.line_total ?? ''}
                        onChange={(e) => updateRow(idx, { line_total: parseNullableNumber(e.target.value) })}
                        placeholder="—"
                        className="w-full rounded border border-slate-200 px-2 py-1 text-right font-mono tabular-nums focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                      />
                    </td>
                    <td className="px-1 py-1.5 align-top text-center">
                      <button
                        type="button"
                        onClick={() => removeRow(idx)}
                        className="p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                        title="Remove line item"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
