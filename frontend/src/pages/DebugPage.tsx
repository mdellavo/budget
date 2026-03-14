import { useEffect, useState } from "react";
import { getAiSummaryDebug, getEnrichmentDebug } from "../api/client";
import HelpIcon from "../components/HelpIcon";
import type {
  AiSummaryDebugResponse,
  AiSummaryTypeStats,
  BatchItem,
  EnrichmentDebugResponse,
  ImportBatchSummary,
  SimplefinSyncBatchSummary,
} from "../types";

// Enrichment: claude-sonnet-4-6 pricing
const INPUT_COST_PER_MTOK = 3.0;
const OUTPUT_COST_PER_MTOK = 15.0;

function calcCost(inputTok: number, outputTok: number): number {
  return (
    (inputTok / 1_000_000) * INPUT_COST_PER_MTOK + (outputTok / 1_000_000) * OUTPUT_COST_PER_MTOK
  );
}

// AI Summaries: claude-haiku-4-5 pricing
const HAIKU_INPUT_COST_PER_MTOK = 0.8;
const HAIKU_OUTPUT_COST_PER_MTOK = 4.0;

function calcHaikuCost(inputTok: number, outputTok: number): number {
  return (
    (inputTok / 1_000_000) * HAIKU_INPUT_COST_PER_MTOK +
    (outputTok / 1_000_000) * HAIKU_OUTPUT_COST_PER_MTOK
  );
}

function formatCost(cost: number): string {
  return `$${cost.toFixed(4)}`;
}

function formatCostPerRow(cost: number, rows: number): string {
  if (rows === 0) return "—";
  return `$${(cost / rows).toFixed(4)}`;
}

function formatNum(n: number): string {
  return n.toLocaleString();
}

function duration(b: BatchItem): string {
  if (!b.completed_at) return "—";
  const ms = new Date(b.completed_at).getTime() - new Date(b.started_at).getTime();
  return `${(ms / 1000).toFixed(1)}s`;
}

function BatchSubTable({ batches }: { batches: BatchItem[] }) {
  if (batches.length === 0)
    return <p className="text-gray-400 text-sm px-4 py-2">No batch records.</p>;
  return (
    <table className="w-full text-sm border-t border-gray-100">
      <thead>
        <tr className="bg-gray-50 text-gray-500 text-xs uppercase">
          <th className="px-4 py-2 text-left">Batch #</th>
          <th className="px-4 py-2 text-right">Rows</th>
          <th className="px-4 py-2 text-right">Input tokens</th>
          <th className="px-4 py-2 text-right">Output tokens</th>
          <th className="px-4 py-2 text-right">Cost</th>
          <th className="px-4 py-2 text-right">Cost/row</th>
          <th className="px-4 py-2 text-center">Status</th>
          <th className="px-4 py-2 text-right">Duration</th>
        </tr>
      </thead>
      <tbody>
        {batches.map((b) => (
          <tr key={b.id} className="border-t border-gray-100">
            <td className="px-4 py-2 text-gray-600">{b.batch_num + 1}</td>
            <td className="px-4 py-2 text-right text-gray-600">{b.row_count}</td>
            <td className="px-4 py-2 text-right text-gray-600">{formatNum(b.input_tokens)}</td>
            <td className="px-4 py-2 text-right text-gray-600">{formatNum(b.output_tokens)}</td>
            <td className="px-4 py-2 text-right text-gray-600">
              {formatCost(calcCost(b.input_tokens, b.output_tokens))}
            </td>
            <td className="px-4 py-2 text-right text-gray-600">
              {formatCostPerRow(calcCost(b.input_tokens, b.output_tokens), b.row_count)}
            </td>
            <td className="px-4 py-2 text-center">
              <span
                className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${
                  b.status === "success" ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"
                }`}
              >
                {b.status}
              </span>
            </td>
            <td className="px-4 py-2 text-right text-gray-600">{duration(b)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ImportRow({ imp }: { imp: ImportBatchSummary }) {
  const [expanded, setExpanded] = useState(false);
  const cost = calcCost(imp.total_input_tokens, imp.total_output_tokens);

  return (
    <>
      <tr
        className="border-t border-gray-200 hover:bg-gray-50 cursor-pointer"
        onClick={() => setExpanded((e) => !e)}
      >
        <td className="px-4 py-3 font-medium text-gray-800 max-w-xs truncate" title={imp.filename}>
          <span className="mr-2 text-gray-400">{expanded ? "▾" : "▸"}</span>
          {imp.filename}
        </td>
        <td className="px-4 py-3 text-gray-600 text-sm">
          {new Date(imp.imported_at).toLocaleDateString()}
        </td>
        <td className="px-4 py-3 text-center">
          <span
            className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${
              imp.status === "complete"
                ? "bg-green-100 text-green-700"
                : imp.status === "aborted"
                  ? "bg-red-100 text-red-700"
                  : "bg-yellow-100 text-yellow-700"
            }`}
          >
            {imp.status}
          </span>
        </td>
        <td className="px-4 py-3 text-right text-gray-600">{imp.row_count}</td>
        <td className="px-4 py-3 text-right text-gray-600">{imp.batch_count}</td>
        <td className="px-4 py-3 text-right text-gray-600">{formatNum(imp.total_input_tokens)}</td>
        <td className="px-4 py-3 text-right text-gray-600">{formatNum(imp.total_output_tokens)}</td>
        <td className="px-4 py-3 text-right font-medium text-gray-800">{formatCost(cost)}</td>
        <td className="px-4 py-3 text-right text-gray-600">
          {formatCostPerRow(cost, imp.row_count)}
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={9} className="bg-gray-50 border-b border-gray-200">
            <BatchSubTable batches={imp.batches} />
          </td>
        </tr>
      )}
    </>
  );
}

