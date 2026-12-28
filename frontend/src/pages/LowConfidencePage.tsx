import { useState, useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { listTransactions, reEnrichTransactions, updateTransaction } from "../api/client";
import HelpIcon from "../components/HelpIcon";
import { formatCurrency, amountColor } from "../lib/format";
import type { TransactionItem } from "../types";
import { TransactionDetailModal, EditTransactionModal } from "../components/TransactionModals";

const EMPTY_FILTERS = {
  date_from: "",
  date_to: "",
  description: "",
  account: "",
  amount_min: "",
  amount_max: "",
  category: "",
};

export default function LowConfidencePage() {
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
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [enriching, setEnriching] = useState(false);
  const [dismissed, setDismissed] = useState<Set<number>>(new Set());
  const [viewingTx, setViewingTx] = useState<TransactionItem | null>(null);
  const [editingTx, setEditingTx] = useState<TransactionItem | null>(null);

  const allRows = pages.flat();
  const visibleRows = allRows.filter((tx) => !dismissed.has(tx.id));

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    setError(null);
    setPages([]);
    setNextCursor(null);
    setSelected(new Set());
    listTransactions({
      low_confidence: true,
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
        low_confidence: true,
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

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAll(checked: boolean) {
    setSelected(checked ? new Set(visibleRows.map((t) => t.id)) : new Set());
  }

  async function handleReEnrich() {
    if (selected.size === 0) return;
    setEnriching(true);
    setError(null);
    try {
      const res = await reEnrichTransactions([...selected]);
      setPages((prev) => {
        const updatedMap = new Map(res.items.map((t) => [t.id, t]));
        return prev.map((page) =>
          page.map((t) => updatedMap.get(t.id) ?? t).filter((t) => (t.confidence_score ?? 0) < 60)
        );
      });
      setSelected(new Set());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Re-enrich failed");
    } finally {
      setEnriching(false);
    }
  }

  async function handleDismiss(tx: TransactionItem) {
    setDismissed((prev) => new Set(prev).add(tx.id));
    await updateTransaction(tx.id, {
      description: tx.description,
      merchant_name: tx.merchant ?? null,
      category: tx.category ?? null,
      subcategory: tx.subcategory ?? null,
      notes: tx.notes ?? null,
      low_confidence_override: true,
    });
  }

  const filtersActive = Object.values(activeFilters).some(Boolean);
  const allSelected = visibleRows.length > 0 && visibleRows.every((t) => selected.has(t.id));

  return (
    <div className="p-4 md:p-6 max-w-6xl mx-auto">
      <div className="mb-4">
        <div className="flex items-center gap-2">
          <h1 className="text-2xl font-bold text-gray-900">Low Confidence Review</h1>
          <HelpIcon section="low-confidence" />
        </div>
        <p className="mt-1 text-sm text-gray-500">
          Transactions where Claude was uncertain about the merchant or category (confidence score
          &lt; 60). Re-enrich to get fresh classifications.
        </p>
        {importId !== undefined && (
          <p className="mt-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded px-3 py-1.5 inline-flex items-center gap-2">
            Filtered to import #{importId}.{" "}
            <Link to="/low-confidence" className="underline hover:text-amber-900">
              View all →
            </Link>
          </p>
        )}
        {!loading && (
          <p className="mt-1 text-sm font-medium text-amber-600">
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
            No low-confidence transactions. All enrichments look good, or import data first.
          </div>
        </div>
      )}

      {visibleRows.length > 0 && (
        <>
          <div className="mb-3 flex items-center gap-3">
            <input
              type="checkbox"
              checked={allSelected}
              onChange={(e) => toggleAll(e.target.checked)}
              className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
              aria-label="Select all"
            />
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
          <ul className="divide-y divide-gray-100 bg-white rounded-lg border border-gray-200 shadow-sm">
            {visibleRows.map((tx) => (
              <li
                key={tx.id}
                className={`px-4 py-3 flex gap-3 cursor-pointer hover:bg-gray-50 ${selected.has(tx.id) ? "bg-indigo-50" : ""}`}
                onClick={() => toggle(tx.id)}
              >
                <div className="pt-0.5 shrink-0" onClick={(e) => e.stopPropagation()}>
                  <input
                    type="checkbox"
                    checked={selected.has(tx.id)}
                    onChange={() => toggle(tx.id)}
                    className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                  />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-medium text-gray-900 truncate">{tx.description}</span>
                    <div
                      className="flex items-center gap-3 shrink-0"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <span className={`font-mono text-sm ${amountColor(tx.amount)}`}>
                        {formatCurrency(tx.amount)}
                      </span>
                      <button
                        onClick={() => setViewingTx(tx)}
                        className="text-gray-400 hover:text-indigo-600 transition-colors"
                        aria-label={`Edit ${tx.description}`}
                      >
                        ✎
                      </button>
                    </div>
                  </div>
                  <div className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-gray-500">
                    <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 font-medium">
                      {tx.confidence_score}/100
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
                  {tx.raw_description && (
                    <div className="mt-0.5 text-xs text-gray-400 truncate italic">
                      Raw: {tx.raw_description}
                    </div>
                  )}
                  <div className="mt-1" onClick={(e) => e.stopPropagation()}>
                    <button
                      onClick={() => handleDismiss(tx)}
                      className="text-xs text-gray-400 hover:text-gray-600 underline"
                    >
                      Dismiss
                    </button>
                  </div>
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
      {viewingTx && !editingTx && (
        <TransactionDetailModal
          tx={viewingTx}
          onClose={() => setViewingTx(null)}
          onEdit={(tx) => {
            setViewingTx(null);
            setEditingTx(tx);
          }}
        />
      )}
      {editingTx && (
        <EditTransactionModal
          tx={editingTx}
          onClose={() => setEditingTx(null)}
          onSaved={(updated) => {
            setPages((prev) =>
              prev.map((page) =>
                page
                  .map((t) => (t.id === updated.id ? updated : t))
                  .filter((t) => (t.confidence_score ?? 0) < 60)
              )
            );
            setEditingTx(null);
          }}
        />
      )}
    </div>
  );
}
