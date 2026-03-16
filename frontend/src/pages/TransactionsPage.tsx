import { useState, useEffect, useCallback, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useHasTransactions } from "../hooks/useHasTransactions";
import HelpIcon from "../components/HelpIcon";
import MerchantLogo from "../components/MerchantLogo";
import {
  listTransactions,
  getTransactionHistogram,
  listMerchants,
  listCategories,
  listCardHolders,
  listAccounts,
  parseQuery,
  updateTransaction,
  reEnrichTransactions,
  fetchTags,
} from "../api/client";
import type { TransactionFilters, TransactionUpdateBody } from "../api/client";
import type {
  CardHolderItem,
  CategoryItem,
  TransactionHistogramResponse,
  TransactionItem,
} from "../types";
import type { Data, Layout, Config } from "plotly.js";

declare const Plotly: {
  react: (el: HTMLElement, data: Data[], layout: Partial<Layout>, config?: Partial<Config>) => void;
};
import ComboBox from "../components/ComboBox";

type SortKey = "date" | "amount" | "description" | "merchant" | "category" | "account";

const COLUMNS: { label: string; key: SortKey; rightAlign?: boolean; hiddenClass?: string }[] = [
  { label: "Date", key: "date" },
  { label: "Description", key: "description" },
  { label: "Merchant", key: "merchant", hiddenClass: "hidden sm:table-cell" },
  { label: "Category / Subcategory", key: "category", hiddenClass: "hidden md:table-cell" },
  { label: "Amount", key: "amount", rightAlign: true },
  { label: "Account", key: "account", hiddenClass: "hidden md:table-cell" },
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

const EMPTY_FILTERS = {
  date_from: "",
  date_to: "",
  merchant: "",
  description: "",
  amount_min: "",
  amount_max: "",
  category: "",
  subcategory: "",
  accounts: [] as string[],
  import_id: "",
  simplefin_sync_id: "",
  is_recurring: "",
  is_refund: "",
  is_international: "",
  payment_channel: "",
  uncategorized: "",
  cardholder: "",
  tag: "",
  low_confidence: "",
  suspicious: "",
  pending: "",
};

type FormFilters = typeof EMPTY_FILTERS;

const ADVANCED_KEYS = [
  "amount_min",
  "amount_max",
  "cardholder",
  "tag",
  "is_recurring",
  "is_refund",
  "is_international",
  "payment_channel",
  "uncategorized",
  "low_confidence",
  "suspicious",
  "pending",
] as const;

function filtersFromParams(p: URLSearchParams): FormFilters {
  return {
    date_from: p.get("date_from") ?? "",
    date_to: p.get("date_to") ?? "",
    merchant: p.get("merchant") ?? "",
    description: p.get("description") ?? "",
    amount_min: p.get("amount_min") ?? "",
    amount_max: p.get("amount_max") ?? "",
    category: p.get("category") ?? "",
    subcategory: p.get("subcategory") ?? "",
    accounts: p.getAll("account"),
    import_id: p.get("import_id") ?? "",
    simplefin_sync_id: p.get("simplefin_sync_id") ?? "",
    is_recurring: p.get("is_recurring") ?? "",
    is_refund: p.get("is_refund") ?? "",
    is_international: p.get("is_international") ?? "",
    payment_channel: p.get("payment_channel") ?? "",
    uncategorized: p.get("uncategorized") ?? "",
    cardholder: p.get("cardholder") ?? "",
    tag: p.get("tag") ?? "",
    low_confidence: p.get("low_confidence") ?? "",
    suspicious: p.get("suspicious") ?? "",
    pending: p.get("pending") ?? "",
  };
}

function buildParams(f: FormFilters, sb: SortKey, sd: "asc" | "desc"): URLSearchParams {
  const p = new URLSearchParams();
  if (f.date_from) p.set("date_from", f.date_from);
  if (f.date_to) p.set("date_to", f.date_to);
  if (f.merchant) p.set("merchant", f.merchant);
  if (f.description) p.set("description", f.description);
  if (f.amount_min) p.set("amount_min", f.amount_min);
  if (f.amount_max) p.set("amount_max", f.amount_max);
  if (f.category) p.set("category", f.category);
  if (f.subcategory) p.set("subcategory", f.subcategory);
  for (const name of f.accounts) p.append("account", name);
  if (f.import_id) p.set("import_id", f.import_id);
  if (f.simplefin_sync_id) p.set("simplefin_sync_id", f.simplefin_sync_id);
  if (f.is_recurring) p.set("is_recurring", f.is_recurring);
  if (f.is_refund) p.set("is_refund", f.is_refund);
  if (f.is_international) p.set("is_international", f.is_international);
  if (f.payment_channel) p.set("payment_channel", f.payment_channel);
  if (f.uncategorized) p.set("uncategorized", f.uncategorized);
  if (f.cardholder) p.set("cardholder", f.cardholder);
  if (f.tag) p.set("tag", f.tag);
  if (f.low_confidence) p.set("low_confidence", f.low_confidence);
  if (f.suspicious) p.set("suspicious", f.suspicious);
  if (f.pending) p.set("pending", f.pending);
  if (sb !== "date") p.set("sort_by", sb);
  if (sd !== "desc") p.set("sort_dir", sd);
  return p;
}

function toApiFilters(f: FormFilters): TransactionFilters {
  const out: TransactionFilters = {};
  if (f.date_from) out.date_from = f.date_from;
  if (f.date_to) out.date_to = f.date_to;
  if (f.merchant) out.merchant = f.merchant;
  if (f.description) out.description = f.description;
  if (f.amount_min) out.amount_min = f.amount_min;
  if (f.amount_max) out.amount_max = f.amount_max;
  if (f.category) out.category = f.category;
  if (f.subcategory) out.subcategory = f.subcategory;
  if (f.accounts.length) out.account = f.accounts;
  if (f.import_id) out.import_id = parseInt(f.import_id, 10);
  if (f.simplefin_sync_id) out.simplefin_sync_id = parseInt(f.simplefin_sync_id, 10);
  if (f.is_recurring === "true") out.is_recurring = true;
  else if (f.is_recurring === "false") out.is_recurring = false;
  if (f.is_refund === "true") out.is_refund = true;
  else if (f.is_refund === "false") out.is_refund = false;
  if (f.is_international === "true") out.is_international = true;
  else if (f.is_international === "false") out.is_international = false;
  if (f.payment_channel) out.payment_channel = f.payment_channel;
  if (f.uncategorized === "true") out.uncategorized = true;
  if (f.cardholder) out.cardholder = f.cardholder;
  if (f.tag) out.tag = f.tag;
  if (f.low_confidence === "true") out.low_confidence = true;
  if (f.suspicious === "true") out.suspicious = true;
  if (f.pending === "true") out.pending = true;
  return out;
}

// ---------------------------------------------------------------------------
// EditTransactionModal
// ---------------------------------------------------------------------------

interface EditTransactionModalProps {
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

interface TransactionDetailModalProps {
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

// ---------------------------------------------------------------------------
// BulkEditBar
// ---------------------------------------------------------------------------

interface BulkEditBarProps {
  count: number;
  onApply: (updates: {
    merchant: string;
    category: string;
    subcategory: string;
    card_number: string;
  }) => void;
  onClear: () => void;
  saving: boolean;
  error: string | null;
  eligibleForReEnrich: number;
  onReEnrich: () => void;
  reEnriching: boolean;
  reEnrichError: string | null;
}

function BulkEditBar({
  count,
  onApply,
  onClear,
  saving,
  error,
  eligibleForReEnrich,
  onReEnrich,
  reEnriching,
  reEnrichError,
}: BulkEditBarProps) {
  const [form, setForm] = useState({
    merchant: "",
    category: "",
    subcategory: "",
    card_number: "",
  });
  const [merchantSuggestions, setMerchantSuggestions] = useState<string[]>([]);
  const [allCategoryRows, setAllCategoryRows] = useState<CategoryItem[]>([]);

  useEffect(() => {
    listCategories()
      .then((res) => setAllCategoryRows(res.items))
      .catch(() => {});
  }, []);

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

  const categoryQuery = form.category.toLowerCase();
  const categorySuggestions = Array.from(
    new Set(
      allCategoryRows.map((r) => r.category).filter((c) => c.toLowerCase().includes(categoryQuery))
    )
  );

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
    } else {
      setForm((prev) => ({ ...prev, [key]: value }));
    }
  }

  const allEmpty =
    !form.merchant.trim() &&
    !form.category.trim() &&
    !form.subcategory.trim() &&
    !form.card_number.trim();

  const inputClass =
    "border border-gray-300 rounded px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500";

  return (
    <div className="sticky top-0 z-10 mb-3 bg-indigo-50 border border-indigo-200 rounded-md shadow-sm">
      {eligibleForReEnrich > 0 && (
        <div className="flex items-center gap-3 px-4 py-2 border-b border-indigo-200">
          <button
            type="button"
            onClick={onReEnrich}
            disabled={reEnriching || saving}
            className="text-sm text-indigo-600 hover:text-indigo-800 disabled:opacity-50"
          >
            {reEnriching ? "Re-enriching…" : `Re-enrich (${eligibleForReEnrich} eligible)`}
          </button>
          {reEnrichError && <span className="text-sm text-red-600">{reEnrichError}</span>}
        </div>
      )}
      <div className="px-4 py-3 flex flex-wrap items-center gap-3">
        <span className="text-sm font-medium text-indigo-700 shrink-0">{count} selected</span>
        <div className="flex items-center gap-1.5">
          <label className="text-xs text-gray-500 font-medium">Merchant</label>
          <ComboBox
            value={form.merchant}
            onChange={(v) => setField("merchant", v)}
            suggestions={merchantSuggestions}
            placeholder="(no change)"
            className={inputClass}
          />
        </div>
        <div className="flex items-center gap-1.5">
          <label className="text-xs text-gray-500 font-medium">Category</label>
          <ComboBox
            value={form.category}
            onChange={(v) => setField("category", v)}
            suggestions={categorySuggestions}
            placeholder="(no change)"
            className={inputClass}
          />
        </div>
        <div className="flex items-center gap-1.5">
          <label className="text-xs text-gray-500 font-medium">Subcategory</label>
          <ComboBox
            value={form.subcategory}
            onChange={(v) => setField("subcategory", v)}
            suggestions={subcategorySuggestions}
            placeholder="(no change)"
            className={inputClass}
          />
        </div>
        <div className="flex items-center gap-1.5">
          <label className="text-xs text-gray-500 font-medium">Card number</label>
          <input
            type="text"
            value={form.card_number}
            onChange={(e) => setForm((prev) => ({ ...prev, card_number: e.target.value }))}
            placeholder="(no change)"
            className={inputClass + " font-mono w-28"}
          />
        </div>
        <button
          type="button"
          onClick={() => onApply(form)}
          disabled={allEmpty || saving}
          className="px-4 py-1.5 bg-indigo-600 text-white text-sm font-medium rounded hover:bg-indigo-700 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          {saving ? "Applying…" : "Apply"}
        </button>
        <button
          type="button"
          onClick={onClear}
          className="text-gray-400 hover:text-gray-700 focus:outline-none text-lg leading-none"
          aria-label="Clear selection"
          title="Clear selection"
        >
          ✕
        </button>
        {error && <span className="text-sm text-red-600">{error}</span>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// AccountMultiSelect
// ---------------------------------------------------------------------------

interface AccountMultiSelectProps {
  allAccounts: string[];
  selected: string[];
  onChange: (names: string[]) => void;
}

function AccountMultiSelect({ allAccounts, selected, onChange }: AccountMultiSelectProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    if (open) document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open]);

  const filtered = allAccounts.filter((n) => n.toLowerCase().includes(search.toLowerCase()));

  function toggle(name: string) {
    if (selected.includes(name)) {
      onChange(selected.filter((n) => n !== name));
    } else {
      onChange([...selected, name]);
    }
  }

  const label =
    selected.length === 0
      ? "Any account"
      : `${selected.length} account${selected.length > 1 ? "s" : ""}`;

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="border border-gray-300 rounded px-2 py-1.5 text-sm text-left w-40 focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white flex items-center justify-between gap-1"
      >
        <span className={selected.length === 0 ? "text-gray-400" : "text-gray-900"}>{label}</span>
        <svg className="h-4 w-4 text-gray-400 shrink-0" viewBox="0 0 20 20" fill="currentColor">
          <path
            fillRule="evenodd"
            d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
            clipRule="evenodd"
          />
        </svg>
      </button>
      {open && (
        <div className="absolute z-20 mt-1 w-56 bg-white border border-gray-200 rounded shadow-lg">
          <div className="p-2 border-b border-gray-100">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search accounts…"
              className="w-full border border-gray-300 rounded px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-indigo-500"
              autoFocus
            />
          </div>
          <ul className="max-h-48 overflow-y-auto py-1">
            {filtered.length === 0 && (
              <li className="px-3 py-2 text-xs text-gray-400">No accounts found</li>
            )}
            {filtered.map((name) => (
              <li key={name}>
                <label className="flex items-center gap-2 px-3 py-1.5 text-sm hover:bg-gray-50 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selected.includes(name)}
                    onChange={() => toggle(name)}
                    className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span className="truncate">{name}</span>
                </label>
              </li>
            ))}
          </ul>
        </div>
      )}
      {selected.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-1">
          {selected.map((name) => (
            <span
              key={name}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-indigo-50 text-indigo-700 border border-indigo-200"
            >
              {name}
              <button
                type="button"
                onClick={() => onChange(selected.filter((n) => n !== name))}
                className="text-indigo-400 hover:text-indigo-700 leading-none focus:outline-none"
                aria-label={`Remove ${name}`}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// TransactionsPage
// ---------------------------------------------------------------------------

export default function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const appliedFilters = filtersFromParams(searchParams);
  const hasActiveFilters = Object.values(appliedFilters).some((v) =>
    Array.isArray(v) ? v.length > 0 : v !== ""
  );
  const hasTransactions = useHasTransactions();
  const sortBy = (searchParams.get("sort_by") ?? "date") as SortKey;
  const sortDir = (searchParams.get("sort_dir") ?? "desc") as "asc" | "desc";

  const [filters, setFilters] = useState<FormFilters>(() => filtersFromParams(searchParams));

  // Sync draft to URL whenever URL changes externally (back/forward)
  useEffect(() => {
    setFilters(filtersFromParams(searchParams));
  }, [searchParams]);

  const [showAdvanced, setShowAdvanced] = useState(false);

  const advancedActiveCount = ADVANCED_KEYS.filter((k) => appliedFilters[k] !== "").length;

  // Auto-open advanced panel if advanced filters are active in the URL
  useEffect(() => {
    if (advancedActiveCount > 0) setShowAdvanced(true);
  }, [advancedActiveCount]);

  const [nlQuery, setNlQuery] = useState("");
  const [nlLoading, setNlLoading] = useState(false);
  const [nlExplanation, setNlExplanation] = useState<string | null>(null);
  const [nlError, setNlError] = useState<string | null>(null);

  async function handleNlSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!nlQuery.trim()) return;
    setNlLoading(true);
    setNlError(null);
    setNlExplanation(null);
    try {
      const { filters: parsed, explanation } = await parseQuery(nlQuery.trim());
      const merged: FormFilters = {
        ...EMPTY_FILTERS,
        date_from: parsed.date_from ?? "",
        date_to: parsed.date_to ?? "",
        merchant: parsed.merchant ?? "",
        description: parsed.description ?? "",
        amount_min: parsed.amount_min ?? "",
        amount_max: parsed.amount_max ?? "",
        category: parsed.category ?? "",
        subcategory: parsed.subcategory ?? "",
        accounts: parsed.account ?? [],
        is_recurring: parsed.is_recurring != null ? String(parsed.is_recurring) : "",
      };
      setFilters(merged);
      setNlExplanation(explanation);
      setSearchParams(buildParams(merged, sortBy, sortDir));
    } catch (e) {
      setNlError(e instanceof Error ? e.message : "Failed to parse query");
    } finally {
      setNlLoading(false);
    }
  }

  const [pages, setPages] = useState<TransactionItem[][]>([]);
  const [nextCursor, setNextCursor] = useState<number | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [totalCount, setTotalCount] = useState<number | null>(null);
  const [totalAmount, setTotalAmount] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [editingTx, setEditingTx] = useState<TransactionItem | null>(null);
  const [viewingTx, setViewingTx] = useState<TransactionItem | null>(null);

  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [bulkSaving, setBulkSaving] = useState(false);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const [bulkReEnriching, setBulkReEnriching] = useState(false);
  const [bulkReEnrichError, setBulkReEnrichError] = useState<string | null>(null);

  const [allCardholders, setAllCardholders] = useState<CardHolderItem[]>([]);
  const [cardholderSuggestions, setCardholderSuggestions] = useState<string[]>([]);

  const [allCategoryItems, setAllCategoryItems] = useState<CategoryItem[]>([]);
  const [allAccountNames, setAllAccountNames] = useState<string[]>([]);
  const [merchantFilterSuggestions, setMerchantFilterSuggestions] = useState<string[]>([]);
  const [allTagSuggestions, setAllTagSuggestions] = useState<string[]>([]);

  const [histData, setHistData] = useState<TransactionHistogramResponse | null>(null);
  const histChartRef = useRef<HTMLDivElement>(null);

  const categoryFilterSuggestions = (() => {
    const q = filters.category.trim().toLowerCase();
    if (!q) return [];
    return Array.from(
      new Set(allCategoryItems.map((r) => r.category).filter((c) => c.toLowerCase().includes(q)))
    ).slice(0, 10);
  })();

  const subcategoryFilterSuggestions = (() => {
    const q = filters.subcategory.trim().toLowerCase();
    if (!q) return [];
    return Array.from(
      new Set(
        allCategoryItems
          .filter((r) => !filters.category.trim() || r.category === filters.category.trim())
          .map((r) => r.subcategory)
          .filter((s) => s.toLowerCase().includes(q))
      )
    ).slice(0, 10);
  })();

  const fetchFirstPage = useCallback(
    async (formFilters: FormFilters, sb: SortKey, sd: "asc" | "desc") => {
      setLoading(true);
      setError(null);
      setPages([]);
      setSelectedIds(new Set());
      setNextCursor(null);
      setHasMore(false);
      setTotalCount(null);
      setTotalAmount(null);
      try {
        const res = await listTransactions({
          ...toApiFilters(formFilters),
          sort_by: sb,
          sort_dir: sd,
        });
        setPages([res.items]);
        setNextCursor(res.next_cursor);
        setHasMore(res.has_more);
        setTotalCount(res.total_count);
        setTotalAmount(res.total_amount);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load transactions");
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    fetchFirstPage(appliedFilters, sortBy, sortDir);
  }, [searchParams, fetchFirstPage]);

  useEffect(() => {
    getTransactionHistogram(toApiFilters(filtersFromParams(searchParams)))
      .then(setHistData)
      .catch(() => {});
  }, [searchParams]);

  useEffect(() => {
    if (!histData || !histChartRef.current || histData.buckets.length === 0) return;
    Plotly.react(
      histChartRef.current,
      [
        {
          type: "bar",
          x: histData.buckets.map((b) => b.date),
          y: histData.buckets.map((b) => b.count),
          marker: { color: "#6366f1" },
        } as Data,
      ],
      {
        margin: { t: 5, r: 10, b: 45, l: 40 },
        xaxis: { tickangle: -45 },
        yaxis: { title: "Count", tickformat: "d" },
      } as Partial<Layout>,
      { responsive: true, displayModeBar: false } as Partial<Config>
    );
  }, [histData]);

  useEffect(() => {
    listCardHolders({ limit: 100 })
      .then((res) => setAllCardholders(res.items))
      .catch(() => {});
  }, []);

  useEffect(() => {
    listCategories()
      .then((r) => setAllCategoryItems(r.items))
      .catch(() => {});
  }, []);

  useEffect(() => {
    listAccounts({ limit: 500 })
      .then((r) => setAllAccountNames(r.items.map((a) => a.name)))
      .catch(() => {});
  }, []);

  useEffect(() => {
    fetchTags()
      .then((r) => setAllTagSuggestions(r.items))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const query = filters.cardholder.trim().toLowerCase();
    if (!query) {
      setCardholderSuggestions([]);
      return;
    }
    const seen = new Set<string>();
    const suggestions: string[] = [];
    for (const ch of allCardholders) {
      if (
        ch.card_number &&
        ch.card_number.toLowerCase().includes(query) &&
        !seen.has(ch.card_number)
      ) {
        suggestions.push(ch.card_number);
        seen.add(ch.card_number);
      }
      if (ch.name && ch.name.toLowerCase().includes(query) && !seen.has(ch.name)) {
        suggestions.push(ch.name);
        seen.add(ch.name);
      }
    }
    setCardholderSuggestions(suggestions.slice(0, 10));
  }, [filters.cardholder, allCardholders]);

  const merchantFilterDebounce = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (merchantFilterDebounce.current) clearTimeout(merchantFilterDebounce.current);
    const query = filters.merchant.trim();
    if (!query) {
      setMerchantFilterSuggestions([]);
      return;
    }
    merchantFilterDebounce.current = setTimeout(async () => {
      try {
        const res = await listMerchants({ name: query, limit: 10 });
        setMerchantFilterSuggestions(res.items.map((m) => m.name));
      } catch {
        setMerchantFilterSuggestions([]);
      }
    }, 300);
    return () => {
      if (merchantFilterDebounce.current) clearTimeout(merchantFilterDebounce.current);
    };
  }, [filters.merchant]);

  function handleSort(key: SortKey) {
    const newDir = key === sortBy ? (sortDir === "asc" ? "desc" : "asc") : "desc";
    setSearchParams(buildParams(appliedFilters, key, newDir), { replace: true });
  }

  async function loadMore() {
    if (!nextCursor) return;
    setLoadingMore(true);
    try {
      const res = await listTransactions({
        ...toApiFilters(appliedFilters),
        after: nextCursor,
        sort_by: sortBy,
        sort_dir: sortDir,
      });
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
    setSearchParams(buildParams(filters, sortBy, sortDir));
  }

  function handleClear() {
    setFilters(EMPTY_FILTERS);
    setSearchParams(buildParams(EMPTY_FILTERS, "date", "desc"));
  }

  function setField(key: keyof FormFilters, value: string | string[]) {
    setFilters((prev) => ({ ...prev, [key]: value }));
  }

  function handleSaved(updated: TransactionItem) {
    setPages((prev) =>
      prev.map((page) => page.map((row) => (row.id === updated.id ? updated : row)))
    );
    setEditingTx(null);
    setViewingTx(null);
  }

  async function handleBulkApply(updates: {
    merchant: string;
    category: string;
    subcategory: string;
    card_number: string;
  }) {
    setBulkSaving(true);
    setBulkError(null);
    const ids = [...selectedIds];
    let failed = 0;
    for (const id of ids) {
      const tx = allRows.find((r) => r.id === id)!;
      try {
        const updated = await updateTransaction(id, {
          description: tx.description,
          merchant_name: updates.merchant.trim() || tx.merchant || null,
          category: updates.category.trim() || tx.category || null,
          subcategory: updates.subcategory.trim() || tx.subcategory || null,
          notes: tx.notes,
          card_number: updates.card_number.trim() || tx.card_number || null,
        });
        setPages((prev) =>
          prev.map((page) => page.map((r) => (r.id === updated.id ? updated : r)))
        );
      } catch {
        failed++;
      }
    }
    setBulkSaving(false);
    if (failed === 0) {
      setSelectedIds(new Set());
    } else {
      setBulkError(`${failed} transaction(s) failed to update`);
    }
  }

  const allRows = pages.flat();

  const eligibleForReEnrich = [...selectedIds].filter(
    (id) => allRows.find((r) => r.id === id)?.raw_description
  ).length;

  async function handleBulkReEnrich() {
    setBulkReEnriching(true);
    setBulkReEnrichError(null);
    try {
      const res = await reEnrichTransactions([...selectedIds]);
      setPages((prev) =>
        prev.map((page) =>
          page.map((r) => {
            const updated = res.items.find((u) => u.id === r.id);
            return updated ?? r;
          })
        )
      );
      setSelectedIds(new Set());
    } catch (e) {
      setBulkReEnrichError(e instanceof Error ? e.message : "Re-enrich failed");
    } finally {
      setBulkReEnriching(false);
    }
  }

  const selectAllRef = useRef<HTMLInputElement>(null);
  const allSelected = allRows.length > 0 && allRows.every((r) => selectedIds.has(r.id));
  const someSelected = allRows.some((r) => selectedIds.has(r.id));
  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someSelected && !allSelected;
    }
  }, [someSelected, allSelected]);

  return (
    <div className="p-4 md:p-8">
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
          onSaved={handleSaved}
        />
      )}

      <div className="flex items-baseline gap-3 mb-1">
        <h1 className="text-2xl font-semibold text-gray-900">Transactions</h1>
        <HelpIcon section="transactions" />
        {totalCount !== null && (
          <span className="text-sm text-gray-500">
            {totalCount.toLocaleString()} {totalCount === 1 ? "transaction" : "transactions"}
            {totalAmount !== null && (
              <>
                {" · "}
                <span className={parseFloat(totalAmount) >= 0 ? "text-green-600" : "text-gray-500"}>
                  {new Intl.NumberFormat("en-US", {
                    style: "currency",
                    currency: "USD",
                  }).format(parseFloat(totalAmount))}
                </span>
              </>
            )}
          </span>
        )}
      </div>
      <p className="text-sm text-gray-500 mb-6">
        Browse, search, and edit all imported transactions.
      </p>

      {/* Natural language query bar */}
      <form onSubmit={handleNlSubmit} className="mb-4">
        <div className="flex gap-2">
          <input
            type="text"
            value={nlQuery}
            onChange={(e) => setNlQuery(e.target.value)}
            placeholder='Ask in plain English, e.g. "restaurants last quarter" or "groceries from Chase"'
            className="flex-1 border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
          />
          <button
            type="submit"
            disabled={nlLoading || !nlQuery.trim()}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-md hover:bg-indigo-700 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            {nlLoading ? (
              <>
                <svg
                  className="animate-spin h-4 w-4"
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
                Asking…
              </>
            ) : (
              "Ask"
            )}
          </button>
        </div>
        {nlExplanation && (
          <div className="mt-2 flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-700 text-xs font-medium">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="h-3.5 w-3.5"
                viewBox="0 0 20 20"
                fill="currentColor"
              >
                <path
                  fillRule="evenodd"
                  d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z"
                  clipRule="evenodd"
                />
              </svg>
              {nlExplanation}
            </span>
            <button
              type="button"
              onClick={() => setNlExplanation(null)}
              className="text-gray-400 hover:text-gray-600 text-xs"
              aria-label="Dismiss"
            >
              ✕
            </button>
          </div>
        )}
        {nlError && <p className="mt-2 text-xs text-red-600">{nlError}</p>}
      </form>

      {/* Filter bar */}
      <form
        onSubmit={handleApply}
        className="mb-6 bg-white border border-gray-200 rounded-md shadow-sm p-4 space-y-3"
      >
        {/* Primary filters — always visible */}
        <div className="flex gap-3 flex-wrap">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500 font-medium">Date from</label>
            <input
              type="date"
              value={filters.date_from}
              onChange={(e) => setField("date_from", e.target.value)}
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500 font-medium">Date to</label>
            <input
              type="date"
              value={filters.date_to}
              onChange={(e) => setField("date_to", e.target.value)}
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500 font-medium">Merchant</label>
            <ComboBox
              value={filters.merchant}
              onChange={(v) => setField("merchant", v)}
              suggestions={merchantFilterSuggestions}
              placeholder="e.g. Starbucks"
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500 font-medium">Description</label>
            <input
              type="text"
              value={filters.description}
              onChange={(e) => setField("description", e.target.value)}
              placeholder="Search description"
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500 font-medium">Category</label>
            <ComboBox
              value={filters.category}
              onChange={(v) => setField("category", v)}
              suggestions={categoryFilterSuggestions}
              placeholder="e.g. Food"
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500 font-medium">Subcategory</label>
            <ComboBox
              value={filters.subcategory}
              onChange={(v) => setField("subcategory", v)}
              suggestions={subcategoryFilterSuggestions}
              placeholder="e.g. Groceries"
              className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500 font-medium">Account</label>
            <AccountMultiSelect
              allAccounts={allAccountNames}
              selected={filters.accounts}
              onChange={(names) => setField("accounts", names)}
            />
          </div>
        </div>

        {/* Advanced filters — collapsible */}
        {showAdvanced && (
          <div className="flex gap-3 flex-wrap border-t border-gray-100 pt-3">
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Amount min</label>
              <input
                type="text"
                value={filters.amount_min}
                onChange={(e) => setField("amount_min", e.target.value)}
                placeholder="e.g. -50"
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Amount max</label>
              <input
                type="text"
                value={filters.amount_max}
                onChange={(e) => setField("amount_max", e.target.value)}
                placeholder="e.g. 0"
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Card Holder</label>
              <ComboBox
                value={filters.cardholder}
                onChange={(v) => setField("cardholder", v)}
                suggestions={cardholderSuggestions}
                displayValue={(s) => (/^\d+$/.test(s) ? `ending in ${s}` : s)}
                placeholder="e.g. 1234"
                className="border border-gray-300 rounded px-2 py-1.5 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Tag</label>
              <ComboBox
                value={filters.tag}
                onChange={(v) => setField("tag", v)}
                suggestions={allTagSuggestions}
                placeholder="e.g. rent"
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Recurring</label>
              <select
                value={filters.is_recurring}
                onChange={(e) => setField("is_recurring", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="true">Recurring only</option>
                <option value="false">Non-recurring only</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Refund</label>
              <select
                value={filters.is_refund}
                onChange={(e) => setField("is_refund", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="true">Refunds only</option>
                <option value="false">Exclude refunds</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">International</label>
              <select
                value={filters.is_international}
                onChange={(e) => setField("is_international", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="true">International only</option>
                <option value="false">Domestic only</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Channel</label>
              <select
                value={filters.payment_channel}
                onChange={(e) => setField("payment_channel", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="purchase">Purchase</option>
                <option value="refund">Refund</option>
                <option value="fee">Fee</option>
                <option value="interest">Interest</option>
                <option value="p2p">P2P</option>
                <option value="atm">ATM</option>
                <option value="transfer">Transfer</option>
                <option value="payroll">Payroll</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Uncategorized</label>
              <select
                value={filters.uncategorized}
                onChange={(e) => setField("uncategorized", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="true">Uncategorized only</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Confidence</label>
              <select
                value={filters.low_confidence}
                onChange={(e) => setField("low_confidence", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="true">Low confidence only (&lt;60)</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Suspicious</label>
              <select
                value={filters.suspicious}
                onChange={(e) => setField("suspicious", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="true">Suspicious only (≥50)</option>
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs text-gray-500 font-medium">Status</label>
              <select
                value={filters.pending}
                onChange={(e) => setField("pending", e.target.value)}
                className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All</option>
                <option value="true">Pending only</option>
              </select>
            </div>
          </div>
        )}

        {/* Actions row: toggle on left, Apply/Clear on right */}
        <div className="flex gap-3 flex-wrap items-center">
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="text-sm text-indigo-600 hover:text-indigo-800 font-medium flex items-center gap-1"
          >
            {showAdvanced ? "Fewer filters \u25b2" : "More filters \u25bc"}
            {!showAdvanced && advancedActiveCount > 0 && (
              <span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold">
                {advancedActiveCount}
              </span>
            )}
          </button>
          <div className="flex-1" />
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
      </form>

      {error && (
        <div className="mb-4 px-4 py-3 bg-red-50 border border-red-200 text-red-700 rounded text-sm">
          {error}
        </div>
      )}

      {selectedIds.size > 0 && (
        <BulkEditBar
          count={selectedIds.size}
          onApply={handleBulkApply}
          onClear={() => setSelectedIds(new Set())}
          saving={bulkSaving}
          error={bulkError}
          eligibleForReEnrich={eligibleForReEnrich}
          onReEnrich={handleBulkReEnrich}
          reEnriching={bulkReEnriching}
          reEnrichError={bulkReEnrichError}
        />
      )}

      {/* Histogram */}
      {histData && histData.buckets.length > 0 && (
        <div className="mb-4 bg-white rounded-md border border-gray-200 shadow-sm">
          <div ref={histChartRef} style={{ width: "100%", height: 160 }} />
        </div>
      )}

      {/* Table */}
      <div className="overflow-x-auto rounded-md border border-gray-200 bg-white shadow-sm">
        <table className="min-w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              <th className="px-4 py-3 w-10">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  checked={allSelected}
                  onChange={() => {
                    if (allSelected) {
                      setSelectedIds(new Set());
                    } else {
                      setSelectedIds(new Set(allRows.map((r) => r.id)));
                    }
                  }}
                  className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                />
              </th>
              {COLUMNS.map(({ label, key, rightAlign, hiddenClass }) => (
                <th
                  key={key}
                  className={`px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider ${rightAlign ? "text-right" : "text-left"} ${hiddenClass ?? ""}`}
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
              <th className="px-4 py-3 w-10" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {loading ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-gray-400">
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
                <td colSpan={8} className="px-4 py-8 text-center text-sm text-gray-400">
                  {hasActiveFilters ? (
                    "No transactions match your filters."
                  ) : !hasTransactions ? (
                    <>
                      No transactions yet.{" "}
                      <Link to="/imports" className="text-indigo-600 hover:underline">
                        Import a CSV
                      </Link>{" "}
                      to get started.
                    </>
                  ) : (
                    "No transactions found."
                  )}
                </td>
              </tr>
            ) : (
              allRows.map((row) => {
                const { text, positive } = formatAmount(row.amount);
                const category = [row.category, row.subcategory].filter(Boolean).join(" / ");
                return (
                  <tr
                    key={row.id}
                    className={`cursor-pointer ${selectedIds.has(row.id) ? "bg-indigo-50" : "hover:bg-gray-50"}`}
                    onClick={() => setViewingTx(row)}
                  >
                    <td className="px-4 py-2" onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={selectedIds.has(row.id)}
                        onChange={() => {
                          setSelectedIds((prev) => {
                            const next = new Set(prev);
                            if (next.has(row.id)) next.delete(row.id);
                            else next.add(row.id);
                            return next;
                          });
                        }}
                        className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                      />
                    </td>
                    <td className="px-4 py-2 whitespace-nowrap text-gray-600">{row.date}</td>
                    <td className="px-4 py-2 text-gray-800 max-w-[10rem] truncate">
                      {row.description}
                      {row.confidence_score !== null &&
                        row.confidence_score !== undefined &&
                        row.confidence_score < 60 && (
                          <span
                            className="ml-2 inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-amber-50 text-amber-600"
                            title={`Low confidence (${row.confidence_score})`}
                          >
                            ?
                          </span>
                        )}
                      {row.suspicious_score !== null &&
                        row.suspicious_score !== undefined &&
                        row.suspicious_score >= 50 && (
                          <span
                            className="ml-2 inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-red-50 text-red-600"
                            title={row.suspicious_reason ?? `Suspicious (${row.suspicious_score})`}
                          >
                            ⚠
                          </span>
                        )}
                      {row.is_recurring && (
                        <span className="ml-2 inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-indigo-50 text-indigo-600">
                          recurring
                        </span>
                      )}
                      {row.is_pending && (
                        <span className="ml-2 inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-600">
                          pending
                        </span>
                      )}
                      {row.is_excluded && (
                        <span className="ml-2 inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-500">
                          excluded
                        </span>
                      )}
                      {row.tags && row.tags.length > 0 && (
                        <span className="ml-2 inline-flex gap-1 flex-wrap">
                          {row.tags.map((t) => (
                            <span
                              key={t}
                              className="inline-flex items-center px-1.5 py-0.5 rounded-full text-xs font-medium bg-violet-50 text-violet-700 border border-violet-200"
                            >
                              {t}
                            </span>
                          ))}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2 text-gray-600 hidden sm:table-cell">
                      {row.merchant ? (
                        <div className="flex items-center gap-1.5">
                          <MerchantLogo
                            website={row.merchant_website}
                            name={row.merchant}
                            size={16}
                          />
                          {row.merchant}
                        </div>
                      ) : (
                        <span className="text-gray-300">—</span>
                      )}
                    </td>
                    <td className="px-4 py-2 text-gray-600 hidden md:table-cell">
                      {category || <span className="text-gray-300">—</span>}
                    </td>
                    <td
                      className={`px-4 py-2 text-right font-mono whitespace-nowrap ${
                        positive ? "text-green-600" : "text-red-600"
                      }`}
                    >
                      {text}
                    </td>
                    <td className="px-4 py-2 text-gray-600 hidden md:table-cell">{row.account}</td>
                    <td className="px-4 py-2" onClick={(e) => e.stopPropagation()}>
                      <button
                        onClick={() => setEditingTx(row)}
                        className="text-gray-400 hover:text-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-500 rounded"
                        aria-label="Edit transaction"
                        title="Edit"
                      >
                        <svg
                          xmlns="http://www.w3.org/2000/svg"
                          className="h-4 w-4"
                          viewBox="0 0 20 20"
                          fill="currentColor"
                        >
                          <path d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z" />
                        </svg>
                      </button>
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
        <div className="mt-4 flex items-center justify-center gap-4">
          {totalCount !== null && (
            <span className="text-sm text-gray-500">
              Showing {allRows.length.toLocaleString()} of {totalCount.toLocaleString()}
            </span>
          )}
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
    </div>
  );
}
