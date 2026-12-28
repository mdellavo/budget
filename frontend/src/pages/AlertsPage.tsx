import { useState, useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { listAlerts, dismissAlert, updateTransaction, updateMerchant } from "../api/client";
import HelpIcon from "../components/HelpIcon";
import { formatCurrency, amountColor } from "../lib/format";
import type { AlertItem, AlertType } from "../types";

const ALERT_LABELS: Record<AlertType, string> = {
  suspicious: "Suspicious",
  unusual_amount: "Unusual Amount",
  new_merchant: "New Merchant",
  bill_increase: "Bill Increase",
  possible_duplicate: "Possible Duplicate",
};

const ALERT_COLORS: Record<AlertType, string> = {
  suspicious: "bg-red-50 text-red-700",
  unusual_amount: "bg-orange-50 text-orange-700",
  new_merchant: "bg-blue-50 text-blue-700",
  bill_increase: "bg-yellow-50 text-yellow-700",
  possible_duplicate: "bg-purple-50 text-purple-700",
};

const FILTER_TYPES: Array<{ value: string; label: string }> = [
  { value: "", label: "All" },
  { value: "suspicious", label: "Suspicious" },
  { value: "unusual_amount", label: "Unusual Amount" },
  { value: "new_merchant", label: "New Merchant" },
  { value: "bill_increase", label: "Bill Increase" },
  { value: "possible_duplicate", label: "Possible Duplicate" },
];

const EMPTY_FILTERS = {
  date_from: "",
  date_to: "",
};

export default function AlertsPage() {
  const [searchParams] = useSearchParams();
  const importId = searchParams.get("import_id") ?? undefined;

  const [alertType, setAlertType] = useState("");
  const [filterForm, setFilterForm] = useState(EMPTY_FILTERS);
  const [activeFilters, setActiveFilters] = useState(EMPTY_FILTERS);

  const [pages, setPages] = useState<AlertItem[][]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);

  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState<Set<string>>(new Set());

  const allItems = pages.flat();
  const visibleItems = allItems.filter((item) => !dismissed.has(item.id));

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    setError(null);
    setPages([]);
    setNextCursor(null);
    listAlerts({
      ...(alertType && { alert_type: alertType }),
      ...(activeFilters.date_from && { date_from: activeFilters.date_from }),
      ...(activeFilters.date_to && { date_to: activeFilters.date_to }),
      ...(importId && { import_id: importId }),
    })
      .then((res) => {
        setPages([res.items]);
        setNextCursor(res.next_cursor);
        setHasMore(res.has_more);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [alertType, activeFilters, importId]);

  async function loadMore() {
    if (!nextCursor) return;
    setLoadingMore(true);
    try {
      const res = await listAlerts({
        ...(alertType && { alert_type: alertType }),
        ...(activeFilters.date_from && { date_from: activeFilters.date_from }),
        ...(activeFilters.date_to && { date_to: activeFilters.date_to }),
        ...(importId && { import_id: importId }),
        after_id: nextCursor,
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

  function handleApply(e: { preventDefault(): void }) {
    e.preventDefault();
    setActiveFilters({ ...filterForm });
  }

  function handleClear() {
    setFilterForm(EMPTY_FILTERS);
    setActiveFilters(EMPTY_FILTERS);
  }

  const filtersActive = Object.values(activeFilters).some(Boolean);

  async function handleDismiss(item: AlertItem) {
    setDismissed((prev) => new Set(prev).add(item.id));
    if (item.alert_type === "suspicious") {
      const tx = item.transaction;
      await updateTransaction(tx.id, {
        description: tx.description,
        merchant_name: tx.merchant ?? null,
        category: tx.category ?? null,
        subcategory: tx.subcategory ?? null,
        notes: tx.notes ?? null,
        suspicious_override: true,
      });
    } else {
      const alertId = parseInt(item.id.slice(2), 10);
      await dismissAlert(alertId);
    }
  }

  async function handleMarkMerchantSafe(item: AlertItem) {
    const tx = item.transaction;
    if (!tx.merchant_id) return;
    setDismissed((prev) => {
      const next = new Set(prev);
      allItems
        .filter((i) => i.transaction.merchant_id === tx.merchant_id)
        .forEach((i) => next.add(i.id));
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
          <h1 className="text-2xl font-bold text-gray-900">Alerts</h1>
          <HelpIcon section="alerts" />
        </div>
        <p className="mt-1 text-sm text-gray-500">
          Transactions that need your attention — suspicious activity flagged by Claude and
          pattern-based anomalies detected from your transaction history.
        </p>
        {importId !== undefined && (
          <p className="mt-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded px-3 py-1.5 inline-flex items-center gap-2">
            Filtered to import #{importId}.{" "}
            <Link to="/alerts" className="underline hover:text-red-900">
              View all →
            </Link>
          </p>
        )}
      </div>

      {/* Alert type filter chips */}
      <div className="mb-3 flex flex-wrap gap-2">
        {FILTER_TYPES.map(({ value, label }) => (
          <button
            key={value}
            onClick={() => setAlertType(value)}
            className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${
              alertType === value
                ? "bg-indigo-600 text-white border-indigo-600"
                : "bg-white text-gray-600 border-gray-300 hover:bg-gray-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Date filter bar */}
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

      {!loading && !error && visibleItems.length === 0 && (
        <div className="text-center py-16 text-gray-400">
          <div className="text-4xl mb-3">✓</div>
          <div className="text-sm font-medium">
            No alerts found. This page updates automatically as new transactions are enriched.
          </div>
        </div>
      )}

      {visibleItems.length > 0 && (
        <>
          <ul className="divide-y divide-gray-100 bg-white rounded-lg border border-gray-200 shadow-sm">
            {visibleItems.map((item) => {
              const tx = item.transaction;
              return (
                <li key={item.id} className="px-4 py-3 hover:bg-gray-50">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-medium text-gray-900 truncate">{tx.description}</span>
                    <span className={`font-mono text-sm shrink-0 ${amountColor(tx.amount)}`}>
                      {formatCurrency(tx.amount)}
                    </span>
                  </div>
                  <div className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-gray-500">
                    <span
                      className={`inline-flex items-center px-1.5 py-0.5 rounded font-medium ${ALERT_COLORS[item.alert_type]}`}
                    >
                      {ALERT_LABELS[item.alert_type]}
                      {item.alert_type === "suspicious" && tx.suspicious_score != null
                        ? ` · ${tx.suspicious_score}/100`
                        : ""}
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
                  <div className="mt-0.5 text-xs text-gray-400 italic">{item.detail}</div>
                  <div className="mt-1 flex gap-2">
                    <button
                      onClick={() => handleDismiss(item)}
                      className="text-xs text-gray-400 hover:text-gray-600 underline"
                    >
                      Dismiss
                    </button>
                    {item.alert_type === "suspicious" && tx.merchant_id && (
                      <button
                        onClick={() => handleMarkMerchantSafe(item)}
                        className="text-xs text-gray-400 hover:text-gray-600 underline"
                      >
                        Never flag {tx.merchant ?? "this merchant"}
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          {hasMore && (
            <div className="mt-4 text-center">
              <button
                type="button"
                onClick={loadMore}
                disabled={loadingMore}
                className="px-4 py-2 text-sm font-medium text-indigo-600 border border-indigo-300 rounded hover:bg-indigo-50 disabled:opacity-50"
              >
                {loadingMore ? "Loading…" : `Load more (showing ${visibleItems.length})`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
