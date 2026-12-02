export interface Account {
  id: number;
  name: string;
  institution: string | null;
  account_type: string | null;
  created_at: string;
}

export interface Transaction {
  id: number;
  account_id: number;
  csv_import_id: number | null;
  date: string;
  description: string;
  amount: string;
  merchant_id: number | null;
  subcategory_id: number | null;
  notes: string | null;
  created_at: string;
}

export interface TransactionItem {
  id: number;
  date: string;
  description: string;
  amount: string;
  account_id: number;
  account: string;
  merchant_id?: number | null;
  merchant: string | null;
  merchant_location: string | null;
  merchant_website: string | null;
  category: string | null;
  subcategory: string | null;
  notes: string | null;
  is_recurring: boolean;
  is_excluded: boolean;
  is_refund: boolean;
  is_international: boolean;
  payment_channel:
    | "purchase"
    | "refund"
    | "fee"
    | "interest"
    | "p2p"
    | "atm"
    | "transfer"
    | "payroll"
    | null;
  raw_description: string | null;
  cardholder_name: string | null;
  card_number: string | null;
  tags: string[];
  linked_transaction_id: number | null;
  confidence_score: number | null;
  suspicious_score: number | null;
  suspicious_reason: string | null;
  suspicious_override?: boolean;
  low_confidence_override?: boolean;
  is_pending: boolean;
  simplefin_raw_json: string | null;
  alerts?: TransactionAlertItem[];
}

export interface TransactionsResponse {
  items: TransactionItem[];
  has_more: boolean;
  next_cursor: number | null;
  total_count: number;
  total_amount: string;
}

export interface ColumnMapping {
  description: number | null;
  date: number | null;
  amount: number | null;
}

export interface CardHolderItem {
  id: number;
  name: string | null;
  card_number: string | null;
  transaction_count: number;
  total_amount: string;
}

export interface CardHoldersResponse {
  items: CardHolderItem[];
  has_more: boolean;
  next_cursor: number | null;
}

export interface MerchantItem {
  id: number;
  name: string;
  location: string | null;
  website: string | null;
  not_suspicious: boolean;
  transaction_count: number;
  total_amount: string;
  place_id: string | null;
  formatted_address: string | null;
  phone: string | null;
  google_types: string | null;
  place_fetched_at: string | null;
}

export interface MerchantsResponse {
  items: MerchantItem[];
  has_more: boolean;
  next_cursor: number | null;
}

export interface AccountItem {
  id: number;
  name: string;
  institution: string | null;
  account_type: string | null;
  created_at: string;
  transaction_count: number;
  total_amount: string;
  simplefin_raw_json: string | null;
}

export interface AccountsResponse {
  items: AccountItem[];
  has_more: boolean;
  next_cursor: number | null;
}

export interface UpdateAccountPayload {
  name?: string;
  institution?: string | null;
  account_type?: string | null;
}

export type CategoryClassification = "need" | "want" | null;

export interface CategoryItem {
  category: string;
  subcategory: string;
  transaction_count: number;
  total_amount: string;
  category_id: number | null;
  classification: CategoryClassification;
  subcategory_id: number | null;
  subcategory_classification: CategoryClassification;
}

export interface CategoriesResponse {
  items: CategoryItem[];
}

export interface ImportItem {
  id: number;
  filename: string;
  account: string | null;
  imported_at: string;
  row_count: number;
  enriched_rows: number;
  skipped_duplicates: number;
  transaction_count: number;
  status: "in-progress" | "complete" | "aborted";
}

export interface ImportsResponse {
  items: ImportItem[];
  has_more: boolean;
  next_cursor: number | null;
}

export interface ImportDetail {
  id: number;
  filename: string;
  imported_at: string;
  status: string;
  row_count: number;
  enriched_rows: number;
  skipped_duplicates: number;
  account_name: string | null;
  transaction_count: number;
  total_amount: string;
  min_date: string | null;
  max_date: string | null;
  by_month: { month: string; count: number }[];
  low_confidence_count: number;
  suspicious_count: number;
}

export interface ImportCsvResponse {
  csv_import_id: number;
  filename: string;
  rows_imported: number;
  columns: string[];
  column_mapping: ColumnMapping;
  status: "processing";
}

