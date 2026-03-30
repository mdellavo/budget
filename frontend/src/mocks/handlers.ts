import { http, HttpResponse } from "msw";

/**
 * Default MSW handlers — return minimal empty responses so component tests
 * don't fail on unhandled API calls.  Individual tests override these with
 * server.use(...) for test-specific data.
 */
export const handlers = [
  http.get("/api/transactions", () =>
    HttpResponse.json({ items: [], has_more: false, next_cursor: null, total_count: 0 })
  ),
  http.get("/api/merchants", () =>
    HttpResponse.json({ items: [], has_more: false, next_cursor: null })
  ),
  http.get("/api/accounts", () =>
    HttpResponse.json({ items: [], has_more: false, next_cursor: null })
  ),
  http.get("/api/categories", () => HttpResponse.json({ items: [] })),
  http.get("/api/imports", () =>
    HttpResponse.json({ items: [], has_more: false, next_cursor: null })
  ),
  http.get("/api/overview", () =>
    HttpResponse.json({
      transaction_count: 0,
      income: "0",
      expenses: "0",
      net: "0",
      savings_rate: null,
      income_breakdown: [],
      expense_breakdown: [],
      sankey: { income_sources: [], expense_categories: [] },
      budget_warnings: [],
    })
  ),
  http.get("/api/recurring", () => HttpResponse.json({ items: [] })),
  http.get("/api/monthly", () => HttpResponse.json({ months: [] })),
  http.get("/api/cardholders", () =>
    HttpResponse.json({ items: [], has_more: false, next_cursor: null })
  ),
  http.post("/api/cardholders", () =>
    HttpResponse.json({
      id: 1,
      name: null,
      card_number: null,
      transaction_count: 0,
      total_amount: "0.00",
    })
  ),
  http.get("/api/category-trends", () => HttpResponse.json({ items: [] })),
  http.get("/api/budgets", () => HttpResponse.json({ items: [], month: "2024-01" })),
  http.get("/api/categories/all", () => HttpResponse.json({ items: [] })),
  http.get("/api/budgets/wizard", () =>
    HttpResponse.json({ items: [], avg_monthly_income: "0", months_analyzed: 0 })
  ),
  http.post("/api/budgets/batch", () =>
    HttpResponse.json({ created: 0, skipped: 0 }, { status: 201 })
  ),
  http.patch("/api/categories/:id", () => HttpResponse.json({ id: 1, classification: null })),
  http.patch("/api/subcategories/:id", () => HttpResponse.json({ id: 1, classification: null })),
  http.get("/api/tags", () => HttpResponse.json({ items: [] })),
  http.get("/api/transactions/duplicates", () => HttpResponse.json({ groups: [] })),
  http.get("/api/yearly", () => HttpResponse.json({ years: [] })),
  http.get("/api/yearly/:year", () =>
    HttpResponse.json({
      year: "2024",
      summary: { transaction_count: 0, income: "0", expenses: "0", net: "0", savings_rate: null },
      category_breakdown: [],
    })
  ),
  http.get("/api/monthly/:month/summary", () => HttpResponse.json(null, { status: 502 })),
  http.get("/api/yearly/:year/summary", () => HttpResponse.json(null, { status: 502 })),
  http.get("/api/overview/summary", () => HttpResponse.json(null, { status: 502 })),
  http.get("/api/budgets/:month/summary", () => HttpResponse.json(null, { status: 502 })),
  http.get("/api/categories/summary", () => HttpResponse.json(null, { status: 502 })),
  http.get("/api/recurring/summary", () => HttpResponse.json(null, { status: 502 })),
  http.get("/api/category-trends/summary", () => HttpResponse.json(null, { status: 502 })),
  http.get("/api/forecast/summary", () => HttpResponse.json(null, { status: 502 })),
  http.post("/api/transfers/rematch", () => HttpResponse.json({ pairs_linked: 0 })),
  http.get("/api/simplefin/connection", () =>
    HttpResponse.json({
      connected: false,
      sync_interval_hours: 12,
      auto_sync_enabled: true,
      scheduled_job_id: null,
      next_run_at: null,
    })
  ),
  http.post("/api/simplefin/connect", () => HttpResponse.json({ connected: true })),
  http.delete("/api/simplefin/connection", () => new HttpResponse(null, { status: 204 })),
  http.patch("/api/simplefin/connection", () =>
    HttpResponse.json({
      sync_interval_hours: 12,
      auto_sync_enabled: true,
      scheduled_job_id: "abc-123",
      next_run_at: new Date(Date.now() + 12 * 3600 * 1000).toISOString(),
    })
  ),
  http.post("/api/simplefin/sync", () => HttpResponse.json({ sync_id: 1, status: "processing" })),
  http.get("/api/simplefin/sync/:id/progress", () =>
    HttpResponse.json({
      sync_id: 1,
      row_count: 0,
      enriched_rows: 0,
      skipped_duplicates: 0,
      status: "complete",
      complete: true,
    })
  ),
  http.get("/api/simplefin/syncs", () => HttpResponse.json({ items: [] })),
  http.get("/api/simplefin/accounts", () => HttpResponse.json({ accounts: [] })),
  http.get("/api/debug/enrichment-batches", () =>
    HttpResponse.json({
      imports: [],
      simplefin_syncs: [],
      total_input_tokens: 0,
      total_output_tokens: 0,
    })
  ),
  http.get("/api/debug/ai-summaries", () =>
    HttpResponse.json({
      by_type: [],
      total_input_tokens: 0,
      total_output_tokens: 0,
      total_count: 0,
    })
  ),
  http.get("/api/alerts", () =>
    HttpResponse.json({ items: [], has_more: false, next_cursor: null })
  ),
  http.get("/api/forecast", () =>
    HttpResponse.json({
      current_month: {
        month: "2024-03",
        days_elapsed: 15,
        days_in_month: 31,
        categories: [],
        total_projected: "0.00",
      },
      cash_flow: [],
    })
  ),
  http.post("/api/alerts/:alertId/dismiss", () => HttpResponse.json({ ok: true })),
  http.post("/api/simplefin/re-enrich-all", () =>
    HttpResponse.json({ status: "processing", sync_count: 0 })
  ),
  http.get("/api/atm-report", () =>
    HttpResponse.json({
      transaction_count: 0,
      total_charged: "0",
      total_fees: "0",
      transactions: [],
    })
  ),
];
