import { useState, useEffect } from "react";
import { listTransactions, reEnrichTransactions } from "../api/client";
import type { TransactionItem } from "../types";

export default function LowConfidencePage() {
  const [transactions, setTransactions] = useState<TransactionItem[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [enriching, setEnriching] = useState(false);

  useEffect(() => {
    listTransactions({ low_confidence: true, limit: 500, sort_by: "date", sort_dir: "desc" })
      .then((res) => {
        const sorted = [...res.items].sort(
          (a, b) => (a.confidence_score ?? 0) - (b.confidence_score ?? 0)
        );
        setTransactions(sorted);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAll(checked: boolean) {
    if (!transactions) return;
    setSelected(checked ? new Set(transactions.map((t) => t.id)) : new Set());
  }

  async function handleReEnrich() {
    if (selected.size === 0) return;
    setEnriching(true);
    setError(null);
    try {
      const res = await reEnrichTransactions([...selected]);
      setTransactions((prev) => {
        if (!prev) return prev;
        const updatedMap = new Map(res.items.map((t) => [t.id, t]));
        return prev
          .map((t) => updatedMap.get(t.id) ?? t)
          .filter((t) => (t.confidence_score ?? 0) < 60)
          .sort((a, b) => (a.confidence_score ?? 0) - (b.confidence_score ?? 0));
      });
      setSelected(new Set());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Re-enrich failed");
    } finally {
      setEnriching(false);
    }
  }

  const allSelected =
    transactions !== null &&
    transactions.length > 0 &&
    transactions.every((t) => selected.has(t.id));

  return (
    <div className="p-4 md:p-6 max-w-6xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Low Confidence Review</h1>
        <p className="mt-1 text-sm text-gray-500">
          Transactions where Claude was uncertain about the merchant or category (confidence score
          &lt; 60). Re-enrich to get fresh classifications.
        </p>
        {transactions && transactions.length > 0 && (
          <p className="mt-1 text-sm font-medium text-amber-600">
            {transactions.length} transaction{transactions.length !== 1 ? "s" : ""} flagged
          </p>
        )}
      </div>

      {loading && <div className="text-sm text-gray-500">Loading…</div>}

      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 text-red-700 rounded text-sm">
          {error}
        </div>
      )}

      {!loading && !error && transactions !== null && transactions.length === 0 && (
        <div className="text-center py-16 text-gray-400">
          <div className="text-4xl mb-3">✓</div>
          <div className="text-sm font-medium">
            No low-confidence transactions. All enrichments look good, or import data first.
          </div>
        </div>
      )}

      {transactions && transactions.length > 0 && (
        <>
          <div className="mb-3 flex items-center gap-3">
            <span className="text-sm text-gray-600">
              {selected.size > 0 ? `${selected.size} selected` : ""}
            </span>
            {selected.size > 0 && (
              <button
                type="button"
                onClick={handleReEnrich}
                disabled={enriching}
                className="px-4 py-1.5 text-sm font-medium text-white bg-indigo-600 rounded hover:bg-indigo-700 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {enriching ? "Re-enriching…" : "Re-enrich selected"}
              </button>
            )}
          </div>
          <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200 text-xs text-gray-500 uppercase tracking-wide bg-gray-50">
                    <th className="px-4 py-2 w-8">
                      <input
                        type="checkbox"
                        checked={allSelected}
                        onChange={(e) => toggleAll(e.target.checked)}
                        className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                        aria-label="Select all"
                      />
                    </th>
                    <th className="px-4 py-2 text-left">Score</th>
                    <th className="px-4 py-2 text-left">Date</th>
                    <th className="px-4 py-2 text-left">Account</th>
                    <th className="px-4 py-2 text-left">Description</th>
                    <th className="px-4 py-2 text-left">Raw Description</th>
                    <th className="px-4 py-2 text-left">Category</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {transactions.map((tx) => (
                    <tr
                      key={tx.id}
                      className={`hover:bg-gray-50 cursor-pointer ${selected.has(tx.id) ? "bg-indigo-50" : ""}`}
                      onClick={() => toggle(tx.id)}
                    >
                      <td className="px-4 py-2">
                        <input
                          type="checkbox"
                          checked={selected.has(tx.id)}
                          onChange={() => toggle(tx.id)}
                          onClick={(e) => e.stopPropagation()}
                          className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                        />
                      </td>
                      <td className="px-4 py-2">
                        <span className="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-amber-50 text-amber-700">
                          {tx.confidence_score}/100
                        </span>
                      </td>
                      <td className="px-4 py-2 text-gray-500 whitespace-nowrap">{tx.date}</td>
                      <td className="px-4 py-2 text-gray-500 whitespace-nowrap">{tx.account}</td>
                      <td className="px-4 py-2 text-gray-900 max-w-xs truncate">
                        {tx.description}
                      </td>
                      <td className="px-4 py-2 text-gray-400 max-w-xs truncate">
                        {tx.raw_description ?? "—"}
                      </td>
                      <td className="px-4 py-2 text-gray-700">
                        {tx.category
                          ? tx.subcategory
                            ? `${tx.category} / ${tx.subcategory}`
                            : tx.category
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