export interface ImportProgress {
  csv_import_id: number;
  row_count: number;
  enriched_rows: number;
  skipped_duplicates: number;
  complete: boolean;
  aborted: boolean;
}

export interface RecurringItem {
  merchant: string;
  merchant_id: number | null;
  website: string | null;
  category: string | null;
  subcategory: string | null;
  amount: string; // median absolute value, positive
  frequency: "weekly" | "biweekly" | "monthly" | "quarterly" | "annual";
  occurrences: number;
  last_charge: string; // ISO date
  next_estimated: string; // ISO date
  monthly_cost: string; // monthly equivalent, positive
}

export interface RecurringData {
  items: RecurringItem[];
}

export interface MonthListResponse {
  months: string[];
}

export interface SubcategoryBreakdown {
  subcategory: string;
  total: string;
  pct_change: number | null;
}

export interface CategoryBreakdown {
  category: string;
  total: string;
  pct_change: number | null;
  subcategories: SubcategoryBreakdown[];
}

export interface MonthlyReport {
  month: string;
  summary: {
    transaction_count: number;
    income: string;
    expenses: string;
    net: string;
    savings_rate: number | null;
    income_pct_change: number | null;
    expenses_pct_change: number | null;
    net_pct_change: number | null;
  };
  category_breakdown: CategoryBreakdown[];
}

export interface YearListResponse {
  years: string[];
}

export interface YearlyReport {
  year: string;
  summary: {
    transaction_count: number;
    income: string;
    expenses: string;
    net: string;
    savings_rate: number | null;
    income_pct_change: number | null;
    expenses_pct_change: number | null;
    net_pct_change: number | null;
  };
  category_breakdown: CategoryBreakdown[];
}

export interface ReportSummary {
  narrative: string;
  insights: string[];
  recommendations: string[];
}

export interface SankeyNode {
  name: string;
  amount: string; // numeric string, may be negative for expense_categories
}

export interface CategoryTrendItem {
  month: string; // "YYYY-MM"
  category: string;
  total: string; // negative Decimal string (expenses)
}

export interface CategoryTrendsResponse {
  items: CategoryTrendItem[];
}

export interface BudgetItem {
  id: number;
  name: string;
  scope: "category" | "subcategory";
  category_id: number | null;
  subcategory_id: number | null;
  amount_limit: string;
  spent: string;
  forecast: string | null;
  pct: number;
  forecast_pct: number | null;
  severity: "approaching" | "over" | null;
}

export interface BudgetsResponse {
  items: BudgetItem[];
  month: string;
}

export interface CategoryOption {
  category_id: number;
  category_name: string;
  subcategory_id: number;
  subcategory_name: string;
  classification: CategoryClassification;
  subcategory_classification: CategoryClassification;
}

export interface CategoriesAllResponse {
  items: CategoryOption[];
}

export interface WizardSuggestion {
  id: number;
  name: string;
  scope: "category" | "subcategory";
  avg_monthly: string;
  pct_of_income: number | null;
  already_budgeted: boolean;
}

export interface WizardResponse {
  items: WizardSuggestion[];
  avg_monthly_income: string;
  months_analyzed: number;
}

export interface TagItem {
  name: string;
  transaction_count: number;
  total_amount: string;
}

export interface BatchItem {
  id: number;
  batch_num: number;
  row_count: number;
  input_tokens: number;
  output_tokens: number;
  status: "success" | "failed";
  started_at: string;
  completed_at: string | null;
}

export interface ImportBatchSummary {
  id: number;
  filename: string;
  imported_at: string;
  row_count: number;
  status: string;
  batch_count: number;
  total_input_tokens: number;
  total_output_tokens: number;
  batches: BatchItem[];
}

export interface SimplefinSyncBatchSummary {
  id: number;
  synced_at: string;
  status: string;
  row_count: number;
  batch_count: number;
  total_input_tokens: number;
  total_output_tokens: number;
  batches: BatchItem[];
}

export interface EnrichmentDebugResponse {
  imports: ImportBatchSummary[];
  simplefin_syncs: SimplefinSyncBatchSummary[];
  total_input_tokens: number;
  total_output_tokens: number;
}

export interface AiSummaryTypeStats {
  period_type: string;
  count: number;
  total_input_tokens: number;
  total_output_tokens: number;
  avg_input_tokens: number;
  avg_output_tokens: number;
}

