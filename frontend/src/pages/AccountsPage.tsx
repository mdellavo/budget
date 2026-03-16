import { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import { listAccounts, updateAccount, deleteAccount } from "../api/client";
import HelpIcon from "../components/HelpIcon";
import type { AccountFilters } from "../api/client";
import type { AccountItem } from "../types";

type SortKey =
  | "name"
  | "institution"
  | "account_type"
  | "created_at"
  | "transaction_count"
  | "total_amount";

const COLUMNS: { label: string; key: SortKey; rightAlign?: boolean }[] = [
  { label: "Name", key: "name" },
  { label: "Institution", key: "institution" },
  { label: "Type", key: "account_type" },
  { label: "Created At", key: "created_at" },
  { label: "Txn Count", key: "transaction_count", rightAlign: true },
  { label: "Total Amount", key: "total_amount", rightAlign: true },
];

function formatAmount(amount: string): { text: string; positive: boolean } {
  const n = parseFloat(amount);
  return {
    text: new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
    }).format(n),
    positive: n >= 0,
  };
}

const EMPTY_FILTERS = { name: "", institution: "", account_type: "" };
type FormFilters = typeof EMPTY_FILTERS;

// ---------------------------------------------------------------------------
// View details modal
// ---------------------------------------------------------------------------
function ViewDetailsModal({
  account,
  onEdit,
  onClose,
}: {
  account: AccountItem;
  onEdit: () => void;
  onClose: () => void;
}) {
  const { text, positive } = formatAmount(account.total_amount);
  const sfJson = account.simplefin_raw_json
    ? JSON.stringify(JSON.parse(account.simplefin_raw_json), null, 2)
    : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-lg shadow-xl w-full max-w-2xl mx-4 p-6 max-h-[90vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between mb-4 shrink-0">
          <h2 className="text-lg font-semibold text-gray-900">{account.name}</h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 ml-4 text-xl leading-none"
          >
            &times;
          </button>
        </div>

        {/* Scrollable body */}
        <div className="overflow-y-auto flex-1 space-y-4">
          {/* Account fields */}
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-gray-500">Institution</dt>
              <dd className="text-gray-800">
                {account.institution ?? <span className="text-gray-300">—</span>}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Type</dt>
              <dd className="text-gray-800">
                {account.account_type ?? <span className="text-gray-300">—</span>}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Created</dt>
              <dd className="text-gray-800">
                {new Date(account.created_at).toLocaleDateString("en-US")}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Transactions</dt>
              <dd className="text-gray-800">{account.transaction_count}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Total</dt>
              <dd className={positive ? "text-green-600 font-mono" : "text-red-600 font-mono"}>
                {text}
              </dd>
            </div>
          </dl>

          {/* SimpleFIN JSON — shown only if present */}
          {sfJson && (
            <div className="border-t border-gray-100 pt-4">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">
                SimpleFIN raw data
              </p>
              <pre className="text-xs font-mono bg-gray-50 rounded p-3 overflow-auto max-h-72 text-gray-600 whitespace-pre-wrap break-all">
                {sfJson}
              </pre>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="mt-4 pt-4 border-t border-gray-100 shrink-0 flex items-center justify-between">
          <Link
            to={`/transactions?account=${encodeURIComponent(account.name)}`}
            className="text-sm text-indigo-600 hover:underline"
            onClick={onClose}
          >
            View transactions
          </Link>
          <div className="flex gap-2">
            <button
              onClick={onClose}
              className="px-3 py-1.5 text-sm border border-gray-300 text-gray-700 rounded hover:bg-gray-50"
            >
              Close
            </button>
            <button
              onClick={onEdit}
              className="px-3 py-1.5 text-sm bg-indigo-600 text-white rounded hover:bg-indigo-700"
            >
              Edit
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Edit modal
// ---------------------------------------------------------------------------
function EditModal({
  account,
  onSaved,
  onDeleted,
  onClose,
}: {
  account: AccountItem;
  onSaved: (updated: AccountItem) => void;
  onDeleted: () => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(account.name);
  const [institution, setInstitution] = useState(account.institution ?? "");
  const [accountType, setAccountType] = useState(account.account_type ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const { text: totalText, positive } = formatAmount(account.total_amount);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await updateAccount(account.id, {
        name: name.trim(),
        institution: institution.trim() || null,
        account_type: accountType.trim() || null,
      });
      onSaved({
        ...account,
        name: updated.name,
        institution: updated.institution,
        account_type: updated.account_type,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    setDeleting(true);
    setError(null);
    try {
      await deleteAccount(account.id);
      onDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
      setDeleting(false);
      setConfirmDelete(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-lg shadow-xl w-full max-w-sm mx-4 p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-900">Edit account</h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 ml-4 text-xl leading-none"
          >
            &times;
          </button>
        </div>

        <dl className="space-y-2 text-sm mb-4">
          <div className="flex justify-between">
            <dt className="text-gray-500">Created</dt>
            <dd className="text-gray-800">
              {new Date(account.created_at).toLocaleDateString("en-US")}
            </dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">Transactions</dt>
            <dd className="text-gray-800">{account.transaction_count}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">Total</dt>
            <dd className={positive ? "text-green-600 font-mono" : "text-red-600 font-mono"}>
              {totalText}
            </dd>
          </div>
        </dl>

        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="block text-xs text-gray-500 font-medium mb-1">Name</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="w-full border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs text-gray-500 font-medium mb-1">Institution</label>
            <input
              type="text"
              value={institution}
              onChange={(e) => setInstitution(e.target.value)}
              placeholder="e.g. Chase"
              className="w-full border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs text-gray-500 font-medium mb-1">Type</label>
            <input
              type="text"
              value={accountType}
              onChange={(e) => setAccountType(e.target.value)}
              placeholder="e.g. checking"
              className="w-full border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {error && <p className="text-red-600 text-xs">{error}</p>}

          <div className="flex gap-2 justify-end pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-1.5 text-sm border border-gray-300 text-gray-700 rounded hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || !name.trim()}
              className="px-3 py-1.5 text-sm bg-indigo-600 text-white rounded hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {saving ? "Saving…" : "Save"}
            </button>
          </div>
        </form>

        <div className="mt-4 pt-4 border-t border-gray-100">
          {confirmDelete ? (
            <div className="space-y-2">
              <p className="text-xs text-red-700">
                This will permanently delete the account and all {account.transaction_count}{" "}
                transaction{account.transaction_count !== 1 ? "s" : ""}. This cannot be undone.
              </p>
              <div className="flex gap-2">
                <button
                  onClick={() => setConfirmDelete(false)}
                  disabled={deleting}
                  className="px-3 py-1.5 text-xs border border-gray-300 text-gray-700 rounded hover:bg-gray-50 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  onClick={handleDelete}
                  disabled={deleting}
                  className="px-3 py-1.5 text-xs bg-red-600 text-white rounded hover:bg-red-700 disabled:opacity-50"
                >
                  {deleting ? "Deleting…" : "Confirm delete"}
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmDelete(true)}
              className="text-xs text-red-600 hover:text-red-800"
            >
              Delete account and all transactions…
            </button>
          )}
        </div>

        {account.simplefin_raw_json && (
          <details className="mt-4 pt-4 border-t border-gray-100">
            <summary className="text-xs text-gray-500 cursor-pointer hover:text-gray-700 select-none">
              SimpleFIN raw data
            </summary>
            <pre className="mt-2 text-xs font-mono bg-gray-50 rounded p-2 overflow-auto max-h-60 text-gray-600 whitespace-pre-wrap break-all">
              {JSON.stringify(JSON.parse(account.simplefin_raw_json), null, 2)}
            </pre>
          </details>
        )}
      </div>
    </div>
  );
}

export default function AccountsPage() {
  const [filters, setFilters] = useState<FormFilters>(EMPTY_FILTERS);
  const [appliedFilters, setAppliedFilters] = useState<FormFilters>(EMPTY_FILTERS);
  const [sortBy, setSortBy] = useState<SortKey>("name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [pages, setPages] = useState<AccountItem[][]>([]);
  const [nextCursor, setNextCursor] = useState<number | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingAccount, setEditingAccount] = useState<AccountItem | null>(null);
  const [viewingAccount, setViewingAccount] = useState<AccountItem | null>(null);

  const fetchFirstPage = useCallback(
    async (formFilters: FormFilters, sb: SortKey, sd: "asc" | "desc") => {
      setLoading(true);
      setError(null);
      setPages([]);
      setNextCursor(null);
      setHasMore(false);
      const apiFilters: AccountFilters = { sort_by: sb, sort_dir: sd };
      if (formFilters.name) apiFilters.name = formFilters.name;
      if (formFilters.institution) apiFilters.institution = formFilters.institution;
      if (formFilters.account_type) apiFilters.account_type = formFilters.account_type;
      try {
        const res = await listAccounts(apiFilters);
        setPages([res.items]);
        setNextCursor(res.next_cursor);
        setHasMore(res.has_more);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load accounts");
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    fetchFirstPage(appliedFilters, sortBy, sortDir);
  }, [appliedFilters, sortBy, sortDir, fetchFirstPage]);

  function handleSort(key: SortKey) {
    if (key === sortBy) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(key);
      setSortDir("desc");
    }
  }

  async function loadMore() {
    if (!nextCursor) return;
    setLoadingMore(true);
    const apiFilters: AccountFilters = {
      sort_by: sortBy,
      sort_dir: sortDir,
      after: nextCursor,
    };
    if (appliedFilters.name) apiFilters.name = appliedFilters.name;
    if (appliedFilters.institution) apiFilters.institution = appliedFilters.institution;
    if (appliedFilters.account_type) apiFilters.account_type = appliedFilters.account_type;
    try {
      const res = await listAccounts(apiFilters);
      setPages((prev) => [...prev, res.items]);
      setNextCursor(res.next_cursor);
      setHasMore(res.has_more);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load more");
    } finally {
      setLoadingMore(false);
    }
  }

  function handleApply(e: React.FormEvent) {
    e.preventDefault();
    setAppliedFilters(filters);
  }

  function handleClear() {
    setFilters(EMPTY_FILTERS);
    setAppliedFilters(EMPTY_FILTERS);
  }

  function handleAccountSaved(updated: AccountItem) {
    setPages((prev) =>
      prev.map((page) => page.map((item) => (item.id === updated.id ? updated : item)))
    );
    setEditingAccount(null);
  }

  function handleAccountDeleted(id: number) {
    setPages((prev) => prev.map((page) => page.filter((item) => item.id !== id)));
    setEditingAccount(null);
  }

  const allRows = pages.flat();

  return (
    <div className="p-4 md:p-8">
      <div className="flex items-center gap-2 mb-1">
        <h1 className="text-2xl font-semibold text-gray-900">Accounts</h1>
        <HelpIcon section="accounts" />
      </div>
      <p className="text-sm text-gray-500 mb-6">All bank accounts imported into the app.</p>

      {/* Filter bar */}
      <form
        onSubmit={handleApply}
        className="mb-6 bg-white border border-gray-200 rounded-md shadow-sm p-4"
      >
        <div className="flex gap-3 flex-wrap items-end">
          <div className="flex flex-col gap-1 w-full sm:w-auto">
            <label className="text-xs text-gray-500 font-medium">Name</label>
            <input
              type="text"
              value={filters.name}
              onChange={(e) => setFilters((f) => ({ ...f, name: e.target.value }))}
              placeholder="e.g. Checking"
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1 w-full sm:w-auto">
            <label className="text-xs text-gray-500 font-medium">Institution</label>
            <input
              type="text"
              value={filters.institution}
              onChange={(e) => setFilters((f) => ({ ...f, institution: e.target.value }))}
              placeholder="e.g. Chase"
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1 w-full sm:w-auto">
            <label className="text-xs text-gray-500 font-medium">Type</label>
            <input
              type="text"
              value={filters.account_type}
              onChange={(e) => setFilters((f) => ({ ...f, account_type: e.target.value }))}
              placeholder="e.g. checking"
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex-1" />
          <div className="flex gap-2">
            <button
              type="submit"
              className="px-4 py-1.5 bg-indigo-600 text-white text-sm font-medium rounded hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              Apply
            </button>
            <button
              type="button"
              onClick={handleClear}
              className="px-4 py-1.5 bg-white border border-gray-300 text-gray-700 text-sm font-medium rounded hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-gray-400"
            >
              Clear
            </button>
          </div>
        </div>
      </form>

      {error && (
        <div className="mb-4 px-4 py-3 bg-red-50 border border-red-200 text-red-700 rounded text-sm">
          {error}
        </div>
      )}

      {/* Table */}
      <div className="overflow-x-auto rounded-md border border-gray-200 bg-white shadow-sm">
        <table className="min-w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              {COLUMNS.map(({ label, key, rightAlign }) => (
                <th
                  key={key}
                  className={`px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider ${rightAlign ? "text-right" : "text-left"}`}
                >
                  <button
                    onClick={() => handleSort(key)}
                    className="flex items-center gap-1 hover:text-gray-800 transition-colors"
                  >
                    {label}
                    <span className="text-gray-400">
                      {sortBy === key ? (sortDir === "asc" ? "↑" : "↓") : ""}
                    </span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {loading ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-gray-400">
                  <div className="flex items-center justify-center gap-2">
                    <svg
                      className="animate-spin h-4 w-4 text-indigo-500"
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
                </td>
              </tr>
            ) : allRows.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-sm text-gray-400">
                  No accounts found.{" "}
                  <a href="/import" className="text-indigo-600 hover:underline">
                    Import a CSV
                  </a>{" "}
                  to create one.
                </td>
              </tr>
            ) : (
              allRows.map((row) => {
                const { text, positive } = formatAmount(row.total_amount);
                return (
                  <tr key={row.id} className="hover:bg-gray-50">
                    <td className="px-4 py-2 text-gray-800">
                      <button
                        onClick={() => setViewingAccount(row)}
                        className="text-indigo-600 hover:underline text-left"
                      >
                        {row.name}
                      </button>
                    </td>
                    <td className="px-4 py-2 text-gray-600">
                      {row.institution ?? <span className="text-gray-300">—</span>}
                    </td>
                    <td className="px-4 py-2 text-gray-600">
                      {row.account_type ?? <span className="text-gray-300">—</span>}
                    </td>
                    <td className="px-4 py-2 text-gray-600 tabular-nums">
                      {new Date(row.created_at).toLocaleDateString("en-US")}
                    </td>
                    <td className="px-4 py-2 text-right text-gray-600 tabular-nums">
                      {row.transaction_count}
                    </td>
                    <td
                      className={`px-4 py-2 text-right font-mono whitespace-nowrap ${
                        positive ? "text-green-600" : "text-red-600"
                      }`}
                    >
                      {text}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Load more */}
      {hasMore && !loading && (
        <div className="mt-4 flex justify-center">
          <button
            onClick={loadMore}
            disabled={loadingMore}
            className="flex items-center gap-2 px-5 py-2 bg-white border border-gray-300 text-gray-700 text-sm font-medium rounded hover:bg-gray-50 disabled:opacity-50"
          >
            {loadingMore ? (
              <>
                <svg
                  className="animate-spin h-4 w-4 text-gray-500"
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
              </>
            ) : (
              "Load more"
            )}
          </button>
        </div>
      )}

      {/* View details modal */}
      {viewingAccount && (
        <ViewDetailsModal
          account={viewingAccount}
          onEdit={() => {
            const acct = viewingAccount;
            setViewingAccount(null);
            setEditingAccount(acct);
          }}
          onClose={() => setViewingAccount(null)}
        />
      )}

      {/* Edit modal */}
      {editingAccount && (
        <EditModal
          account={editingAccount}
          onSaved={handleAccountSaved}
          onDeleted={() => handleAccountDeleted(editingAccount.id)}
          onClose={() => setEditingAccount(null)}
        />
      )}
    </div>
  );
}
