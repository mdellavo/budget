import { useState, useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { listTransactions, updateTransaction, updateMerchant } from "../api/client";
import HelpIcon from "../components/HelpIcon";
import { formatCurrency, amountColor } from "../lib/format";
import type { TransactionItem } from "../types";

const EMPTY_FILTERS = {
  date_from: "",
  date_to: "",
  description: "",
  account: "",
  amount_min: "",
  amount_max: "",
  category: "",
};

export default function SuspiciousPage() {
  const [searchParams] = useSearchParams();
  const importId = searchParams.get("import_id")
    ? Number(searchParams.get("import_id"))
    : undefined;

  const [filterForm, setFilterForm] = useState(EMPTY_FILTERS);
  const [activeFilters, setActiveFilters] = useState(EMPTY_FILTERS);

  const [pages, setPages] = useState<TransactionItem[][]>([]);
  const [nextCursor, setNextCursor] = useState<number | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [totalCount, setTotalCount] = useState(0);

  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState<Set<number>>(new Set());

  const allRows = pages.flat();
  const visibleRows = allRows.filter((tx) => !dismissed.has(tx.id));

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    setError(null);
    setPages([]);
    setNextCursor(null);
    listTransactions({
      suspicious: true,
      limit: 50,
      sort_by: "date",
      sort_dir: "desc",
      ...(importId !== undefined && { import_id: importId }),
      ...(activeFilters.date_from && { date_from: activeFilters.date_from }),
      ...(activeFilters.date_to && { date_to: activeFilters.date_to }),
      ...(activeFilters.description && { description: activeFilters.description }),
      ...(activeFilters.account && { account: [activeFilters.account] }),
      ...(activeFilters.amount_min && { amount_min: activeFilters.amount_min }),
      ...(activeFilters.amount_max && { amount_max: activeFilters.amount_max }),
      ...(activeFilters.category && { category: activeFilters.category }),
    })
      .then((res) => {
        setPages([res.items]);
        setNextCursor(res.next_cursor);
        setHasMore(res.has_more);
        setTotalCount(res.total_count);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [activeFilters, importId]);

  async function loadMore() {
    if (!nextCursor) return;
    setLoadingMore(true);
    try {
      const res = await listTransactions({
        suspicious: true,
        limit: 50,
        sort_by: "date",
        sort_dir: "desc",
        after: nextCursor,
        ...(importId !== undefined && { import_id: importId }),
        ...(activeFilters.date_from && { date_from: activeFilters.date_from }),
        ...(activeFilters.date_to && { date_to: activeFilters.date_to }),
        ...(activeFilters.description && { description: activeFilters.description }),
        ...(activeFilters.account && { account: [activeFilters.account] }),
        ...(activeFilters.amount_min && { amount_min: activeFilters.amount_min }),
        ...(activeFilters.amount_max && { amount_max: activeFilters.amount_max }),
        ...(activeFilters.category && { category: activeFilters.category }),
      });
      setPages((prev) => [...prev, res.items]);
      setNextCursor(res.next_cursor);
      setHasMore(res.has_more);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Load more failed");
    } finally {
      setLoadingMore(false);
    }
  }

  function handleApply(e: React.FormEvent) {
    e.preventDefault();
    setActiveFilters({ ...filterForm });
  }

  function handleClear() {
    setFilterForm(EMPTY_FILTERS);
    setActiveFilters(EMPTY_FILTERS);
  }

  const filtersActive = Object.values(activeFilters).some(Boolean);

  async function handleDismiss(tx: TransactionItem) {
    setDismissed((prev) => new Set(prev).add(tx.id));
    await updateTransaction(tx.id, {
      description: tx.description,
      merchant_name: tx.merchant ?? null,
      category: tx.category ?? null,
      subcategory: tx.subcategory ?? null,
      notes: tx.notes ?? null,
      suspicious_override: true,
    });
  }

  async function handleMarkMerchantSafe(tx: TransactionItem) {
    if (!tx.merchant_id) return;
    setDismissed((prev) => {
      const next = new Set(prev);
      allRows.filter((r) => r.merchant_id === tx.merchant_id).forEach((r) => next.add(r.id));
      return next;
    });
    await updateMerchant(tx.merchant_id, {
      name: tx.merchant ?? "",
      location: null,
      website: tx.merchant_website ?? null,
      not_suspicious: true,
    });
  }

  return (
    <div className="p-4 md:p-6 max-w-6xl mx-auto">
      <div className="mb-4">
        <div className="flex items-center gap-2">
          <h1 className="text-2xl font-bold text-gray-900">Suspicious Transactions</h1>
          <HelpIcon section="suspicious" />
        </div>
        <p className="mt-1 text-sm text-gray-500">
          Transactions Claude flagged as potentially anomalous (score &ge; 50). Review and add notes
          as needed.
        </p>
        {importId !== undefined && (
          <p className="mt-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded px-3 py-1.5 inline-flex items-center gap-2">
            Filtered to import #{importId}.{" "}
            <Link to="/suspicious" className="underline hover:text-red-900">
              View all →
            </Link>
          </p>
        )}
        {!loading && (
          <p className="mt-1 text-sm font-medium text-red-600">
            {totalCount} transaction{totalCount !== 1 ? "s" : ""} flagged
            {filtersActive && " (filtered)"}
          </p>
        )}
      </div>

      <form
        onSubmit={handleApply}
        className="mb-4 flex flex-wrap gap-2 items-end bg-white border border-gray-200 rounded-md shadow-sm p-3"
      >
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-500">From</label>
          <input
            type="date"
            value={filterForm.date_from}
            onChange={(e) => setFilterForm((f) => ({ ...f, date_from: e.target.value }))}
            className="border border-gray-300 rounded px-2 py-1 text-sm focus:ring-1 focus:ring-indigo-500"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-500">To</label>
          <input
            type="date"
            value={filterForm.date_to}
            onChange={(e) => setFilterForm((f) => ({ ...f, date_to: e.target.value }))}
            className="border border-gray-300 rounded px-2 py-1 text-sm focus:ring-1 focus:ring-indigo-500"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-500">Description</label>
          <input
            type="text"
            value={filterForm.description}
            onChange={(e) => setFilterForm((f) => ({ ...f, description: e.target.value }))}
            placeholder="Search…"
            className="w-40 border border-gray-300 rounded px-2 py-1 text-sm focus:ring-1 focus:ring-indigo-500"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-500">Account</label>
          <input
            type="text"
            value={filterForm.account}
            onChange={(e) => setFilterForm((f) => ({ ...f, account: e.target.value }))}
            placeholder="Account…"
            className="w-36 border border-gray-300 rounded px-2 py-1 text-sm focus:ring-1 focus:ring-indigo-500"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-500">Amount min</label>
          <input
            type="number"
            value={filterForm.amount_min}
            onChange={(e) => setFilterForm((f) => ({ ...f, amount_min: e.target.value }))}
            placeholder="−999"
            className="w-24 border border-gray-300 rounded px-2 py-1 text-sm focus:ring-1 focus:ring-indigo-500"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-500">Amount max</label>
          <input
            type="number"
            value={filterForm.amount_max}
            onChange={(e) => setFilterForm((f) => ({ ...f, amount_max: e.target.value }))}
            placeholder="999"
            className="w-24 border border-gray-300 rounded px-2 py-1 text-sm focus:ring-1 focus:ring-indigo-500"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-500">Category</label>
          <input
            type="text"
            value={filterForm.category}
            onChange={(e) => setFilterForm((f) => ({ ...f, category: e.target.value }))}
            placeholder="Category…"
            className="w-36 border border-gray-300 rounded px-2 py-1 text-sm focus:ring-1 focus:ring-indigo-500"
          />
        </div>
        <div className="flex gap-2 self-end">
          <button
            type="submit"
            className="px-3 py-1.5 text-sm font-medium text-white bg-indigo-600 rounded hover:bg-indigo-700"
          >
            Apply
          </button>
          {filtersActive && (
            <button
              type="button"
              onClick={handleClear}
              className="px-3 py-1.5 text-sm text-gray-600 border border-gray-300 rounded hover:bg-gray-50"
            >
              Clear
            </button>
          )}
        </div>
      </form>

      {loading && <div className="text-sm text-gray-500">Loading…</div>}

      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 text-red-700 rounded text-sm">
          {error}
        </div>
      )}

      {!loading && !error && visibleRows.length === 0 && (
        <div className="text-center py-16 text-gray-400">
          <div className="text-4xl mb-3">✓</div>
          <div className="text-sm font-medium">
            No suspicious transactions found. This report updates automatically as new transactions
            are enriched.
          </div>
        </div>
      )}

      {visibleRows.length > 0 && (
        <>
          <ul className="divide-y divide-gray-100 bg-white rounded-lg border border-gray-200 shadow-sm">
            {visibleRows.map((tx) => (
              <li key={tx.id} className="px-4 py-3 hover:bg-gray-50">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-medium text-gray-900 truncate">{tx.description}</span>
                  <span className={`font-mono text-sm shrink-0 ${amountColor(tx.amount)}`}>
                    {formatCurrency(tx.amount)}
                  </span>
                </div>
                <div className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-gray-500">
                  <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-red-50 text-red-700 font-medium">
                    {tx.suspicious_score}/100
                  </span>
                  <span>{tx.date}</span>
                  <span>·</span>
                  <span>{tx.account}</span>
                  {tx.category && (
                    <>
                      <span>·</span>
                      <span>
                        {tx.category}
                        {tx.subcategory ? ` / ${tx.subcategory}` : ""}
                      </span>
                    </>
                  )}
                </div>
                {tx.suspicious_reason && (
                  <div className="mt-0.5 text-xs text-gray-400 italic">{tx.suspicious_reason}</div>
                )}
                <div className="mt-1 flex gap-2">
                  <button
                    onClick={() => handleDismiss(tx)}
                    className="text-xs text-gray-400 hover:text-gray-600 underline"
                  >
                    Not suspicious
                  </button>
                  {tx.merchant_id && (
                    <button
                      onClick={() => handleMarkMerchantSafe(tx)}
                      className="text-xs text-gray-400 hover:text-gray-600 underline"
                    >
                      Never flag {tx.merchant ?? "this merchant"}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {hasMore && (
            <div className="mt-4 text-center">
              <button
                type="button"
                onClick={loadMore}
                disabled={loadingMore}
                className="px-4 py-2 text-sm font-medium text-indigo-600 border border-indigo-300 rounded hover:bg-indigo-50 disabled:opacity-50"
              >
                {loadingMore
                  ? "Loading…"
                  : `Load more (showing ${visibleRows.length} of ${totalCount})`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
