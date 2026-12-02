import type {
  Account,
  AccountsResponse,
  AiSummaryDebugResponse,
  AlertsResponse,
  AtmReport,
  BudgetItem,
  ForecastResponse,
  BudgetsResponse,
  CardHolderItem,
  CardHoldersResponse,
  CategoriesAllResponse,
  CategoriesResponse,
  CategoryTrendsResponse,
  EnrichmentDebugResponse,
  ImportsResponse,
  ImportCsvResponse,
  ImportDetail,
  ImportProgress,
  MerchantItem,
  MerchantsResponse,
  MixedCategoryResponse,
  MonthListResponse,
  MonthlyReport,
  OverviewData,
  RecurringData,
  ReportSummary,
  SimplefinAccountsResponse,
  SimplefinConnectionStatus,
  SimplefinSyncProgress,
  SimplefinSyncsResponse,
  TagItem,
  TransactionHistogramResponse,
  TransactionItem,
  TransactionsResponse,
  UpdateAccountPayload,
  WizardResponse,
  YearListResponse,
  YearlyReport,
} from "../types";

const BASE = "/api";

export class ApiResponseError extends Error {
  constructor(
    public status: number,
    public detail: string
  ) {
    super(`API ${status}: ${detail}`);
    this.name = "ApiResponseError";
  }
}

function getToken(): string | null {
  return localStorage.getItem("auth_token");
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function handle401(): void {
  localStorage.removeItem("auth_token");
  localStorage.removeItem("auth_user");
  window.location.href = "/login";
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (res.status === 401) {
    handle401();
    throw new ApiResponseError(401, "Unauthorized");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {} // eslint-disable-line no-empty
    throw new ApiResponseError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: { id: number; email: string; name: string };
}

export async function googleAuth(credential: string): Promise<LoginResponse> {
  const res = await fetch(`${BASE}/auth/google`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ credential }),
  });
  if (!res.ok) throw new Error("Google authentication failed");
  return res.json() as Promise<LoginResponse>;
}

