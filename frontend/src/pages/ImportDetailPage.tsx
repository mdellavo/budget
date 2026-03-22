import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getImportDetails } from "../api/client";
import HelpIcon from "../components/HelpIcon";
import { formatCurrency, formatDateTime } from "../lib/format";
import type { ImportDetail } from "../types";
import type { Data, Layout, Config } from "plotly.js";

declare const Plotly: {
  react: (el: HTMLElement, data: Data[], layout: Partial<Layout>, config?: Partial<Config>) => void;
};

function StatusBadge({ status }: { status: string }) {
  if (status === "complete")
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-green-50 text-green-700">
        Complete
      </span>
    );
  if (status === "aborted")
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-500">
        Aborted
      </span>
    );
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-yellow-50 text-yellow-700">
      In progress
    </span>
  );
}

export default function ImportDetailPage() {
  const { id } = useParams<{ id: string }>();
  const importId = Number(id);
  const [data, setData] = useState<ImportDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setError(null);
    getImportDetails(importId)
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load import details"))
      .finally(() => setLoading(false));
  }, [importId]);

  useEffect(() => {
    if (!data || !chartRef.current || data.by_month.length === 0) return;
    Plotly.react(
      chartRef.current,
      [
        {
          type: "bar",
          x: data.by_month.map((b) => b.month),
          y: data.by_month.map((b) => b.count),
          marker: { color: "#6366f1" },
        } as Data,
      ],
      {
        margin: { t: 10, r: 10, b: 60, l: 50 },
        xaxis: { title: "Month", tickangle: -45 },
        yaxis: { title: "Transactions", tickformat: "d" },
      } as Partial<Layout>,
      { responsive: true, displayModeBar: false } as Partial<Config>
    );
  }, [data]);

  if (loading) {
    return (
      <div className="p-8 text-center text-gray-400">
        <svg
          className="animate-spin h-6 w-6 text-indigo-500 mx-auto mb-2"
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
        >
          <circle
            className="opacity-25"
            cx="12"
            cy="12"
            r="10"
            stroke="currentColor"
            strokeWidth="4"
          />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
        </svg>
        Loading…
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8">
        <Link to="/imports" className="text-sm text-indigo-600 hover:underline mb-4 inline-block">
          ← Back to Imports
        </Link>
        <div className="mt-4 rounded-md bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      </div>
    );
  }

  if (!data) return null;

  const dateRange =
    data.min_date && data.max_date
      ? `${data.min_date} → ${data.max_date}`
      : (data.min_date ?? data.max_date ?? "—");

  return (
    <div className="p-4 md:p-8 max-w-4xl">
      <Link to="/imports" className="text-sm text-indigo-600 hover:underline mb-4 inline-block">
        ← Back to Imports
      </Link>

      <div className="flex items-start gap-3 mb-6 flex-wrap">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold text-gray-900 font-mono break-all">
              {data.filename}
            </h1>
            <HelpIcon section="imports" />
          </div>
          {data.account_name && <p className="text-sm text-gray-500 mt-0.5">{data.account_name}</p>}
          <p className="text-xs text-gray-400 mt-0.5">
            Imported {formatDateTime(data.imported_at)}
          </p>
        </div>
        <StatusBadge status={data.status} />
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-8">
        <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4">
          <p className="text-xs text-gray-500 mb-1">Transactions</p>
          <p className="text-2xl font-semibold text-gray-900 tabular-nums">
            {data.transaction_count.toLocaleString()}
          </p>
        </div>
        <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4">
          <p className="text-xs text-gray-500 mb-1">Total amount</p>
          <p
            className={`text-2xl font-semibold tabular-nums ${parseFloat(data.total_amount) < 0 ? "text-red-600" : "text-green-600"}`}
          >
            {formatCurrency(data.total_amount)}
          </p>
        </div>
        <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4 col-span-2 sm:col-span-1">
          <p className="text-xs text-gray-500 mb-1">Date range</p>
          <p className="text-sm font-medium text-gray-900 tabular-nums">{dateRange}</p>
        </div>
        <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4">
          <p className="text-xs text-gray-500 mb-1">Skipped duplicates</p>
          <p
            className={`text-2xl font-semibold tabular-nums ${data.skipped_duplicates > 0 ? "text-amber-600" : "text-gray-400"}`}
          >
            {data.skipped_duplicates}
          </p>
        </div>

        {data.low_confidence_count > 0 ? (
          <Link
            to={`/low-confidence?import_id=${data.id}`}
            className="bg-white rounded-md border border-amber-200 shadow-sm p-4 hover:bg-amber-50 transition-colors"
          >
            <p className="text-xs text-gray-500 mb-1">Low confidence</p>
            <p className="text-2xl font-semibold tabular-nums text-amber-600">
              {data.low_confidence_count}
            </p>
          </Link>
        ) : (
          <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4">
            <p className="text-xs text-gray-500 mb-1">Low confidence</p>
            <p className="text-2xl font-semibold tabular-nums text-gray-400">0</p>
          </div>
        )}

        {data.suspicious_count > 0 ? (
          <Link
            to={`/suspicious?import_id=${data.id}`}
            className="bg-white rounded-md border border-red-200 shadow-sm p-4 hover:bg-red-50 transition-colors"
          >
            <p className="text-xs text-gray-500 mb-1">Suspicious</p>
            <p className="text-2xl font-semibold tabular-nums text-red-600">
              {data.suspicious_count}
            </p>
          </Link>
        ) : (
          <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4">
            <p className="text-xs text-gray-500 mb-1">Suspicious</p>
            <p className="text-2xl font-semibold tabular-nums text-gray-400">0</p>
          </div>
        )}
      </div>

      {/* Histogram */}
      {data.by_month.length > 0 ? (
        <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4 mb-6">
          <h2 className="text-sm font-medium text-gray-700 mb-3">Transactions by month</h2>
          <div ref={chartRef} style={{ width: "100%", height: 300 }} />
        </div>
      ) : (
        <div className="bg-white rounded-md border border-gray-200 shadow-sm p-4 mb-6 text-sm text-gray-400">
          No transaction data available.
        </div>
      )}

      {/* View transactions link */}
      <Link
        to={`/transactions?import_id=${data.id}`}
        className="inline-flex items-center gap-2 rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
      >
        View transactions →
      </Link>
    </div>
  );
}
