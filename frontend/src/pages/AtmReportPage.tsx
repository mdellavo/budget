import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import HelpIcon from "../components/HelpIcon";
import { getAtmReport } from "../api/client";
import type { AtmReport, AtmTransaction } from "../types";

const fmt = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

function formatCurrency(amount: string) {
  return fmt.format(Math.abs(parseFloat(amount)));
}

function formatDate(iso: string) {
  return new Date(iso + "T00:00:00").toLocaleDateString();
}

type Period = "mtd" | "ytd" | "all";

const PERIOD_LABELS: Record<Period, string> = {
  mtd: "Month to date",
  ytd: "Year to date",
  all: "All time",
};

export default function AtmReportPage() {
  const [period, setPeriod] = useState<Period>("mtd");
  const [report, setReport] = useState<AtmReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setError(null);
    getAtmReport(period)
      .then(setReport)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, [period]);

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center gap-2 mb-6">
        <h1 className="text-2xl font-bold text-gray-900">ATM Fee Report</h1>
        <HelpIcon section="atm-report" />
      </div>

      {/* Period selector */}
      <div className="flex gap-2 mb-6">
        {(["mtd", "ytd", "all"] as Period[]).map((p) => (
          <button
            key={p}
            onClick={() => setPeriod(p)}
            className={`px-4 py-2 rounded-md text-sm font-medium ${
              period === p
                ? "bg-indigo-600 text-white"
                : "bg-white text-gray-600 border border-gray-300 hover:bg-gray-50"
            }`}
          >
            {PERIOD_LABELS[p]}
          </button>
        ))}
      </div>

      {error && (
        <div className="bg-red-50 text-red-700 border border-red-200 rounded-md p-4 mb-6">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-gray-500 text-sm">Loading…</div>
      ) : report ? (
        <>
          {/* Stat cards */}
          <div className="grid grid-cols-3 gap-4 mb-8">
            <StatCard label="Fee transactions" value={String(report.transaction_count)} plain />
            <StatCard label="Total ATM charges" value={formatCurrency(report.total_charged)} />
            <StatCard label="Total fees" value={formatCurrency(report.total_fees)} highlight />
          </div>

          {/* Transactions table */}
          {report.transactions.length === 0 ? (
            <p className="text-gray-500 text-sm">No ATM fee transactions found for this period.</p>
          ) : (
            <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 border-b border-gray-200 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Description</th>
                    <th className="px-4 py-3 text-right">Amount</th>
                    <th className="px-4 py-3 text-right">Withdrawal</th>
                    <th className="px-4 py-3 text-right">Fee</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {report.transactions.map((tx) => (
                    <TxRow key={tx.id} tx={tx} />
                  ))}
                </tbody>
                <tfoot>
                  <TotalsRow report={report} />
                </tfoot>
              </table>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}

function StatCard({
  label,
  value,
  plain,
  highlight,
}: {
  label: string;
  value: string;
  plain?: boolean;
  highlight?: boolean;
}) {
  return (
    <div className="bg-white border border-gray-200 rounded-lg p-4">
      <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{label}</p>
      <p
        className={`text-2xl font-semibold ${
          highlight ? "text-red-600" : plain ? "text-gray-800" : "text-gray-900"
        }`}
      >
        {value}
      </p>
    </div>
  );
}

function TxRow({ tx }: { tx: AtmTransaction }) {
  return (
    <tr className="hover:bg-gray-50">
      <td className="px-4 py-2 text-gray-600 whitespace-nowrap">{formatDate(tx.date)}</td>
      <td className="px-4 py-2 text-gray-900">
        <Link
          to={`/transactions?search=${encodeURIComponent(tx.description)}`}
          className="hover:text-indigo-600"
        >
          {tx.description}
        </Link>
      </td>
      <td className="px-4 py-2 text-right text-gray-700">{formatCurrency(tx.amount)}</td>
      <td className="px-4 py-2 text-right text-gray-500">{formatCurrency(tx.withdrawal)}</td>
      <td className="px-4 py-2 text-right font-medium text-red-600">{formatCurrency(tx.fee)}</td>
    </tr>
  );
}

function TotalsRow({ report }: { report: AtmReport }) {
  return (
    <tr className="bg-gray-50 border-t border-gray-200 font-medium text-sm">
      <td className="px-4 py-2 text-gray-500" colSpan={2}>
        Total ({report.transaction_count} transaction
        {report.transaction_count !== 1 ? "s" : ""})
      </td>
      <td className="px-4 py-2 text-right text-gray-700">{formatCurrency(report.total_charged)}</td>
      <td className="px-4 py-2 text-right text-gray-500">
        {formatCurrency(String(parseFloat(report.total_charged) - parseFloat(report.total_fees)))}
      </td>
      <td className="px-4 py-2 text-right text-red-600">{formatCurrency(report.total_fees)}</td>
    </tr>
  );
}