export async function loginUser(email: string, password: string): Promise<LoginResponse> {
  const form = new URLSearchParams();
  form.set("username", email);
  form.set("password", password);
  const res = await fetch(`${BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: form.toString(),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {} // eslint-disable-line no-empty
    throw new ApiResponseError(res.status, detail);
  }
  return res.json() as Promise<LoginResponse>;
}

export interface TransactionFilters {
  date_from?: string;
  date_to?: string;
  merchant?: string;
  description?: string;
  amount_min?: string;
  amount_max?: string;
  category?: string;
  subcategory?: string;
  account?: string[];
  import_id?: number;
  simplefin_sync_id?: number;
  is_recurring?: boolean;
  is_refund?: boolean;
  is_international?: boolean;
  payment_channel?: string;
  uncategorized?: boolean;
  cardholder?: string;
  tag?: string;
  low_confidence?: boolean;
  suspicious?: boolean;
  pending?: boolean;
  after?: number;
  limit?: number;
  sort_by?: "date" | "amount" | "description" | "merchant" | "category" | "account";
  sort_dir?: "asc" | "desc";
}

function serializeTransactionFilters(filters: TransactionFilters): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(filters)) {
    if (val === undefined || val === "") continue;
    if (Array.isArray(val)) {
      for (const item of val) params.append(key, String(item));
    } else {
      params.set(key, String(val));
    }
  }
  return params;
}

export async function listTransactions(
  filters: TransactionFilters = {}
): Promise<TransactionsResponse> {
  const params = serializeTransactionFilters(filters);
  const qs = params.toString();
  return handleResponse<TransactionsResponse>(
    await fetch(`${BASE}/transactions${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export async function getTransactionHistogram(
  filters: TransactionFilters = {}
): Promise<TransactionHistogramResponse> {
  const params = serializeTransactionFilters(filters);
  const qs = params.toString();
  return handleResponse<TransactionHistogramResponse>(
    await fetch(`${BASE}/transactions/histogram${qs ? `?${qs}` : ""}`, {
      headers: authHeaders(),
    })
  );
}

export interface MerchantFilters {
  name?: string;
  location?: string;
  after?: number;
  limit?: number;
  sort_by?: "name" | "transaction_count" | "total_amount";
  sort_dir?: "asc" | "desc";
}

export async function getMerchant(id: number): Promise<MerchantItem> {
  return handleResponse<MerchantItem>(
    await fetch(`${BASE}/merchants/${id}`, { headers: authHeaders() })
  );
}

export interface MerchantUpdateBody {
  name: string;
  location: string | null;
  website: string | null;
  not_suspicious?: boolean;
}

export async function updateMerchant(id: number, body: MerchantUpdateBody): Promise<MerchantItem> {
  return handleResponse<MerchantItem>(
    await fetch(`${BASE}/merchants/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
}

export async function deleteMerchant(id: number): Promise<void> {
  await handleResponse<void>(
    await fetch(`${BASE}/merchants/${id}`, {
      method: "DELETE",
      headers: authHeaders(),
    })
  );
}

export async function enrichMerchantPlaces(id: number): Promise<{ status: string }> {
  return handleResponse<{ status: string }>(
    await fetch(`${BASE}/merchants/${id}/enrich-places`, {
      method: "POST",
      headers: authHeaders(),
    })
  );
}

export async function listMerchants(filters: MerchantFilters = {}): Promise<MerchantsResponse> {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(filters)) {
    if (val !== undefined && val !== "") params.set(key, String(val));
  }
  const qs = params.toString();
  return handleResponse<MerchantsResponse>(
    await fetch(`${BASE}/merchants${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export interface CategoryFilters {
  date_from?: string;
  date_to?: string;
  category?: string;
  subcategory?: string;
  sort_by?: "category" | "subcategory" | "transaction_count" | "total_amount";
  sort_dir?: "asc" | "desc";
}

export async function listCategories(filters: CategoryFilters = {}): Promise<CategoriesResponse> {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(filters)) {
    if (val !== undefined && val !== "") params.set(key, String(val));
  }
  const qs = params.toString();
  return handleResponse<CategoriesResponse>(
    await fetch(`${BASE}/categories${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export interface AccountFilters {
  name?: string;
  institution?: string;
  account_type?: string;
  after?: number;
  limit?: number;
  sort_by?:
    | "name"
    | "institution"
    | "account_type"
    | "created_at"
    | "transaction_count"
    | "total_amount";
  sort_dir?: "asc" | "desc";
}

export async function listAccounts(filters: AccountFilters = {}): Promise<AccountsResponse> {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(filters)) {
    if (val !== undefined && val !== "") params.set(key, String(val));
  }
  const qs = params.toString();
  return handleResponse<AccountsResponse>(
    await fetch(`${BASE}/accounts${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export async function updateAccount(id: number, payload: UpdateAccountPayload): Promise<Account> {
  return handleResponse<Account>(
    await fetch(`${BASE}/accounts/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(payload),
    })
  );
}

export async function deleteAccount(id: number): Promise<void> {
  const res = await fetch(`${BASE}/accounts/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (res.status === 401) {
    handle401();
    throw new ApiResponseError(401, "Unauthorized");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {} // eslint-disable-line no-empty
    throw new ApiResponseError(res.status, detail);
  }
}

export interface ImportFilters {
  filename?: string;
  account?: string;
  after?: number;
  limit?: number;
  sort_by?: "filename" | "account" | "imported_at" | "row_count" | "transaction_count";
  sort_dir?: "asc" | "desc";
}

export async function listImports(filters: ImportFilters = {}): Promise<ImportsResponse> {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(filters)) {
    if (val !== undefined && val !== "") params.set(key, String(val));
  }
  const qs = params.toString();
  return handleResponse<ImportsResponse>(
    await fetch(`${BASE}/imports${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export interface OverviewFilters {
  date_from?: string;
  date_to?: string;
}

export async function getOverview(filters: OverviewFilters = {}): Promise<OverviewData> {
  const params = new URLSearchParams();
  if (filters.date_from) params.set("date_from", filters.date_from);
  if (filters.date_to) params.set("date_to", filters.date_to);
  const qs = params.toString();
  return handleResponse<OverviewData>(
    await fetch(`${BASE}/overview${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export interface RecurringFilters {
  date_from?: string;
  date_to?: string;
}

export async function getRecurring(filters: RecurringFilters = {}): Promise<RecurringData> {
  const params = new URLSearchParams();
  if (filters.date_from) params.set("date_from", filters.date_from);
  if (filters.date_to) params.set("date_to", filters.date_to);
  const qs = params.toString();
  return handleResponse<RecurringData>(
    await fetch(`${BASE}/recurring${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export async function listMonths(): Promise<MonthListResponse> {
  return handleResponse<MonthListResponse>(
    await fetch(`${BASE}/monthly`, { headers: authHeaders() })
  );
}

export async function getMonthlyReport(month: string): Promise<MonthlyReport> {
  return handleResponse<MonthlyReport>(
    await fetch(`${BASE}/monthly/${month}`, { headers: authHeaders() })
  );
}

export async function listYears(): Promise<YearListResponse> {
  return handleResponse<YearListResponse>(
    await fetch(`${BASE}/yearly`, { headers: authHeaders() })
  );
}

export async function getYearlyReport(year: string): Promise<YearlyReport> {
  return handleResponse<YearlyReport>(
    await fetch(`${BASE}/yearly/${year}`, { headers: authHeaders() })
  );
}

export async function getMonthlyReportSummary(
  month: string,
  force = false
): Promise<ReportSummary> {
  const url = force
    ? `${BASE}/monthly/${month}/summary?force=true`
    : `${BASE}/monthly/${month}/summary`;
  return handleResponse<ReportSummary>(await fetch(url, { headers: authHeaders() }));
}

export async function getYearlyReportSummary(year: string, force = false): Promise<ReportSummary> {
  const url = force
    ? `${BASE}/yearly/${year}/summary?force=true`
    : `${BASE}/yearly/${year}/summary`;
  return handleResponse<ReportSummary>(await fetch(url, { headers: authHeaders() }));
}

export async function getOverviewSummary(
  params: { date_from?: string; date_to?: string } = {},
  force = false
): Promise<ReportSummary> {
  const qs = new URLSearchParams();
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  if (force) qs.set("force", "true");
  const q = qs.toString();
  return handleResponse<ReportSummary>(
    await fetch(`${BASE}/overview/summary${q ? `?${q}` : ""}`, { headers: authHeaders() })
  );
}

export async function getAtmReport(period: "all" | "ytd" | "mtd" = "mtd"): Promise<AtmReport> {
  return handleResponse<AtmReport>(
    await fetch(`${BASE}/atm-report?period=${period}`, {
      headers: authHeaders(),
    })
  );
}

export async function getBudgetSummary(month: string, force = false): Promise<ReportSummary> {
  const url = force
    ? `${BASE}/budgets/${month}/summary?force=true`
    : `${BASE}/budgets/${month}/summary`;
  return handleResponse<ReportSummary>(await fetch(url, { headers: authHeaders() }));
}

export async function getForecastSummary(force = false): Promise<ReportSummary> {
  const url = force ? `${BASE}/forecast/summary?force=true` : `${BASE}/forecast/summary`;
  return handleResponse<ReportSummary>(await fetch(url, { headers: authHeaders() }));
}

export async function getCategoriesSummary(
  params: { date_from?: string; date_to?: string } = {},
  force = false
): Promise<ReportSummary> {
  const qs = new URLSearchParams();
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  if (force) qs.set("force", "true");
  const q = qs.toString();
  return handleResponse<ReportSummary>(
    await fetch(`${BASE}/categories/summary${q ? `?${q}` : ""}`, { headers: authHeaders() })
  );
}

export async function getRecurringSummary(
  filters: RecurringFilters = {},
  force = false
): Promise<ReportSummary> {
  const qs = new URLSearchParams();
  if (filters.date_from) qs.set("date_from", filters.date_from);
  if (filters.date_to) qs.set("date_to", filters.date_to);
  if (force) qs.set("force", "true");
  const q = qs.toString();
  return handleResponse<ReportSummary>(
    await fetch(`${BASE}/recurring/summary${q ? `?${q}` : ""}`, { headers: authHeaders() })
  );
}

export async function getTrendSummary(
  params: { date_from?: string; date_to?: string } = {},
  force = false
): Promise<ReportSummary> {
  const qs = new URLSearchParams();
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  if (force) qs.set("force", "true");
  const q = qs.toString();
  return handleResponse<ReportSummary>(
    await fetch(`${BASE}/category-trends/summary${q ? `?${q}` : ""}`, { headers: authHeaders() })
  );
}

export async function getImportDetails(importId: number): Promise<ImportDetail> {
  return handleResponse<ImportDetail>(
    await fetch(`${BASE}/imports/${importId}/details`, { headers: authHeaders() })
  );
}

export async function getImportProgress(importId: number): Promise<ImportProgress> {
  return handleResponse<ImportProgress>(
    await fetch(`${BASE}/imports/${importId}/progress`, { headers: authHeaders() })
  );
}

export interface ParseQueryResponse {
  filters: TransactionFilters;
  explanation: string;
}

export async function parseQuery(query: string): Promise<ParseQueryResponse> {
  return handleResponse<ParseQueryResponse>(
    await fetch(`${BASE}/ai/parse-query`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ query }),
    })
  );
}

export interface CardHolderFilters {
  name?: string;
  card_number?: string;
  after?: number;
  limit?: number;
  sort_by?: "name" | "card_number" | "transaction_count" | "total_amount";
  sort_dir?: "asc" | "desc";
}

export async function listCardHolders(
  filters: CardHolderFilters = {}
): Promise<CardHoldersResponse> {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(filters)) {
    if (val !== undefined && val !== "") params.set(key, String(val));
  }
  const qs = params.toString();
  return handleResponse<CardHoldersResponse>(
    await fetch(`${BASE}/cardholders${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export interface CardHolderCreateBody {
  name?: string | null;
  card_number?: string | null;
}

export async function createCardHolder(body: CardHolderCreateBody): Promise<CardHolderItem> {
  return handleResponse<CardHolderItem>(
    await fetch(`${BASE}/cardholders`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
}

export interface CardHolderUpdateBody {
  name: string | null;
  card_number: string | null;
}

export async function updateCardHolder(
  id: number,
  body: CardHolderUpdateBody
): Promise<CardHolderItem> {
  return handleResponse<CardHolderItem>(
    await fetch(`${BASE}/cardholders/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
}

export async function deleteCardholder(id: number): Promise<void> {
  await handleResponse<void>(
    await fetch(`${BASE}/cardholders/${id}`, {
      method: "DELETE",
      headers: authHeaders(),
    })
  );
}

export interface TransactionUpdateBody {
  description: string;
  merchant_name: string | null;
  category: string | null;
  subcategory: string | null;
  notes: string | null;
  card_number?: string | null;
  tags?: string[] | null;
  is_excluded?: boolean;
  is_recurring?: boolean | null;
  is_refund?: boolean | null;
  is_international?: boolean | null;
  suspicious_override?: boolean;
  low_confidence_override?: boolean;
  linked_transaction_id?: number | null;
  clear_linked_transaction?: boolean;
}

export async function updateTransaction(
  id: number,
  body: TransactionUpdateBody
): Promise<TransactionItem> {
  return handleResponse<TransactionItem>(
    await fetch(`${BASE}/transactions/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
}

export interface MergeGroupMember {
  id: number;
  name: string;
  location: string | null;
  transaction_count: number;
}

export interface MergeGroup {
  canonical_name: string;
  canonical_location: string | null;
  members: MergeGroupMember[];
}

export interface FindDuplicatesResponse {
  groups: MergeGroup[];
}

export interface MerchantMergeBody {
  canonical_name: string;
  canonical_location: string | null;
  merchant_ids: number[];
}

export interface MergedMerchantResult {
  id: number;
  name: string;
  location: string | null;
  transaction_count: number;
}

export async function findDuplicateMerchants(): Promise<FindDuplicatesResponse> {
  return handleResponse<FindDuplicatesResponse>(
    await fetch(`${BASE}/ai/find-duplicate-merchants`, { method: "POST", headers: authHeaders() })
  );
}

export async function mergeMerchants(body: MerchantMergeBody): Promise<MergedMerchantResult> {
  return handleResponse<MergedMerchantResult>(
    await fetch(`${BASE}/merchants/merge`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
}

export interface ReEnrichResponse {
  items: TransactionItem[];
}

export async function getDuplicateTransactions(): Promise<{ groups: TransactionItem[][] }> {
  return handleResponse<{ groups: TransactionItem[][] }>(
    await fetch(`${BASE}/transactions/duplicates`, { headers: authHeaders() })
  );
}

export async function reEnrichTransactions(ids: number[]): Promise<ReEnrichResponse> {
  return handleResponse<ReEnrichResponse>(
    await fetch(`${BASE}/transactions/re-enrich`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ transaction_ids: ids }),
    })
  );
}

export async function reEnrichImport(
  importId: number
): Promise<{ status: string; csv_import_id: number }> {
  return handleResponse(
    await fetch(`${BASE}/imports/${importId}/re-enrich`, { method: "POST", headers: authHeaders() })
  );
}

export async function abortImport(
  importId: number
): Promise<{ status: string; csv_import_id: number }> {
  return handleResponse(
    await fetch(`${BASE}/imports/${importId}/abort`, { method: "POST", headers: authHeaders() })
  );
}

export async function deleteImport(importId: number): Promise<void> {
  const res = await fetch(`${BASE}/imports/${importId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (res.status === 401) {
    handle401();
    throw new ApiResponseError(401, "Unauthorized");
  }
  if (!res.ok && res.status !== 204) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {} // eslint-disable-line no-empty
    throw new ApiResponseError(res.status, detail);
  }
}

export interface CategoryTrendFilters {
  date_from?: string; // "YYYY-MM"
  date_to?: string; // "YYYY-MM"
}

export async function getCategoryTrends(
  filters: CategoryTrendFilters = {}
): Promise<CategoryTrendsResponse> {
  const params = new URLSearchParams();
  if (filters.date_from) params.set("date_from", filters.date_from);
  if (filters.date_to) params.set("date_to", filters.date_to);
  const qs = params.toString();
  return handleResponse<CategoryTrendsResponse>(
    await fetch(`${BASE}/category-trends${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export async function importCsv(
  file: File,
  accountName: string,
  accountType?: string
): Promise<ImportCsvResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("account_name", accountName);
  if (accountType) form.append("account_type", accountType);
  // Do NOT set Content-Type — fetch sets the multipart boundary automatically
  return handleResponse<ImportCsvResponse>(
    await fetch(`${BASE}/import-csv`, { method: "POST", body: form, headers: authHeaders() })
  );
}

export async function listAllCategories(): Promise<CategoriesAllResponse> {
  return handleResponse<CategoriesAllResponse>(
    await fetch(`${BASE}/categories/all`, { headers: authHeaders() })
  );
}

export async function setCategoryClassification(
  categoryId: number,
  classification: "need" | "want" | null
): Promise<void> {
  await handleResponse(
    await fetch(`${BASE}/categories/${categoryId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ classification }),
    })
  );
}

export async function setSubcategoryClassification(
  subcategoryId: number,
  classification: "need" | "want" | null
): Promise<void> {
  await handleResponse(
    await fetch(`${BASE}/subcategories/${subcategoryId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ classification }),
    })
  );
}

export async function deleteCategory(id: number): Promise<void> {
  await handleResponse<void>(
    await fetch(`${BASE}/categories/${id}`, {
      method: "DELETE",
      headers: authHeaders(),
    })
  );
}

export async function deleteSubcategory(id: number): Promise<void> {
  await handleResponse<void>(
    await fetch(`${BASE}/subcategories/${id}`, {
      method: "DELETE",
      headers: authHeaders(),
    })
  );
}

export async function listBudgets(month?: string): Promise<BudgetsResponse> {
  const qs = month ? `?month=${month}` : "";
  return handleResponse<BudgetsResponse>(
    await fetch(`${BASE}/budgets${qs}`, { headers: authHeaders() })
  );
}

export interface BudgetCreateBody {
  category_id?: number | null;
  subcategory_id?: number | null;
  amount_limit: string;
}

export async function createBudget(body: BudgetCreateBody): Promise<BudgetItem> {
  return handleResponse<BudgetItem>(
    await fetch(`${BASE}/budgets`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
}

export interface BudgetUpdateBody {
  amount_limit: string;
}

export async function updateBudget(id: number, body: BudgetUpdateBody): Promise<BudgetItem> {
  return handleResponse<BudgetItem>(
    await fetch(`${BASE}/budgets/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
}

export async function deleteBudget(id: number): Promise<void> {
  const res = await fetch(`${BASE}/budgets/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (res.status === 401) {
    handle401();
    throw new ApiResponseError(401, "Unauthorized");
  }
  if (!res.ok && res.status !== 204) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {} // eslint-disable-line no-empty
    throw new ApiResponseError(res.status, detail);
  }
}

export async function getBudgetWizard(
  months: number = 6,
  scope: "category" | "subcategory" = "category"
): Promise<WizardResponse> {
  return handleResponse<WizardResponse>(
    await fetch(`${BASE}/budgets/wizard?months=${months}&scope=${scope}`, {
      headers: authHeaders(),
    })
  );
}

export interface BatchBudgetItem {
  category_id?: number | null;
  subcategory_id?: number | null;
  amount_limit: string;
}

export interface BatchBudgetResponse {
  created: number;
  skipped: number;
}

export async function createBudgetsBatch(items: BatchBudgetItem[]): Promise<BatchBudgetResponse> {
  return handleResponse<BatchBudgetResponse>(
    await fetch(`${BASE}/budgets/batch`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ items }),
    })
  );
}

export interface TagFilters {
  name?: string;
  sort_by?: "name" | "transaction_count" | "total_amount";
  sort_dir?: "asc" | "desc";
}

export async function listTags(filters: TagFilters = {}): Promise<{ items: TagItem[] }> {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(filters)) {
    if (val !== undefined && val !== "") params.set(key, String(val));
  }
  const qs = params.toString();
  return handleResponse<{ items: TagItem[] }>(
    await fetch(`${BASE}/tags${qs ? `?${qs}` : ""}`, { headers: authHeaders() })
  );
}

export async function fetchTags(): Promise<{ items: string[] }> {
  const res = await handleResponse<{ items: TagItem[] }>(
    await fetch(`${BASE}/tags`, { headers: authHeaders() })
  );
  return { items: res.items.map((t) => t.name) };
}

export async function renameTag(name: string, newName: string): Promise<{ name: string }> {
  return handleResponse<{ name: string }>(
    await fetch(`${BASE}/tags/${encodeURIComponent(name)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ new_name: newName }),
    })
  );
}

export async function deleteTag(name: string): Promise<void> {
  await handleResponse<void>(
    await fetch(`${BASE}/tags/${encodeURIComponent(name)}`, {
      method: "DELETE",
      headers: authHeaders(),
    })
  );
}

export async function rematchTransfers(): Promise<{ pairs_linked: number }> {
  return handleResponse<{ pairs_linked: number }>(
    await fetch(`${BASE}/transfers/rematch`, { method: "POST", headers: authHeaders() })
  );
}

export async function getEnrichmentDebug(): Promise<EnrichmentDebugResponse> {
  return handleResponse<EnrichmentDebugResponse>(
    await fetch(`${BASE}/debug/enrichment-batches`, { headers: authHeaders() })
  );
}

export async function getAiSummaryDebug(): Promise<AiSummaryDebugResponse> {
  return handleResponse<AiSummaryDebugResponse>(
    await fetch(`${BASE}/debug/ai-summaries`, { headers: authHeaders() })
  );
}

export async function getMixedCategoryMerchants(): Promise<MixedCategoryResponse> {
  return handleResponse<MixedCategoryResponse>(
    await fetch(`${BASE}/merchants/mixed-categories`, { headers: authHeaders() })
  );
}

export async function getSimplefinConnection(): Promise<SimplefinConnectionStatus> {
  return handleResponse<SimplefinConnectionStatus>(
    await fetch(`${BASE}/simplefin/connection`, { headers: authHeaders() })
  );
}

export async function connectSimplefin(setup_token: string): Promise<{ connected: boolean }> {
  return handleResponse<{ connected: boolean }>(
    await fetch(`${BASE}/simplefin/connect`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ setup_token }),
    })
  );
}

export async function disconnectSimplefin(): Promise<void> {
  const res = await fetch(`${BASE}/simplefin/connection`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (res.status === 401) {
    handle401();
    throw new ApiResponseError(401, "Unauthorized");
  }
  if (!res.ok && res.status !== 204) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {} // eslint-disable-line no-empty
    throw new ApiResponseError(res.status, detail);
  }
}

export async function updateSimplefinConnection(update: {
  sync_interval_hours?: number;
  auto_sync_enabled?: boolean;
}): Promise<{
  sync_interval_hours: number;
  auto_sync_enabled: boolean;
  scheduled_job_id: string | null;
  next_run_at: string | null;
}> {
  return handleResponse(
    await fetch(`${BASE}/simplefin/connection`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(update),
    })
  );
}

export async function resetSimplefinCursor(): Promise<void> {
  const res = await fetch(`${BASE}/simplefin/connection/reset-cursor`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (res.status === 401) {
    handle401();
    throw new ApiResponseError(401, "Unauthorized");
  }
  if (!res.ok && res.status !== 204) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {} // eslint-disable-line no-empty
    throw new ApiResponseError(res.status, detail);
  }
}

export async function triggerSimplefinSync(): Promise<{ sync_id: number; status: string }> {
  return handleResponse<{ sync_id: number; status: string }>(
    await fetch(`${BASE}/simplefin/sync`, {
      method: "POST",
      headers: authHeaders(),
    })
  );
}

export async function getSimplefinSyncProgress(sync_id: number): Promise<SimplefinSyncProgress> {
  return handleResponse<SimplefinSyncProgress>(
    await fetch(`${BASE}/simplefin/sync/${sync_id}/progress`, { headers: authHeaders() })
  );
}

export async function listSimplefinSyncs(): Promise<SimplefinSyncsResponse> {
  return handleResponse<SimplefinSyncsResponse>(
    await fetch(`${BASE}/simplefin/syncs`, { headers: authHeaders() })
  );
}

export async function reEnrichSimplefinSync(
  syncId: number
): Promise<{ status: string; sync_id: number }> {
  return handleResponse(
    await fetch(`${BASE}/simplefin/syncs/${syncId}/re-enrich`, {
      method: "POST",
      headers: authHeaders(),
    })
  );
}

export async function abortSimplefinSync(
  syncId: number
): Promise<{ status: string; sync_id: number }> {
  return handleResponse(
    await fetch(`${BASE}/simplefin/syncs/${syncId}/abort`, {
      method: "POST",
      headers: authHeaders(),
    })
  );
}

export async function reEnrichAllSimplefin(): Promise<{
  status: string;
  sync_count: number;
}> {
  return handleResponse(
    await fetch(`${BASE}/simplefin/re-enrich-all`, {
      method: "POST",
      headers: authHeaders(),
    })
  );
}

export async function listSimplefinAccounts(): Promise<SimplefinAccountsResponse> {
  return handleResponse<SimplefinAccountsResponse>(
    await fetch(`${BASE}/simplefin/accounts`, { headers: authHeaders() })
  );
}

export async function setSimplefinAccountSyncEnabled(
  accountId: number,
  enabled: boolean
): Promise<void> {
  await handleResponse(
    await fetch(`${BASE}/accounts/${accountId}`, {
      method: "PATCH",
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({ simplefin_sync_enabled: enabled }),
    })
  );
}

export async function listAlerts(params?: {
  alert_type?: string;
  date_from?: string;
  date_to?: string;
  limit?: number;
  after_id?: string;
}): Promise<AlertsResponse> {
  const p = new URLSearchParams();
  if (params?.alert_type) p.set("alert_type", params.alert_type);
  if (params?.date_from) p.set("date_from", params.date_from);
  if (params?.date_to) p.set("date_to", params.date_to);
  if (params?.limit) p.set("limit", String(params.limit));
  if (params?.after_id) p.set("after_id", params.after_id);
  const qs = p.toString() ? `?${p.toString()}` : "";
  return handleResponse<AlertsResponse>(
    await fetch(`${BASE}/alerts${qs}`, { headers: authHeaders() })
  );
}

export async function dismissAlert(alertId: number): Promise<void> {
  await handleResponse(
    await fetch(`${BASE}/alerts/${alertId}/dismiss`, {
      method: "POST",
      headers: authHeaders(),
    })
  );
}

export async function detectTransactionAlerts(
  transactionId: number
): Promise<{ alerts: { id: number; alert_type: string; detail: string }[] }> {
  return handleResponse(
    await fetch(`${BASE}/transactions/${transactionId}/detect-alerts`, {
      method: "POST",
      headers: authHeaders(),
    })
  );
}

export async function getForecast(): Promise<ForecastResponse> {
  return handleResponse<ForecastResponse>(
    await fetch(`${BASE}/forecast`, { headers: authHeaders() })
  );
}