function SimplefinSyncRow({ sync }: { sync: SimplefinSyncBatchSummary }) {
  const [expanded, setExpanded] = useState(false);
  const cost = calcCost(sync.total_input_tokens, sync.total_output_tokens);
  const label = new Date(sync.synced_at).toLocaleString();

  return (
    <>
      <tr
        className="border-t border-gray-200 hover:bg-gray-50 cursor-pointer"
        onClick={() => setExpanded((e) => !e)}
      >
        <td className="px-4 py-3 font-medium text-gray-800 max-w-xs truncate" title={label}>
          <span className="mr-2 text-gray-400">{expanded ? "▾" : "▸"}</span>
          {label}
        </td>
        <td className="px-4 py-3 text-gray-600 text-sm">
          {new Date(sync.synced_at).toLocaleDateString()}
        </td>
        <td className="px-4 py-3 text-center">
          <span
            className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${
              sync.status === "complete"
                ? "bg-green-100 text-green-700"
                : sync.status === "failed"
                  ? "bg-red-100 text-red-700"
                  : "bg-yellow-100 text-yellow-700"
            }`}
          >
            {sync.status}
          </span>
        </td>
        <td className="px-4 py-3 text-right text-gray-600">{sync.row_count}</td>
        <td className="px-4 py-3 text-right text-gray-600">{sync.batch_count}</td>
        <td className="px-4 py-3 text-right text-gray-600">{formatNum(sync.total_input_tokens)}</td>
        <td className="px-4 py-3 text-right text-gray-600">
          {formatNum(sync.total_output_tokens)}
        </td>
        <td className="px-4 py-3 text-right font-medium text-gray-800">{formatCost(cost)}</td>
        <td className="px-4 py-3 text-right text-gray-600">
          {formatCostPerRow(cost, sync.row_count)}
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={9} className="bg-gray-50 border-b border-gray-200">
            <BatchSubTable batches={sync.batches} />
          </td>
        </tr>
      )}
    </>
  );
}

function SummaryTypeRow({ row }: { row: AiSummaryTypeStats }) {
  const cost = calcHaikuCost(row.total_input_tokens, row.total_output_tokens);
  const avgCost = row.count > 0 ? cost / row.count : 0;
  return (
    <tr className="border-t border-gray-200">
      <td className="px-4 py-3 font-medium text-gray-800">{row.period_type}</td>
      <td className="px-4 py-3 text-right text-gray-600">{row.count}</td>
      <td className="px-4 py-3 text-right text-gray-600">{formatNum(row.total_input_tokens)}</td>
      <td className="px-4 py-3 text-right text-gray-600">{formatNum(row.total_output_tokens)}</td>
      <td className="px-4 py-3 text-right text-gray-600">{formatNum(row.avg_input_tokens)}</td>
      <td className="px-4 py-3 text-right text-gray-600">{formatNum(row.avg_output_tokens)}</td>
      <td className="px-4 py-3 text-right font-medium text-gray-800">{formatCost(cost)}</td>
      <td className="px-4 py-3 text-right text-gray-600">{formatCost(avgCost)}</td>
    </tr>
  );
}

export default function DebugPage() {
  const [enrichData, setEnrichData] = useState<EnrichmentDebugResponse | null>(null);
  const [summaryData, setSummaryData] = useState<AiSummaryDebugResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getEnrichmentDebug(), getAiSummaryDebug()])
      .then(([enrich, summary]) => {
        setEnrichData(enrich);
        setSummaryData(summary);
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, []);

  const totalCost = enrichData
    ? calcCost(enrichData.total_input_tokens, enrichData.total_output_tokens)
    : 0;
  const totalRows = enrichData
    ? enrichData.imports.reduce((sum, imp) => sum + imp.row_count, 0) +
      enrichData.simplefin_syncs.reduce((sum, s) => sum + s.row_count, 0)
    : 0;

  const summaryTotalCost = summaryData
    ? calcHaikuCost(summaryData.total_input_tokens, summaryData.total_output_tokens)
    : 0;
  const summaryAvgCost =
    summaryData && summaryData.total_count > 0 ? summaryTotalCost / summaryData.total_count : 0;

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center gap-2 mb-6">
        <h1 className="text-2xl font-bold text-gray-900">API Usage Debug</h1>
        <HelpIcon section="debug" />
      </div>

      {loading && <p className="text-gray-500">Loading…</p>}
      {error && <p className="text-red-600">{error}</p>}

      {enrichData && (
        <>
          <h2 className="text-lg font-semibold text-gray-800 mb-3">Enrichment</h2>
          {/* Summary card */}
          <div className="bg-white rounded-lg border border-gray-200 p-5 mb-6 grid grid-cols-2 sm:grid-cols-3 gap-4">
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">Total rows</div>
              <div className="text-xl font-semibold text-gray-800">{formatNum(totalRows)}</div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Estimated cost
              </div>
              <div className="text-xl font-semibold text-indigo-600">{formatCost(totalCost)}</div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">Cost per row</div>
              <div className="text-xl font-semibold text-indigo-600">
                {formatCostPerRow(totalCost, totalRows)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Total input tokens
              </div>
              <div className="text-xl font-semibold text-gray-800">
                {formatNum(enrichData.total_input_tokens)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Total output tokens
              </div>
              <div className="text-xl font-semibold text-gray-800">
                {formatNum(enrichData.total_output_tokens)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">Total tokens</div>
              <div className="text-xl font-semibold text-gray-800">
                {formatNum(enrichData.total_input_tokens + enrichData.total_output_tokens)}
              </div>
            </div>
            <div className="col-span-2 sm:col-span-3 text-xs text-gray-400">
              Pricing: claude-sonnet-4-6 — $3.00/MTok input, $15.00/MTok output. Cache tokens not
              broken out separately.
            </div>
          </div>

          <h3 className="text-sm font-semibold text-gray-700 mb-2">CSV Imports</h3>
          {enrichData.imports.length === 0 ? (
            <div className="bg-white rounded-lg border border-gray-200 p-8 text-center text-gray-500 mb-4">
              No CSV enrichment batches recorded yet. Import a CSV to see data here.
            </div>
          ) : (
            <div className="bg-white rounded-lg border border-gray-200 overflow-hidden mb-4">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 text-gray-500 text-xs uppercase">
                    <th className="px-4 py-3 text-left">File</th>
                    <th className="px-4 py-3 text-left">Date</th>
                    <th className="px-4 py-3 text-center">Status</th>
                    <th className="px-4 py-3 text-right">Rows</th>
                    <th className="px-4 py-3 text-right">Batches</th>
                    <th className="px-4 py-3 text-right">Input tokens</th>
                    <th className="px-4 py-3 text-right">Output tokens</th>
                    <th className="px-4 py-3 text-right">Cost</th>
                    <th className="px-4 py-3 text-right">Cost/row</th>
                  </tr>
                </thead>
                <tbody>
                  {enrichData.imports.map((imp) => (
                    <ImportRow key={imp.id} imp={imp} />
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <h3 className="text-sm font-semibold text-gray-700 mb-2 mt-4">SimpleFIN Syncs</h3>
          {enrichData.simplefin_syncs.length === 0 ? (
            <div className="bg-white rounded-lg border border-gray-200 p-8 text-center text-gray-500 mb-8">
              No SimpleFIN enrichment batches recorded yet. Sync via SimpleFIN to see data here.
            </div>
          ) : (
            <div className="bg-white rounded-lg border border-gray-200 overflow-hidden mb-8">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 text-gray-500 text-xs uppercase">
                    <th className="px-4 py-3 text-left">Sync time</th>
                    <th className="px-4 py-3 text-left">Date</th>
                    <th className="px-4 py-3 text-center">Status</th>
                    <th className="px-4 py-3 text-right">Rows</th>
                    <th className="px-4 py-3 text-right">Batches</th>
                    <th className="px-4 py-3 text-right">Input tokens</th>
                    <th className="px-4 py-3 text-right">Output tokens</th>
                    <th className="px-4 py-3 text-right">Cost</th>
                    <th className="px-4 py-3 text-right">Cost/row</th>
                  </tr>
                </thead>
                <tbody>
                  {enrichData.simplefin_syncs.map((sync) => (
                    <SimplefinSyncRow key={sync.id} sync={sync} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {summaryData && (
        <>
          <h2 className="text-lg font-semibold text-gray-800 mb-3">AI Summaries</h2>
          {/* Summary card */}
          <div className="bg-white rounded-lg border border-gray-200 p-5 mb-6 grid grid-cols-2 sm:grid-cols-3 gap-4">
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Total cached summaries
              </div>
              <div className="text-xl font-semibold text-gray-800">
                {formatNum(summaryData.total_count)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Estimated cost
              </div>
              <div className="text-xl font-semibold text-indigo-600">
                {formatCost(summaryTotalCost)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Avg cost/call
              </div>
              <div className="text-xl font-semibold text-indigo-600">
                {formatCost(summaryAvgCost)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Total input tokens
              </div>
              <div className="text-xl font-semibold text-gray-800">
                {formatNum(summaryData.total_input_tokens)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">
                Total output tokens
              </div>
              <div className="text-xl font-semibold text-gray-800">
                {formatNum(summaryData.total_output_tokens)}
              </div>
            </div>
            <div>
              <div className="text-xs text-gray-500 uppercase tracking-wide mb-1">Total tokens</div>
              <div className="text-xl font-semibold text-gray-800">
                {formatNum(summaryData.total_input_tokens + summaryData.total_output_tokens)}
              </div>
            </div>
            <div className="col-span-2 sm:col-span-3 text-xs text-gray-400">
              Pricing: claude-haiku-4-5 — $0.80/MTok input, $4.00/MTok output.
            </div>
          </div>

          {summaryData.by_type.length === 0 ? (
            <div className="bg-white rounded-lg border border-gray-200 p-8 text-center text-gray-500 mb-4">
              No AI summaries recorded yet.
            </div>
          ) : (
            <div className="bg-white rounded-lg border border-gray-200 overflow-hidden mb-4">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 text-gray-500 text-xs uppercase">
                    <th className="px-4 py-3 text-left">Type</th>
                    <th className="px-4 py-3 text-right">Count</th>
                    <th className="px-4 py-3 text-right">Input tokens</th>
                    <th className="px-4 py-3 text-right">Output tokens</th>
                    <th className="px-4 py-3 text-right">Avg input</th>
                    <th className="px-4 py-3 text-right">Avg output</th>
                    <th className="px-4 py-3 text-right">Cost</th>
                    <th className="px-4 py-3 text-right">Avg cost/call</th>
                  </tr>
                </thead>
                <tbody>
                  {summaryData.by_type.map((row) => (
                    <SummaryTypeRow key={row.period_type} row={row} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="text-xs text-gray-400 mb-8">
            Only summaries generated after token tracking was enabled have non-zero counts.
          </p>
        </>
      )}
    </div>
  );
}
