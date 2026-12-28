import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import HelpIcon from "../components/HelpIcon";
import {
  abortSimplefinSync,
  connectSimplefin,
  disconnectSimplefin,
  getSimplefinConnection,
  getSimplefinSyncProgress,
  listSimplefinAccounts,
  listSimplefinSyncs,
  reEnrichAllSimplefin,
  reEnrichSimplefinSync,
  resetSimplefinCursor,
  setSimplefinAccountSyncEnabled,
  triggerSimplefinSync,
  updateSimplefinConnection,
} from "../api/client";
import { formatDateTime } from "../lib/format";
import type {
  SimplefinAccount,
  SimplefinConnectionStatus,
  SimplefinSyncItem,
  SimplefinSyncProgress,
} from "../types";

function StatusBadge({ status }: { status: string }) {
  const cls =
    status === "complete"
      ? "bg-green-100 text-green-800"
      : status === "failed"
        ? "bg-red-100 text-red-800"
        : status === "aborted"
          ? "bg-gray-100 text-gray-600"
          : "bg-yellow-100 text-yellow-800";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${cls}`}>
      {status}
    </span>
  );
}

export default function SimplefinPage() {
  const [connection, setConnection] = useState<SimplefinConnectionStatus | null>(null);
  const [setupToken, setSetupToken] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);

  const [syncing, setSyncing] = useState(false);
  const [activeSyncId, setActiveSyncId] = useState<number | null>(null);
  const [syncProgress, setSyncProgress] = useState<SimplefinSyncProgress | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const [syncs, setSyncs] = useState<SimplefinSyncItem[]>([]);
  const [accounts, setAccounts] = useState<SimplefinAccount[]>([]);
  const [toggling, setToggling] = useState<Set<number>>(new Set());
  const [reEnriching, setReEnriching] = useState<Set<number>>(new Set());
  const [reEnrichingAll, setReEnrichingAll] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [resettingCursor, setResettingCursor] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [intervalHours, setIntervalHours] = useState(12);
  const [savingInterval, setSavingInterval] = useState(false);
  const [intervalError, setIntervalError] = useState<string | null>(null);

  async function loadData() {
    try {
      const [conn, syncList] = await Promise.all([getSimplefinConnection(), listSimplefinSyncs()]);
      setConnection(conn);
      if (conn.connected && conn.sync_interval_hours != null) {
        setIntervalHours(conn.sync_interval_hours);
      }
      setSyncs(syncList.items);
      // Resume tracking if a sync is already in progress (e.g. navigated here mid-sync)
      const inProgressSync = syncList.items.find((s) => s.status === "in-progress");
      if (inProgressSync) {
        setSyncing(true);
        setActiveSyncId(inProgressSync.id);
      }
      if (conn.connected) {
        try {
          const acctData = await listSimplefinAccounts();
          setAccounts(acctData.accounts);
        } catch {
          // accounts may fail if network is unreachable — non-fatal
        }
      }
    } catch (e) {
      setLoadError(String(e));
    }
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadData();
  }, []);

  // Poll sync progress
  useEffect(() => {
    if (activeSyncId === null) return;
    pollRef.current = setInterval(async () => {
      try {
        const progress = await getSimplefinSyncProgress(activeSyncId);
        setSyncProgress(progress);
        if (progress.complete) {
          setSyncing(false);
          setActiveSyncId(null);
          clearInterval(pollRef.current!);
          pollRef.current = null;
          await loadData();
        }
      } catch {
        // ignore transient errors
      }
    }, 2000);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [activeSyncId]);

  async function handleConnect(e: FormEvent) {
    e.preventDefault();
    setConnectError(null);
    setConnecting(true);
    try {
      await connectSimplefin(setupToken.trim());
      setSetupToken("");
      await loadData();
    } catch (err) {
      setConnectError(String(err));
    } finally {
      setConnecting(false);
    }
  }

  async function handleDisconnect() {
    if (!confirm("Disconnect SimpleFIN? Your existing transactions will not be deleted.")) return;
    try {
      await disconnectSimplefin();
      setConnection({ connected: false });
      setAccounts([]);
    } catch (err) {
      alert(String(err));
    }
  }

  async function handleToggleSync(accountId: number, enabled: boolean) {
    setToggling((prev) => new Set(prev).add(accountId));
    setAccounts((prev) =>
      prev.map((a) => (a.local_account_id === accountId ? { ...a, sync_enabled: enabled } : a))
    );
    try {
      await setSimplefinAccountSyncEnabled(accountId, enabled);
    } catch (err) {
      // Revert on error
      setAccounts((prev) =>
        prev.map((a) => (a.local_account_id === accountId ? { ...a, sync_enabled: !enabled } : a))
      );
      alert(String(err));
    } finally {
      setToggling((prev) => {
        const next = new Set(prev);
        next.delete(accountId);
        return next;
      });
    }
  }

  async function handleReEnrich(syncId: number) {
    setReEnriching((prev) => new Set(prev).add(syncId));
    setSyncs((prev) => prev.map((s) => (s.id === syncId ? { ...s, status: "in-progress" } : s)));
    try {
      await reEnrichSimplefinSync(syncId);
      setSyncing(true);
      setActiveSyncId(syncId);
    } catch (err) {
      setSyncs((prev) => prev.map((s) => (s.id === syncId ? { ...s, status: "failed" } : s)));
      alert(String(err));
    } finally {
      setReEnriching((prev) => {
        const next = new Set(prev);
        next.delete(syncId);
        return next;
      });
    }
  }

  async function handleSync() {
    if (connection?.last_synced_at) {
      const lastSynced = new Date(
        connection.last_synced_at.endsWith("Z")
          ? connection.last_synced_at
          : connection.last_synced_at + "Z"
      );
      const hoursSince = (Date.now() - lastSynced.getTime()) / (1000 * 60 * 60);
      if (hoursSince < 4) {
        const mins = Math.round(hoursSince * 60);
        if (!confirm(`Last sync was ${mins} minute${mins === 1 ? "" : "s"} ago. Sync again?`))
          return;
      }
    }
    setSyncing(true);
    setSyncProgress(null);
    try {
      const res = await triggerSimplefinSync();
      setActiveSyncId(res.sync_id);
    } catch (err) {
      setSyncing(false);
      alert(String(err));
    }
  }

  async function handleCancelSync() {
    if (activeSyncId === null) return;
    setCancelling(true);
    try {
      await abortSimplefinSync(activeSyncId);
      // Polling loop stops automatically: abort sets status="aborted" which
      // the progress endpoint reports as complete=true
    } catch (err) {
      alert(String(err));
    } finally {
      setCancelling(false);
    }
  }

  async function handleReEnrichAll() {
    if (
      !confirm(
        "Re-enrich all SimpleFIN transactions? This will re-run AI enrichment for every sync."
      )
    )
      return;
    setReEnrichingAll(true);
    try {
      await reEnrichAllSimplefin();
      setSyncing(true);
    } catch (err) {
      alert(String(err));
    } finally {
      setReEnrichingAll(false);
    }
  }

  async function handleResetCursor() {
    if (
      !confirm(
        "Reset the sync window? The next sync will re-download the last 6 months of transactions. Duplicates will be skipped automatically."
      )
    )
      return;
    setResettingCursor(true);
    try {
      await resetSimplefinCursor();
      setConnection((prev) => (prev ? { ...prev, last_synced_at: null } : prev));
    } catch (err) {
      alert(String(err));
    } finally {
      setResettingCursor(false);
    }
  }

  async function handleToggleAutoSync() {
    if (!connection) return;
    const newEnabled = !(connection.auto_sync_enabled ?? true);
    setConnection((prev) => (prev ? { ...prev, auto_sync_enabled: newEnabled } : prev));
    try {
      const result = await updateSimplefinConnection({ auto_sync_enabled: newEnabled });
      setConnection((prev) =>
        prev
          ? {
              ...prev,
              auto_sync_enabled: result.auto_sync_enabled,
              scheduled_job_id: result.scheduled_job_id,
              next_run_at: result.next_run_at,
            }
          : prev
      );
    } catch (err) {
      setConnection((prev) => (prev ? { ...prev, auto_sync_enabled: !newEnabled } : prev));
      alert(String(err));
    }
  }

  async function handleSaveInterval() {
    if (intervalHours < 6) {
      setIntervalError("Minimum interval is 6 hours");
      return;
    }
    setIntervalError(null);
    setSavingInterval(true);
    try {
      const result = await updateSimplefinConnection({ sync_interval_hours: intervalHours });
      setConnection((prev) =>
        prev
          ? {
              ...prev,
              sync_interval_hours: result.sync_interval_hours,
              scheduled_job_id: result.scheduled_job_id,
              next_run_at: result.next_run_at,
            }
          : prev
      );
    } catch (err) {
      setIntervalError(String(err));
    } finally {
      setSavingInterval(false);
    }
  }

  if (loadError) {
    return <div className="p-8 text-red-600">Failed to load SimpleFIN status: {loadError}</div>;
  }

  if (connection === null) {
    return <div className="p-8 text-gray-500">Loading…</div>;
  }

  const pct =
    syncProgress && syncProgress.row_count > 0
      ? Math.round(
          ((syncProgress.enriched_rows + syncProgress.skipped_duplicates) /
            syncProgress.row_count) *
            100
        )
      : 0;

  return (
    <div className="p-4 md:p-8 max-w-3xl space-y-10">
      <div>
        <div className="flex items-center gap-2">
          <h1 className="text-2xl font-bold text-gray-900">SimpleFIN</h1>
          <HelpIcon section="simplefin" />
        </div>
        <p className="text-gray-500 mt-1">
          Connect your bank accounts via SimpleFIN Bridge for automatic transaction sync.
        </p>
      </div>

      {/* Connection panel */}
      <section>
        <h2 className="text-lg font-semibold text-gray-800 mb-4">Connection</h2>
        {!connection.connected ? (
          <div className="bg-white border border-gray-200 rounded-lg p-6 space-y-5">
            <ol className="list-decimal list-inside space-y-2 text-sm text-gray-600">
              <li>
                Visit <span className="font-mono text-gray-800">beta-bridge.simplefin.org</span> and
                connect your bank to get a Setup Token.
              </li>
              <li>Paste your Setup Token below.</li>
              <li>Click Connect — the app will claim an Access URL and store it securely.</li>
            </ol>
            <form onSubmit={handleConnect} className="flex gap-3">
              <input
                type="text"
                placeholder="Paste Setup Token…"
                value={setupToken}
                onChange={(e) => setSetupToken(e.target.value)}
                className="flex-1 border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                required
              />
              <button
                type="submit"
                disabled={connecting || !setupToken.trim()}
                className="px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-md hover:bg-indigo-700 disabled:opacity-50"
              >
                {connecting ? "Connecting…" : "Connect"}
              </button>
            </form>
            {connectError && <p className="text-sm text-red-600">{connectError}</p>}
          </div>
        ) : (
          <div className="bg-white border border-gray-200 rounded-lg p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="inline-block h-2 w-2 rounded-full bg-green-500" />
                  <span className="text-sm font-medium text-gray-800">Connected</span>
                </div>
                {connection.last_synced_at && (
                  <p className="text-xs text-gray-500">
                    Last synced: {formatDateTime(connection.last_synced_at)}
                  </p>
                )}
                {!connection.last_synced_at && (
                  <p className="text-xs text-gray-500">Never synced</p>
                )}
                {/* Auto-sync schedule */}
                <div className="mt-3 space-y-2">
                  <div className="flex items-center gap-2">
                    <button
                      role="switch"
                      aria-checked={connection.auto_sync_enabled ?? true}
                      aria-label="Auto-sync"
                      onClick={handleToggleAutoSync}
                      className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-500 ${
                        (connection.auto_sync_enabled ?? true) ? "bg-indigo-600" : "bg-gray-300"
                      }`}
                    >
                      <span
                        className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow transition-transform ${
                          (connection.auto_sync_enabled ?? true)
                            ? "translate-x-4"
                            : "translate-x-0.5"
                        }`}
                      />
                    </button>
                    <span className="text-xs text-gray-600">Auto-sync</span>
                  </div>
                  {(connection.auto_sync_enabled ?? true) && (
                    <>
                      {connection.next_run_at && (
                        <p className="text-xs text-gray-500">
                          Next scheduled sync: {formatDateTime(connection.next_run_at)}
                        </p>
                      )}
                      <div className="flex items-center gap-2">
                        <label htmlFor="interval-input" className="text-xs text-gray-600">
                          Sync every
                        </label>
                        <input
                          id="interval-input"
                          type="number"
                          min={6}
                          value={intervalHours}
                          onChange={(e) => setIntervalHours(Number(e.target.value))}
                          className="w-16 border border-gray-300 rounded-md px-2 py-1 text-sm text-center focus:outline-none focus:ring-2 focus:ring-indigo-500"
                        />
                        <span className="text-xs text-gray-600">hours</span>
                        <button
                          onClick={handleSaveInterval}
                          disabled={savingInterval}
                          className="px-3 py-1 bg-indigo-600 text-white text-xs font-medium rounded-md hover:bg-indigo-700 disabled:opacity-50"
                        >
                          {savingInterval ? "Saving…" : "Save"}
                        </button>
                      </div>
                      {intervalError && <p className="text-xs text-red-600">{intervalError}</p>}
                    </>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-4">
                <button
                  onClick={handleSync}
                  disabled={syncing}
                  className="px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-md hover:bg-indigo-700 disabled:opacity-50"
                >
                  {syncing ? "Syncing…" : "Sync Now"}
                </button>
                <button
                  onClick={handleResetCursor}
                  disabled={syncing || resettingCursor}
                  title="Clear the sync cursor so the next sync re-downloads the last 6 months"
                  className="text-sm text-gray-500 hover:text-gray-700 disabled:opacity-50"
                >
                  {resettingCursor ? "Resetting…" : "Reset sync window"}
                </button>
                <button
                  onClick={handleReEnrichAll}
                  disabled={reEnrichingAll || syncing}
                  title="Re-run AI enrichment for all SimpleFIN transactions"
                  className="text-sm text-gray-500 hover:text-indigo-600 disabled:opacity-50"
                >
                  {reEnrichingAll ? "Re-enriching…" : "Re-enrich all"}
                </button>
                <button
                  onClick={handleDisconnect}
                  className="text-sm text-red-500 hover:text-red-700"
                >
                  Disconnect
                </button>
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Sync progress */}
      {syncing && (
        <section>
          <h2 className="text-lg font-semibold text-gray-800 mb-3">Sync Progress</h2>
          <div className="bg-white border border-gray-200 rounded-lg p-5 space-y-3">
            <div className="flex justify-between text-sm text-gray-600">
              <span>
                {syncProgress
                  ? `${syncProgress.enriched_rows + syncProgress.skipped_duplicates} / ${syncProgress.row_count} transactions processed`
                  : "Starting…"}
              </span>
              <span>{pct}%</span>
            </div>
            <div className="w-full bg-gray-200 rounded-full h-2">
              <div
                className="bg-indigo-600 h-2 rounded-full transition-all"
                style={{ width: `${pct}%` }}
              />
            </div>
            {syncProgress && (
              <p className="text-xs text-gray-500">
                {syncProgress.skipped_duplicates} duplicates skipped
              </p>
            )}
            <div className="flex justify-end">
              <button
                onClick={handleCancelSync}
                disabled={cancelling}
                className="text-xs text-red-500 hover:text-red-700 disabled:opacity-50"
              >
                {cancelling ? "Cancelling…" : "Cancel sync"}
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Linked accounts */}
      {accounts.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold text-gray-800 mb-3">Linked Accounts</h2>
          <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                    SimpleFIN Account
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                    Local Account
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">
                    Balance
                  </th>
                  <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 uppercase">
                    Sync
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {accounts.map((a) => (
                  <tr key={a.sfin_id}>
                    <td className="px-4 py-3 text-gray-700">{a.name}</td>
                    <td className="px-4 py-3">
                      <Link to={`/accounts`} className="text-indigo-600 hover:underline">
                        {a.local_account_name}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-right text-gray-700">{a.balance ?? "—"}</td>
                    <td className="px-4 py-3 text-center">
                      <input
                        type="checkbox"
                        checked={a.sync_enabled}
                        disabled={toggling.has(a.local_account_id)}
                        onChange={(e) => handleToggleSync(a.local_account_id, e.target.checked)}
                        className="h-4 w-4 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500 disabled:opacity-50"
                        aria-label={`Toggle sync for ${a.name}`}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Sync history */}
      <section>
        <h2 className="text-lg font-semibold text-gray-800 mb-3">Sync History</h2>
        {syncs.length === 0 ? (
          <p className="text-sm text-gray-500">No syncs yet.</p>
        ) : (
          <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                    Date
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                    Status
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">
                    Transactions
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">
                    Skipped
                  </th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {syncs.map((s) => (
                  <tr key={s.id}>
                    <td className="px-4 py-3 text-gray-700">{formatDateTime(s.synced_at)}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={s.status} />
                      {s.error_message && (
                        <p
                          className={`mt-1 text-xs max-w-xs truncate ${s.status === "failed" ? "text-red-600" : "text-amber-600"}`}
                          title={s.error_message}
                        >
                          {s.error_message}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right text-gray-700">{s.enriched_rows}</td>
                    <td className="px-4 py-3 text-right text-gray-500">{s.skipped_duplicates}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end gap-3">
                        {s.enriched_rows > 0 && (
                          <Link
                            to={`/transactions?simplefin_sync_id=${s.id}`}
                            className="text-indigo-600 hover:underline text-xs"
                          >
                            View transactions
                          </Link>
                        )}
                        {s.status !== "in-progress" && (
                          <button
                            onClick={() => handleReEnrich(s.id)}
                            disabled={reEnriching.has(s.id) || syncing}
                            className="text-xs text-gray-500 hover:text-indigo-600 disabled:opacity-40"
                          >
                            Re-enrich
                          </button>
                        )}
                        {(s.status === "aborted" || s.status === "failed") && (
                          <button
                            onClick={handleSync}
                            disabled={syncing}
                            className="text-xs text-indigo-600 hover:text-indigo-800 disabled:opacity-40"
                          >
                            Restart
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
