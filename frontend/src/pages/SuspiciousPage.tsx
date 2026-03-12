import { useState, useEffect } from "react";
import { listTransactions } from "../api/client";
import { formatCurrency, amountColor } from "../lib/format";
import type { TransactionItem } from "../types";

export default function SuspiciousPage() {
  const [transactions, setTransactions] = useState<TransactionItem[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listTransactions({ suspicious: true, limit: 500, sort_by: "date", sort_dir: "desc" })
      .then((res) => {
        const sorted = [...res.items].sort(
          (a, b) => (b.suspicious_score ?? 0) - (a.suspicious_score ?? 0)
        );
        setTransactions(sorted);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="p-4 md:p-6 max-w-6xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Suspicious Transactions</h1>
        <p className="mt-1 text-sm text-gray-500">
          Transactions Claude flagged as potentially anomalous (score &ge; 50). Review and add notes
          as needed.
        </p>
        {transactions && transactions.length > 0 && (
          <p className="mt-1 text-sm font-medium text-red-600">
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
            No suspicious transactions found. This report updates automatically as new transactions
            are enriched.
          </div>
        </div>
      )}

      {transactions && transactions.length > 0 && (
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-xs text-gray-500 uppercase tracking-wide bg-gray-50">
                  <th className="px-4 py-2 text-left">Score</th>
                  <th className="px-4 py-2 text-left">Date</th>
                  <th className="px-4 py-2 text-left">Account</th>
                  <th className="px-4 py-2 text-left">Description</th>
                  <th className="px-4 py-2 text-right">Amount</th>
                  <th className="px-4 py-2 text-left">Category</th>
                  <th className="px-4 py-2 text-left">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {transactions.map((tx) => (
                  <tr key={tx.id} className="hover:bg-gray-50">
                    <td className="px-4 py-2">
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-red-50 text-red-700">
                        {tx.suspicious_score}/100
                      </span>
                    </td>
                    <td className="px-4 py-2 text-gray-500 whitespace-nowrap">{tx.date}</td>
                    <td className="px-4 py-2 text-gray-500 whitespace-nowrap">{tx.account}</td>
                    <td className="px-4 py-2 text-gray-900 max-w-xs truncate">{tx.description}</td>
                    <td className={`px-4 py-2 text-right font-mono ${amountColor(tx.amount)}`}>
                      {formatCurrency(tx.amount)}
                    </td>
                    <td className="px-4 py-2 text-gray-700">
                      {tx.category
                        ? tx.subcategory
                          ? `${tx.category} / ${tx.subcategory}`
                          : tx.category
                        : "—"}
                    </td>
                    <td className="px-4 py-2 text-gray-400 text-xs max-w-xs">
                      {tx.suspicious_reason ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
