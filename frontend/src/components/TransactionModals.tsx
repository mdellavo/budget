import { useState, useEffect, useRef } from "react";
import {
  listCategories,
  listMerchants,
  reEnrichTransactions,
  updateTransaction,
  fetchTags,
  dismissAlert,
} from "../api/client";
import type { TransactionUpdateBody } from "../api/client";
import type { CategoryItem, TransactionAlertItem, TransactionItem } from "../types";
import ComboBox from "./ComboBox";

// ---------------------------------------------------------------------------
// Shared helper
// ---------------------------------------------------------------------------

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

const ALERT_LABELS: Record<string, string> = {
  unusual_amount: "Unusual Amount",
  new_merchant: "New Merchant",
  bill_increase: "Bill Increase",
  possible_duplicate: "Possible Duplicate",
};

const ALERT_COLORS: Record<string, string> = {
  unusual_amount: "bg-orange-50 text-orange-700",
  new_merchant: "bg-blue-50 text-blue-700",
  bill_increase: "bg-yellow-50 text-yellow-700",
  possible_duplicate: "bg-purple-50 text-purple-700",
};

function AlertsSection({ tx }: { tx: TransactionItem }) {
  const initial = (tx.alerts ?? []).filter((a) => a.alert_type !== "suspicious");
  const [alerts, setAlerts] = useState<TransactionAlertItem[]>(initial);

  if (alerts.length === 0) return null;

  async function handleDismiss(alert: TransactionAlertItem) {
    setAlerts((prev) => prev.filter((a) => a.id !== alert.id));
    await dismissAlert(alert.id);
  }

  return (
    <div className="space-y-1.5">
      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Alerts</p>
      {alerts.map((alert) => (
        <div
          key={alert.id}
          className="flex items-start gap-2 px-3 py-2 rounded border border-gray-200 bg-gray-50"
        >
          <span
            className={`mt-0.5 shrink-0 px-1.5 py-0.5 rounded text-xs font-medium ${ALERT_COLORS[alert.alert_type] ?? "bg-gray-100 text-gray-700"}`}
          >
            {ALERT_LABELS[alert.alert_type] ?? alert.alert_type}
          </span>
          <span className="text-xs text-gray-600 flex-1">{alert.detail}</span>
          <button
            type="button"
            onClick={() => handleDismiss(alert)}
            className="shrink-0 text-xs text-gray-400 hover:text-gray-600 underline"
          >
            Dismiss
          </button>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// EditTransactionModal
// ---------------------------------------------------------------------------

export interface EditTransactionModalProps {
  tx: TransactionItem;
  onClose: () => void;
  onSaved: (updated: TransactionItem) => void;
}

const TAG_REGEX = /^[a-zA-Z0-9]+(-[a-zA-Z0-9]+)*$/;

export function EditTransactionModal({ tx, onClose, onSaved }: EditTransactionModalProps) {
  const [form, setForm] = useState({
    description: tx.description,
    merchant: tx.merchant ?? "",
    category: tx.category ?? "",
    subcategory: tx.subcategory ?? "",
    notes: tx.notes ?? "",
    card_number: tx.card_number ?? "",
    is_recurring: tx.is_recurring ?? false,
    is_refund: tx.is_refund ?? false,
    is_international: tx.is_international ?? false,
  });
  const [tags, setTags] = useState<string[]>(tx.tags ?? []);
  const [tagInput, setTagInput] = useState("");
  const [tagError, setTagError] = useState<string | null>(null);
  const [allTags, setAllTags] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [reEnriching, setReEnriching] = useState(false);
  const [unlinking, setUnlinking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [merchantSuggestions, setMerchantSuggestions] = useState<string[]>([]);
  const [allCategoryRows, setAllCategoryRows] = useState<CategoryItem[]>([]);

  // Load all category rows on mount
  useEffect(() => {
    listCategories()
      .then((res) => setAllCategoryRows(res.items))
      .catch(() => {});
  }, []);

  // Load all tags for autocomplete
  useEffect(() => {
    fetchTags()
      .then((res) => setAllTags(res.items))
      .catch(() => {});
  }, []);

  // Debounced merchant suggestions
  const merchantDebounce = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (merchantDebounce.current) clearTimeout(merchantDebounce.current);
    const query = form.merchant.trim();
    if (!query) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setMerchantSuggestions([]);
      return;
    }
    merchantDebounce.current = setTimeout(async () => {
      try {
        const res = await listMerchants({ name: query, limit: 20 });
        setMerchantSuggestions(res.items.map((m) => m.name));
      } catch {
        setMerchantSuggestions([]);
      }
    }, 300);
    return () => {
      if (merchantDebounce.current) clearTimeout(merchantDebounce.current);
    };
  }, [form.merchant]);

  // Category suggestions (client-side)
  const categoryQuery = form.category.toLowerCase();
  const categorySuggestions = Array.from(
    new Set(
      allCategoryRows.map((r) => r.category).filter((c) => c.toLowerCase().includes(categoryQuery))
    )
  );

  // Subcategory suggestions (client-side, filtered by selected category)
  const subcategoryQuery = form.subcategory.toLowerCase();
  const subcategorySuggestions = Array.from(
    new Set(
      allCategoryRows
        .filter((r) => !form.category || r.category === form.category)
        .map((r) => r.subcategory)
        .filter((s) => s.toLowerCase().includes(subcategoryQuery))
    )
  );

  function setField(key: keyof typeof form, value: string) {
    if (key === "category") {
      setForm((prev) => ({ ...prev, category: value, subcategory: "" }));
    } else if (key === "subcategory") {
      const match = allCategoryRows.find((r) => r.subcategory === value);
      setForm((prev) => ({
        ...prev,
        subcategory: value,
        ...(match ? { category: match.category } : {}),
      }));
    } else {
      setForm((prev) => ({ ...prev, [key]: value }));
    }
  }

  function addTag() {
    const name = tagInput.trim().toLowerCase();
    if (!name) return;
    if (!TAG_REGEX.test(name)) {
      setTagError("Invalid tag format. Use letters, numbers, and hyphens (e.g. home-improvement).");
      return;
    }
    if (tags.includes(name)) {
      setTagError("Tag already added.");
      return;
    }
    setTags((prev) => [...prev, name]);
    setTagInput("");
    setTagError(null);
  }

  function removeTag(name: string) {
    setTags((prev) => prev.filter((t) => t !== name));
  }

  async function handleReEnrich() {
    setReEnriching(true);
    setError(null);
    try {
      const res = await reEnrichTransactions([tx.id]);
      if (res.items[0]) {
        const updated = res.items[0];
        setForm({
          description: updated.description,
          merchant: updated.merchant ?? "",
          category: updated.category ?? "",
          subcategory: updated.subcategory ?? "",
          notes: updated.notes ?? "",
          card_number: updated.card_number ?? "",
          is_recurring: updated.is_recurring ?? false,
          is_refund: updated.is_refund ?? false,
          is_international: updated.is_international ?? false,
        });
        setTags(updated.tags ?? []);
        onSaved(updated);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Re-enrich failed");
    } finally {
      setReEnriching(false);
    }
  }

  async function handleUnlink() {
    setUnlinking(true);
    setError(null);
    try {
      const updated = await updateTransaction(tx.id, {
        description: form.description,
        merchant_name: form.merchant.trim() || null,
        category: form.category.trim() || null,
        subcategory: form.subcategory.trim() || null,
        notes: form.notes.trim() || null,
        card_number: form.card_number.trim() || null,
        tags,
        is_recurring: form.is_recurring,
        is_refund: form.is_refund,
        is_international: form.is_international,
        clear_linked_transaction: true,
      });
      onSaved(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to unlink");
    } finally {
      setUnlinking(false);
    }
  }

  async function handleSave() {
    setSaving(true);
    setError(null);
    try {
      const body: TransactionUpdateBody = {
        description: form.description,
        merchant_name: form.merchant.trim() || null,
        category: form.category.trim() || null,
        subcategory: form.subcategory.trim() || null,
        notes: form.notes.trim() || null,
        card_number: form.card_number.trim() || null,
        tags,
        is_recurring: form.is_recurring,
        is_refund: form.is_refund,
        is_international: form.is_international,
      };
      const updated = await updateTransaction(tx.id, body);
      onSaved(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save");
    } finally {
      setSaving(false);
    }
  }

  // Close on Escape
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const inputClass =
    "w-full border border-gray-300 rounded px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500";

  const { text: amountText } = formatAmount(tx.amount);

  return (
    <div
      className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="bg-white rounded-lg shadow-xl max-w-lg w-full"
        role="dialog"
        aria-modal="true"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
          <h2 className="text-base font-semibold text-gray-900">Edit Transaction</h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 focus:outline-none focus:ring-2 focus:ring-indigo-500 rounded"
            aria-label="Close"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-5 w-5"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path
                fillRule="evenodd"
                d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                clipRule="evenodd"
              />
            </svg>
          </button>
        </div>

        {/* Meta info */}
        <div className="px-5 py-3 bg-gray-50 border-b border-gray-200 text-sm text-gray-600 space-y-0.5">
          <div className="flex gap-4">
            <span>
              <span className="font-medium">Date:</span> {tx.date}
            </span>
            <span>
              <span className="font-medium">Amount:</span> {amountText}
            </span>
          </div>
          <div>
            <span className="font-medium">Account:</span> {tx.account}
          </div>
          {(tx.payment_channel || tx.is_refund || tx.is_international || tx.is_pending) && (
            <div className="flex gap-2 flex-wrap pt-0.5">
              {tx.payment_channel && (
                <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-600 font-mono">
                  {tx.payment_channel}
                </span>
              )}
              {tx.is_refund && (
                <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-amber-50 text-amber-700">
                  refund
                </span>
              )}
              {tx.is_international && (
                <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-sky-50 text-sky-700">
                  international
                </span>
              )}
              {tx.is_pending && (
                <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-600">
                  pending
                </span>
              )}
            </div>
          )}
        </div>

        {/* Form */}
        <div className="px-5 py-4 space-y-3">
          <div className="grid grid-cols-[120px_1fr] items-center gap-x-3 gap-y-3">
            <div className="flex justify-between items-center">
              <label className="text-sm text-gray-700 font-medium">Description</label>
              {tx.raw_description && (
                <button
                  type="button"
                  onClick={handleReEnrich}
                  disabled={reEnriching || saving}
                  className="text-xs text-indigo-600 hover:text-indigo-800 disabled:opacity-50 flex items-center gap-1"
                >
                  {reEnriching ? "Re-enriching…" : "Re-enrich"}
                </button>
              )}
            </div>
            <input
              type="text"
              value={form.description}
              onChange={(e) => setField("description", e.target.value)}
              className={inputClass}
            />

            <label className="text-sm text-gray-700 font-medium text-right">Merchant</label>
            <ComboBox
              value={form.merchant}
              onChange={(v) => setField("merchant", v)}
              suggestions={merchantSuggestions}
              placeholder="e.g. Starbucks"
              className={inputClass}
            />

            <label className="text-sm text-gray-700 font-medium text-right">Category</label>
            <ComboBox
              value={form.category}
              onChange={(v) => setField("category", v)}
              suggestions={categorySuggestions}
              placeholder="e.g. Food"
              className={inputClass}
            />

            <label className="text-sm text-gray-700 font-medium text-right">Subcategory</label>
            <ComboBox
              value={form.subcategory}
              onChange={(v) => setField("subcategory", v)}
              suggestions={subcategorySuggestions}
              placeholder="e.g. Groceries"
              className={inputClass}
            />

            <label className="text-sm text-gray-700 font-medium text-right">Notes</label>
            <input
              type="text"
              value={form.notes}
              onChange={(e) => setField("notes", e.target.value)}
              placeholder="Optional notes"
              className={inputClass}
            />

            <label className="text-sm text-gray-700 font-medium text-right">Card number</label>
            <input
              type="text"
              value={form.card_number}
              onChange={(e) => setField("card_number", e.target.value)}
              placeholder="e.g. 1234"
              className={inputClass + " font-mono"}
            />

            <span className="text-sm text-gray-700 font-medium text-right">Flags</span>
            <div className="flex gap-4 flex-wrap">
              {(
                [
                  ["is_recurring", "Recurring"],
                  ["is_refund", "Refund"],
                  ["is_international", "International"],
                ] as const
              ).map(([key, label]) => (
                <label
                  key={key}
                  className="flex items-center gap-1.5 text-sm text-gray-700 cursor-pointer select-none"
                >
                  <input
                    type="checkbox"
                    checked={form[key]}
                    onChange={(e) => setForm((prev) => ({ ...prev, [key]: e.target.checked }))}
                    className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  {label}
                </label>
              ))}
            </div>

            <label className="text-sm text-gray-700 font-medium text-right self-start pt-1">
              Tags
            </label>
            <div>
              <div className="flex gap-1.5 flex-wrap mb-1.5">
                {tags.map((t) => (
                  <span
                    key={t}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-violet-50 text-violet-700 border border-violet-200"
                  >
                    {t}
                    <button
                      type="button"
                      onClick={() => removeTag(t)}
                      className="text-violet-400 hover:text-violet-700 focus:outline-none"
                      aria-label={`Remove tag ${t}`}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
              <div className="flex gap-1.5">
                <input
                  type="text"
                  value={tagInput}
                  onChange={(e) => {
                    setTagInput(e.target.value);
                    setTagError(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addTag();
                    }
                  }}
                  placeholder="e.g. home-improvement"
                  list="tag-suggestions"
                  className={inputClass}
                />
                <datalist id="tag-suggestions">
                  {allTags
                    .filter((t) => !tags.includes(t))
                    .map((t) => (
                      <option key={t} value={t} />
                    ))}
                </datalist>
                <button
                  type="button"
                  onClick={addTag}
                  className="px-3 py-1.5 text-xs font-medium text-indigo-600 border border-indigo-300 rounded hover:bg-indigo-50 focus:outline-none focus:ring-2 focus:ring-indigo-500 whitespace-nowrap"
                >
                  Add
                </button>
              </div>
              {tagError && <p className="mt-1 text-xs text-red-600">{tagError}</p>}
            </div>
          </div>

          {tx.linked_transaction_id != null && (
            <div className="flex items-center gap-3 px-3 py-2 bg-indigo-50 border border-indigo-200 rounded text-sm">
              <span className="text-indigo-400">↔</span>
              <span className="text-indigo-700 font-medium">Linked transfer</span>
              <span className="text-indigo-500 text-xs font-mono">#{tx.linked_transaction_id}</span>
              <button
                type="button"
                onClick={handleUnlink}
                disabled={unlinking || saving}
                className="ml-auto px-2.5 py-1 text-xs font-medium text-red-600 border border-red-300 rounded hover:bg-red-50 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-red-400"
              >
                {unlinking ? "Unlinking…" : "Unlink"}
              </button>
            </div>
          )}

          {/* Alerts section */}
          <AlertsSection tx={tx} />

          {error && (
            <div className="px-3 py-2 bg-red-50 border border-red-200 text-red-700 rounded text-sm">
              {error}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center gap-2 px-5 py-4 border-t border-gray-200">
          <button
            type="button"
            onClick={async () => {
              setSaving(true);
              setError(null);
              try {
                const body: TransactionUpdateBody = {
                  description: form.description,
                  merchant_name: form.merchant.trim() || null,
                  category: form.category.trim() || null,
                  subcategory: form.subcategory.trim() || null,
                  notes: form.notes.trim() || null,
                  card_number: form.card_number.trim() || null,
                  tags,
                  is_recurring: form.is_recurring,
                  is_refund: form.is_refund,
                  is_international: form.is_international,
                  is_excluded: !tx.is_excluded,
                };
                const updated = await updateTransaction(tx.id, body);
                onSaved(updated);
              } catch (e) {
                setError(e instanceof Error ? e.message : "Failed to save");
              } finally {
                setSaving(false);
              }
            }}
            disabled={saving}
            className={`px-3 py-2 text-sm font-medium rounded border disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-gray-400 ${
              tx.is_excluded
                ? "text-green-700 border-green-300 hover:bg-green-50"
                : "text-gray-600 border-gray-300 hover:bg-gray-50"
            }`}
          >
            {tx.is_excluded ? "Include" : "Exclude"}
          </button>
          <div className="flex-1" />
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-gray-400"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={saving || !form.description.trim()}
            className="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded hover:bg-indigo-700 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            {saving ? "Saving…" : "Save changes"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// TransactionDetailModal
// ---------------------------------------------------------------------------

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex py-2.5 border-b border-gray-100 last:border-0">
      <dt className="w-32 shrink-0 text-sm font-medium text-gray-500">{label}</dt>
      <dd className="text-sm text-gray-900 min-w-0 break-words">{children}</dd>
    </div>
  );
}

export interface TransactionDetailModalProps {
  tx: TransactionItem;
  onClose: () => void;
  onEdit: (tx: TransactionItem) => void;
}

export function TransactionDetailModal({ tx, onClose, onEdit }: TransactionDetailModalProps) {
  const { text: amountText, positive } = formatAmount(tx.amount);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="bg-white rounded-lg shadow-xl max-w-md w-full"
        role="dialog"
        aria-modal="true"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
          <h2 className="text-base font-semibold text-gray-900">Transaction Details</h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 focus:outline-none focus:ring-2 focus:ring-indigo-500 rounded"
            aria-label="Close"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-5 w-5"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path
                fillRule="evenodd"
                d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                clipRule="evenodd"
              />
            </svg>
          </button>
        </div>

        {/* Fields */}
        <dl className="px-5 py-1">
          <Row label="Date">{tx.date}</Row>
          <Row label="Description">{tx.description}</Row>
          {tx.raw_description && tx.raw_description !== tx.description && (
            <Row label="Raw description">
              <span className="font-mono text-xs text-gray-500">{tx.raw_description}</span>
            </Row>
          )}
          <Row label="Amount">
            <span
              className={`font-mono font-medium ${positive ? "text-green-600" : "text-red-600"}`}
            >
              {amountText}
            </span>
          </Row>
          <Row label="Account">{tx.account}</Row>
          <Row label="Merchant">{tx.merchant ?? <span className="text-gray-400">—</span>}</Row>
          <Row label="Category">{tx.category ?? <span className="text-gray-400">—</span>}</Row>
          <Row label="Subcategory">
            {tx.subcategory ?? <span className="text-gray-400">—</span>}
          </Row>
          <Row label="Notes">{tx.notes ?? <span className="text-gray-400">—</span>}</Row>
          {tx.tags && tx.tags.length > 0 && (
            <Row label="Tags">
              <span className="inline-flex gap-1 flex-wrap">
                {tx.tags.map((t) => (
                  <span
                    key={t}
                    className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-violet-50 text-violet-700 border border-violet-200"
                  >
                    {t}
                  </span>
                ))}
              </span>
            </Row>
          )}
          {(tx.cardholder_name || tx.card_number) && (
            <Row label="Card">
              {tx.card_number && <span className="font-mono">ending in {tx.card_number}</span>}
              {tx.cardholder_name && (
                <span className="ml-2 text-gray-500">{tx.cardholder_name}</span>
              )}
            </Row>
          )}
          <Row label="Recurring">
            {tx.is_recurring ? (
              <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-indigo-50 text-indigo-600">
                Yes
              </span>
            ) : (
              <span className="text-gray-400">No</span>
            )}
          </Row>
          {tx.is_pending && (
            <Row label="Status">
              <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-600">
                Pending
              </span>
            </Row>
          )}
          {tx.is_refund && (
            <Row label="Refund">
              <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-amber-50 text-amber-700">
                Refund / Credit
              </span>
            </Row>
          )}
          {tx.is_international && (
            <Row label="International">
              <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-sky-50 text-sky-700">
                International
              </span>
            </Row>
          )}
          {tx.payment_channel && (
            <Row label="Channel">
              <span className="font-mono text-xs text-gray-600">{tx.payment_channel}</span>
            </Row>
          )}
          {tx.confidence_score !== null && tx.confidence_score !== undefined && (
            <Row label="Confidence">
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium ${
                  tx.confidence_score < 60
                    ? "bg-amber-50 text-amber-700"
                    : tx.confidence_score < 80
                      ? "bg-yellow-50 text-yellow-700"
                      : "bg-green-50 text-green-700"
                }`}
              >
                {tx.confidence_score}/100
              </span>
            </Row>
          )}
          {tx.suspicious_score !== null &&
            tx.suspicious_score !== undefined &&
            tx.suspicious_score >= 50 && (
              <Row label="Suspicious">
                <div className="flex flex-col gap-0.5">
                  <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-red-50 text-red-700">
                    {tx.suspicious_score}/100
                  </span>
                  {tx.suspicious_reason && (
                    <span className="text-xs text-red-600">{tx.suspicious_reason}</span>
                  )}
                </div>
              </Row>
            )}
          <Row label="ID">
            <span className="font-mono text-gray-400 text-xs">{tx.id}</span>
          </Row>
        </dl>

        {tx.simplefin_raw_json && (
          <details className="mt-2 px-5">
            <summary className="text-xs text-gray-400 cursor-pointer hover:text-gray-600 select-none">
              SimpleFIN raw data
            </summary>
            <pre className="mt-1 text-xs font-mono bg-gray-50 rounded p-2 overflow-auto max-h-48 text-gray-600 whitespace-pre-wrap break-all">
              {JSON.stringify(JSON.parse(tx.simplefin_raw_json), null, 2)}
            </pre>
          </details>
        )}

        {/* Footer */}
        <div className="flex justify-end gap-2 px-5 py-4 border-t border-gray-200">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-gray-400"
          >
            Close
          </button>
          <button
            type="button"
            onClick={() => onEdit(tx)}
            className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-4 w-4"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z" />
            </svg>
            Edit
          </button>
        </div>
      </div>
    </div>
  );
}
