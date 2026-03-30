import { useEffect, useRef, useState } from "react";
import HelpIcon from "../components/HelpIcon";
import { getForecast, getForecastSummary } from "../api/client";
import AiSummaryCard from "../components/AiSummaryCard";
import { formatCurrency } from "../lib/format";
import type { CashFlowMonth, FixedCategory, ForecastResponse, VariableCategory } from "../types";
import type { ReportSummary } from "../types";
import type { Data, Layout, Config } from "plotly.js";

declare const Plotly: {
  react: (el: HTMLElement, data: Data[], layout: Partial<Layout>, config?: Partial<Config>) => void;
};

function monthLabel(yyyyMm: string): string {
  const [y, m] = yyyyMm.split("-");
  return new Date(Number(y), Number(m) - 1, 1).toLocaleString("default", {
    month: "short",
    year: "numeric",
  });
}

function FixedCategoryAccordion({ row }: { row: FixedCategory }) {
  const [open, setOpen] = useState(false);
  const diff =
    row.budget !== null
      ? (Math.abs(parseFloat(row.projected)) - Math.abs(parseFloat(row.budget))).toFixed(2)
      : null;

  return (
    <>
      <tr
        className={`cursor-pointer select-none ${row.over_budget ? "bg-red-50" : "hover:bg-gray-50"}`}
        onClick={() => setOpen((v) => !v)}
      >
        <td className="px-4 py-2 font-medium text-gray-800">
          <div className="flex items-center gap-1">
            <span className="text-gray-400 text-xs">{open ? "▲" : "▼"}</span>
            {row.category}
          </div>
        </td>
        <td className="px-4 py-2 text-right text-gray-300 font-mono">—</td>
        <td className="px-4 py-2 text-right font-mono font-semibold text-gray-800">
          {formatCurrency(String(Math.abs(parseFloat(row.projected))))}
        </td>
        <td className="px-4 py-2 text-right font-mono text-gray-500">
          {row.budget !== null ? formatCurrency(String(Math.abs(parseFloat(row.budget)))) : "—"}
        </td>
        <td className="px-4 py-2 text-right font-mono">
          {diff !== null ? (
            <span className={parseFloat(diff) > 0 ? "text-red-600" : "text-green-600"}>
              {parseFloat(diff) > 0 ? "+" : ""}
              {formatCurrency(diff)}
            </span>
          ) : (
            <span className="text-gray-300">—</span>
          )}
        </td>
      </tr>
      {open && (
        <tr className="bg-gray-50 border-t border-gray-100">
          <td colSpan={5} className="px-6 py-2">
            <div className="space-y-0.5">
              {row.items.map((item, i) => (
                <div key={i} className="flex justify-between text-xs py-0.5">
                  <span className="text-gray-600">{item.label}</span>
                  <span className="font-mono text-gray-800">
                    {formatCurrency(String(Math.abs(parseFloat(item.monthly_cost))))}
                  </span>
                </div>
              ))}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function VariableRow({ row }: { row: VariableCategory }) {
  const diff =
    row.budget !== null
      ? (Math.abs(parseFloat(row.projected)) - Math.abs(parseFloat(row.budget))).toFixed(2)
      : null;

  return (
    <tr className={row.over_budget ? "bg-red-50" : "hover:bg-gray-50"}>
      <td className="px-4 py-2 font-medium text-gray-800">{row.category}</td>
      <td className="px-4 py-2 text-right font-mono text-gray-800">
        {formatCurrency(String(Math.abs(parseFloat(row.spent))))}
      </td>
      <td className="px-4 py-2 text-right font-mono font-semibold text-gray-800">
        {formatCurrency(String(Math.abs(parseFloat(row.projected))))}
      </td>
      <td className="px-4 py-2 text-right font-mono text-gray-500">
        {row.budget !== null ? formatCurrency(String(Math.abs(parseFloat(row.budget)))) : "—"}
      </td>
      <td className="px-4 py-2 text-right font-mono">
        {diff !== null ? (
          <span className={parseFloat(diff) > 0 ? "text-red-600" : "text-green-600"}>
            {parseFloat(diff) > 0 ? "+" : ""}
            {formatCurrency(diff)}
          </span>
        ) : (
          <span className="text-gray-300">—</span>
        )}
      </td>
    </tr>
  );
}

function CashFlowDetail({ month }: { month: CashFlowMonth }) {
  const [open, setOpen] = useState(false);
  const net = parseFloat(month.projected_net);

  const fixedExpenses = month.expense_items.filter((i) => i.is_recurring);
  const variableExpenses = month.expense_items.filter((i) => !i.is_recurring);
  const fixedExpTotal = fixedExpenses.reduce((s, i) => s + parseFloat(i.amount), 0);
  const variableExpTotal = variableExpenses.reduce((s, i) => s + parseFloat(i.amount), 0);

  const regularIncome = month.income_items.filter((i) => i.is_recurring);
  const otherIncome = month.income_items.filter((i) => !i.is_recurring);

  return (
    <div className="border border-gray-200 rounded-md overflow-hidden">
      <button
        className="w-full flex items-center justify-between px-4 py-3 bg-white hover:bg-gray-50 text-sm font-medium"
        onClick={() => setOpen((v) => !v)}
      >
        <span>{monthLabel(month.month)}</span>
        <div className="flex flex-col items-end gap-0.5">
          <div className="flex items-center gap-4">
            <span className="text-green-700">+{formatCurrency(month.projected_income)}</span>
            <span className="text-red-600">{formatCurrency(month.projected_expenses)}</span>
            <span className={`font-semibold ${net >= 0 ? "text-green-700" : "text-red-600"}`}>
              {net >= 0 ? "+" : ""}
              {formatCurrency(month.projected_net)}
            </span>
            <span className="text-gray-400 text-xs">{open ? "▲" : "▼"}</span>
          </div>
          <div className="text-xs text-gray-400 font-normal">
            {formatCurrency(String(fixedExpTotal))} fixed ·{" "}
            {formatCurrency(String(variableExpTotal))} variable
          </div>
        </div>
      </button>
      {open && (
        <div className="border-t border-gray-100 bg-gray-50 px-4 py-3 grid grid-cols-2 gap-4 text-xs">
          <div>
            <div className="font-semibold text-gray-700 mb-1">Income</div>
            {regularIncome.length > 0 && (
              <>
                <div className="text-xs font-medium text-gray-400 uppercase tracking-wide mt-1 mb-0.5">
                  Regular
                </div>
                {regularIncome.map((item, i) => (
                  <div key={i} className="flex justify-between py-0.5">
                    <span className="text-gray-600">{item.label}</span>
                    <span className="text-green-700 font-mono">+{formatCurrency(item.amount)}</span>
                  </div>
                ))}
              </>
            )}
            {otherIncome.length > 0 && (
              <>
                <div className="text-xs font-medium text-gray-400 uppercase tracking-wide mt-2 mb-0.5">
                  Other
                </div>
                {otherIncome.map((item, i) => (
                  <div key={i} className="flex justify-between py-0.5">
                    <span className="text-gray-600">{item.label}</span>
                    <span className="text-green-700 font-mono">+{formatCurrency(item.amount)}</span>
                  </div>
                ))}
              </>
            )}
          </div>
          <div>
            <div className="font-semibold text-gray-700 mb-1">Expenses</div>
            {fixedExpenses.length > 0 && (
              <>
                <div className="text-xs font-medium text-gray-400 uppercase tracking-wide mt-1 mb-0.5">
                  Fixed
                </div>
                {fixedExpenses.map((item, i) => (
                  <div key={i} className="flex justify-between py-0.5">
                    <span className="text-gray-600">{item.label}</span>
                    <span className="text-red-600 font-mono">{formatCurrency(item.amount)}</span>
                  </div>
                ))}
              </>
            )}
            {variableExpenses.length > 0 && (
              <>
                <div className="text-xs font-medium text-gray-400 uppercase tracking-wide mt-2 mb-0.5">
                  Variable
                </div>
                {variableExpenses.map((item, i) => (
                  <div key={i} className="flex justify-between py-0.5">
                    <span className="text-gray-600">{item.label}</span>
                    <span className="text-red-600 font-mono">{formatCurrency(item.amount)}</span>
                  </div>
                ))}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function ForecastPage() {
  const [data, setData] = useState<ForecastResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);
  const [summary, setSummary] = useState<ReportSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(true);

  useEffect(() => {
    getForecast()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    getForecastSummary()
      .then(setSummary)
      .catch(() => {})
      .finally(() => setSummaryLoading(false));
  }, []);

  function handleRegenerateSummary() {
    setSummary(null);
    setSummaryLoading(true);
    getForecastSummary(true)
      .then(setSummary)
      .catch(() => {})
      .finally(() => setSummaryLoading(false));
  }

  useEffect(() => {
    if (!data || !chartRef.current || data.cash_flow.length === 0) return;
    const el = chartRef.current;
    const months = data.cash_flow.map((m) => monthLabel(m.month));
    const incomes = data.cash_flow.map((m) => parseFloat(m.projected_income));
    const expenses = data.cash_flow.map((m) => Math.abs(parseFloat(m.projected_expenses)));
    const nets = data.cash_flow.map((m) => parseFloat(m.projected_net));
    const traces: Data[] = [
      {
        name: "Income",
        type: "bar",
        x: months,
        y: incomes,
        marker: { color: "#22c55e" },
      },
      {
        name: "Expenses",
        type: "bar",
        x: months,
        y: expenses,
        marker: { color: "#ef4444" },
      },
      {
        name: "Net",
        type: "scatter",
        mode: "lines+markers",
        x: months,
        y: nets,
        line: { color: "#6366f1", width: 2 },
        marker: { size: 6 },
        yaxis: "y",
      },
    ];
    const layout: Partial<Layout> = {
      barmode: "group",
      margin: { t: 10, r: 10, b: 40, l: 60 },
      legend: { orientation: "h", y: -0.15 },
      yaxis: { tickprefix: "$", automargin: true },
      plot_bgcolor: "transparent",
      paper_bgcolor: "transparent",
    };
    Plotly.react(el, traces, layout, { responsive: true, displayModeBar: false });
  }, [data]);

  const cm = data?.current_month;
  const hasCurrentMonthData =
    cm && (cm.fixed_categories.length > 0 || cm.variable_categories.length > 0);

  return (
    <div className="p-4 md:p-6 max-w-5xl mx-auto space-y-8">
      <div className="flex items-center gap-2">
        <h1 className="text-2xl font-bold text-gray-900">Forecast</h1>
        <HelpIcon section="forecast" />
      </div>

      <AiSummaryCard
        summary={summary}
        loading={summaryLoading}
        onRegenerate={handleRegenerateSummary}
      />

      {loading && <div className="text-sm text-gray-500">Loading…</div>}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 text-red-700 rounded text-sm">
          {error}
        </div>
      )}

      {/* Section 1 — End-of-month projections */}
      {cm && (
        <section>
          <h2 className="text-lg font-semibold text-gray-900 mb-1">
            This month —{" "}
            <span className="font-normal text-gray-500">
              day {cm.days_elapsed} of {cm.days_in_month}
            </span>
          </h2>
          <p className="text-sm text-gray-500 mb-3">
            Fixed charges list each detected recurring item under its category. Variable expenses
            are projected from current pace blended with 3-month average.
          </p>
          {!hasCurrentMonthData ? (
            <div className="text-sm text-gray-400 italic">No transaction data yet this month.</div>
          ) : (
            <div className="bg-white border border-gray-200 rounded-lg shadow-sm overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 text-xs text-gray-500 uppercase">
                  <tr>
                    <th className="text-left px-4 py-2">Category</th>
                    <th className="text-right px-4 py-2">Spent so far</th>
                    <th className="text-right px-4 py-2">Projected</th>
                    <th className="text-right px-4 py-2">Budget</th>
                    <th className="text-right px-4 py-2">Over/Under</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {cm.fixed_categories.length > 0 && (
                    <>
                      <tr className="bg-gray-50">
                        <td
                          colSpan={5}
                          className="px-4 py-1 text-xs font-medium text-gray-400 uppercase tracking-wide"
                        >
                          Fixed
                        </td>
                      </tr>
                      {cm.fixed_categories.map((row) => (
                        <FixedCategoryAccordion key={row.category} row={row} />
                      ))}
                    </>
                  )}
                  {cm.variable_categories.length > 0 && (
                    <>
                      <tr className="bg-gray-50">
                        <td
                          colSpan={5}
                          className="px-4 py-1 text-xs font-medium text-gray-400 uppercase tracking-wide"
                        >
                          Variable
                        </td>
                      </tr>
                      {cm.variable_categories.map((row) => (
                        <VariableRow key={row.category} row={row} />
                      ))}
                    </>
                  )}
                </tbody>
                {(() => {
                  const totalSpent = cm.variable_categories.reduce(
                    (s, r) => s + Math.abs(parseFloat(r.spent)),
                    0
                  );
                  const totalProjected = Math.abs(parseFloat(cm.total_projected));
                  const budgetedRows = [
                    ...cm.fixed_categories.filter((r) => r.budget !== null),
                    ...cm.variable_categories.filter((r) => r.budget !== null),
                  ];
                  const hasBudgets = budgetedRows.length > 0;
                  const totalBudget = budgetedRows.reduce(
                    (s, r) => s + Math.abs(parseFloat(r.budget!)),
                    0
                  );
                  const totalOverUnder = budgetedRows.reduce(
                    (s, r) =>
                      s + Math.abs(parseFloat(r.projected)) - Math.abs(parseFloat(r.budget!)),
                    0
                  );
                  return (
                    <tfoot className="border-t-2 border-gray-300 bg-gray-50 font-semibold text-sm">
                      <tr>
                        <td className="px-4 py-2">Total</td>
                        <td className="px-4 py-2 text-right font-mono text-gray-800">
                          {formatCurrency(String(totalSpent))}
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-gray-800">
                          {formatCurrency(String(totalProjected))}
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-gray-500">
                          {hasBudgets ? formatCurrency(String(totalBudget)) : "—"}
                        </td>
                        <td className="px-4 py-2 text-right font-mono">
                          {hasBudgets ? (
                            <span
                              className={totalOverUnder > 0 ? "text-red-600" : "text-green-600"}
                            >
                              {totalOverUnder > 0 ? "+" : ""}
                              {formatCurrency(String(totalOverUnder))}
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    </tfoot>
                  );
                })()}
              </table>
            </div>
          )}
        </section>
      )}

      {/* Section 2 — Cash flow forecast */}
      {data && data.cash_flow.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold text-gray-900 mb-1">Next 3 months</h2>
          <p className="text-sm text-gray-500 mb-3">
            Recurring items are projected at their detected monthly cost. Variable expenses use a
            3-month trailing average (excluding recurring).
          </p>
          <div ref={chartRef} className="w-full h-64 mb-4" aria-label="Cash flow forecast chart" />
          <div className="space-y-2">
            {data.cash_flow.map((month) => (
              <CashFlowDetail key={month.month} month={month} />
            ))}
          </div>
          {data.cash_flow.length > 0 && (
            <div className="mt-3 text-xs text-gray-500 text-right">
              Cumulative net after 3 months:{" "}
              <span
                className={`font-semibold ${parseFloat(data.cash_flow[data.cash_flow.length - 1].cumulative_net) >= 0 ? "text-green-700" : "text-red-600"}`}
              >
                {formatCurrency(data.cash_flow[data.cash_flow.length - 1].cumulative_net)}
              </span>
            </div>
          )}
        </section>
      )}

      {!loading && !error && data && !hasCurrentMonthData && data.cash_flow.length === 0 && (
        <div className="text-center py-16 text-gray-400 text-sm">
          Not enough transaction history to generate a forecast yet. Add more transactions and
          enrich them to see projections here.
        </div>
      )}
    </div>
  );
}