export interface AiSummaryDebugResponse {
  by_type: AiSummaryTypeStats[];
  total_input_tokens: number;
  total_output_tokens: number;
  total_count: number;
}

export interface MixedCategoryTransaction {
  id: number;
  date: string;
  description: string;
  amount: string;
  category: string | null;
  subcategory: string | null;
  account: string;
}

export interface MixedCategoryMerchant {
  merchant_id: number;
  merchant_name: string;
  categories: string[];
  transactions: MixedCategoryTransaction[];
}

export interface MixedCategoryResponse {
  groups: MixedCategoryMerchant[];
}

export interface TransactionHistogramResponse {
  granularity: "day" | "month";
  buckets: { date: string; count: number }[];
}

export interface SimplefinConnectionStatus {
  connected: boolean;
  created_at?: string;
  last_synced_at?: string | null;
  sync_interval_hours?: number;
  auto_sync_enabled?: boolean;
  scheduled_job_id?: string | null;
  next_run_at?: string | null;
}

export interface SimplefinSyncItem {
  id: number;
  synced_at: string;
  row_count: number;
  enriched_rows: number;
  skipped_duplicates: number;
  status: "in-progress" | "complete" | "failed" | "aborted";
  error_message: string | null;
}

export interface SimplefinSyncsResponse {
  items: SimplefinSyncItem[];
}

export interface SimplefinSyncProgress {
  sync_id: number;
  row_count: number;
  enriched_rows: number;
  skipped_duplicates: number;
  status: "in-progress" | "complete" | "failed" | "aborted";
  error_message: string | null;
  complete: boolean;
  aborted: boolean;
}

export interface SimplefinAccount {
  sfin_id: string;
  name: string;
  balance: string | null;
  local_account_id: number;
  local_account_name: string;
  sync_enabled: boolean;
}

export interface SimplefinAccountsResponse {
  accounts: SimplefinAccount[];
}

export type AlertType =
  | "suspicious"
  | "unusual_amount"
  | "new_merchant"
  | "bill_increase"
  | "possible_duplicate";

export interface TransactionAlertItem {
  id: number;
  alert_type: AlertType;
  detail: string;
}

export interface AlertItem {
  id: string; // "s-{tx_id}" or "a-{alert_id}"
  alert_type: AlertType;
  detail: string;
  dismissed: boolean;
  transaction: TransactionItem;
}

export interface AlertsResponse {
  items: AlertItem[];
  has_more: boolean;
  next_cursor: string | null;
}

export interface FixedItem {
  label: string;
  monthly_cost: string;
}

export interface FixedCategory {
  category: string;
  projected: string;
  budget: string | null;
  over_budget: boolean;
  items: FixedItem[];
}

export interface VariableCategory {
  category: string;
  spent: string;
  projected: string;
  budget: string | null;
  over_budget: boolean;
}

export interface ForecastLineItem {
  label: string;
  amount: string;
  is_recurring: boolean;
}

export interface CashFlowMonth {
  month: string;
  projected_income: string;
  projected_expenses: string;
  projected_net: string;
  cumulative_net: string;
  income_items: ForecastLineItem[];
  expense_items: ForecastLineItem[];
}

export interface ForecastResponse {
  current_month: {
    month: string;
    days_elapsed: number;
    days_in_month: number;
    fixed_categories: FixedCategory[];
    variable_categories: VariableCategory[];
    total_projected: string;
  };
  cash_flow: CashFlowMonth[];
}

export interface OverviewData {
  transaction_count: number;
  income: string;
  expenses: string;
  net: string;
  savings_rate: number | null;
  income_breakdown: SankeyNode[];
  expense_breakdown: SankeyNode[];
  sankey: {
    income_sources: SankeyNode[];
    expense_categories: SankeyNode[];
  };
  budget_warnings: BudgetItem[];
}

export interface AtmTransaction {
  id: number;
  date: string;
  description: string;
  amount: string; // total (negative, e.g. "-23.50")
  withdrawal: string; // withdrawal portion (negative, e.g. "-20.00")
  fee: string; // fee portion (positive, e.g. "3.50")
}

export interface AtmReport {
  transaction_count: number;
  total_charged: string; // sum of abs(amount) for all fee transactions
  total_fees: string; // sum of fee portions only
  transactions: AtmTransaction[];
}
