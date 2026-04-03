import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import AlertsPage from "./AlertsPage";
import type { AlertItem, TransactionItem } from "../types";

function makeTx(overrides: Partial<TransactionItem> = {}): TransactionItem {
  return {
    id: 1,
    date: "2024-03-01",
    description: "Sketchy ATM",
    amount: "-500.00",
    account_id: 1,
    account: "Checking",
    merchant_id: null,
    merchant: null,
    merchant_website: null,
    merchant_location: null,
    category: "Cash",
    subcategory: null,
    notes: null,
    is_recurring: false,
    is_excluded: false,
    is_refund: false,
    is_international: false,
    payment_channel: "atm",
    raw_description: null,
    cardholder_name: null,
    card_number: null,
    tags: [],
    linked_transaction_id: null,
    confidence_score: null,
    suspicious_score: 72,
    suspicious_reason: "Large ATM withdrawal at an unfamiliar location.",
    suspicious_override: false,
    is_pending: false,
    simplefin_raw_json: null,
    alerts: [],
    ...overrides,
  };
}

function makeAlert(overrides: Partial<AlertItem> = {}): AlertItem {
  return {
    id: "s-1",
    alert_type: "suspicious",
    detail: "Large ATM withdrawal at an unfamiliar location.",
    dismissed: false,
    transaction: makeTx(),
    ...overrides,
  };
}

function alertsResponse(items: AlertItem[], hasMore = false) {
  return HttpResponse.json({
    items,
    has_more: hasMore,
    next_cursor: hasMore ? "2024-03-01:1" : null,
  });
}

function renderPage(url = "/alerts") {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <AlertsPage />
    </MemoryRouter>
  );
}

describe("AlertsPage", () => {
  beforeEach(() => {
    (globalThis as unknown as Record<string, unknown>).Plotly = { react: vi.fn() };
  });

  it("shows loading initially", () => {
    server.use(http.get("/api/alerts", () => new Promise(() => {})));
    renderPage();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("shows empty state when no alerts returned", async () => {
    renderPage();
    await screen.findByText(/No alerts found/);
  });

  it("renders suspicious alert with score and detail", async () => {
    const alert = makeAlert({
      id: "s-1",
      alert_type: "suspicious",
      detail: "Unusual ATM activity.",
      transaction: makeTx({ id: 1, description: "Sketchy ATM", suspicious_score: 90 }),
    });
    server.use(http.get("/api/alerts", () => alertsResponse([alert])));
    renderPage();
    await screen.findByText("Sketchy ATM");
    expect(screen.getByText(/Suspicious · 90\/100/)).toBeInTheDocument();
    expect(screen.getByText("Unusual ATM activity.")).toBeInTheDocument();
  });

  it("renders anomaly alert with type badge and detail", async () => {
    const alert = makeAlert({
      id: "a-5",
      alert_type: "unusual_amount",
      detail: "Median charge at Starbucks is $5.40; this charge is $54.00",
      transaction: makeTx({ id: 2, description: "Starbucks", suspicious_score: null }),
    });
    server.use(http.get("/api/alerts", () => alertsResponse([alert])));
    renderPage();
    await screen.findByText("Starbucks");
    // "Unusual Amount" appears in both the filter chip and the alert badge
    expect(screen.getAllByText("Unusual Amount").length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getByText("Median charge at Starbucks is $5.40; this charge is $54.00")
    ).toBeInTheDocument();
  });

  it("shows Dismiss button for each alert", async () => {
    const alerts = [
      makeAlert({ id: "s-1", alert_type: "suspicious" }),
      makeAlert({
        id: "a-2",
        alert_type: "new_merchant",
        detail: "First transaction at this merchant.",
        transaction: makeTx({ id: 2, description: "New Store", suspicious_score: null }),
      }),
    ];
    server.use(http.get("/api/alerts", () => alertsResponse(alerts)));
    renderPage();
    await screen.findByText("Sketchy ATM");
    const dismissBtns = screen.getAllByRole("button", { name: /dismiss/i });
    expect(dismissBtns).toHaveLength(2);
  });

  it("shows Never flag button only for suspicious alerts with merchant_id", async () => {
    const alerts = [
      makeAlert({
        id: "s-1",
        alert_type: "suspicious",
        transaction: makeTx({ id: 1, description: "Tx A", merchant_id: 5, merchant: "ACME" }),
      }),
      makeAlert({
        id: "a-2",
        alert_type: "unusual_amount",
        detail: "Unusual.",
        transaction: makeTx({
          id: 2,
          description: "Tx B",
          merchant_id: 6,
          merchant: "Other",
          suspicious_score: null,
        }),
      }),
    ];
    server.use(http.get("/api/alerts", () => alertsResponse(alerts)));
    renderPage();
    await screen.findByText("Tx A");
    expect(screen.getByRole("button", { name: /never flag acme/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /never flag other/i })).not.toBeInTheDocument();
  });

  it("dismissing suspicious alert calls updateTransaction and removes row", async () => {
    const user = userEvent.setup();
    const tx = makeTx({ id: 7, description: "Odd Purchase" });
    const alert = makeAlert({ id: "s-7", alert_type: "suspicious", transaction: tx });
    server.use(
      http.get("/api/alerts", () => alertsResponse([alert])),
      http.patch("/api/transactions/7", async ({ request }) => {
        const body = await request.json();
        return HttpResponse.json({ ...tx, ...(body as object) });
      })
    );
    renderPage();
    await screen.findByText("Odd Purchase");
    await user.click(screen.getByRole("button", { name: /dismiss/i }));
    await waitFor(() => expect(screen.queryByText("Odd Purchase")).not.toBeInTheDocument());
  });

  it("dismissing anomaly alert calls POST /alerts/{id}/dismiss and removes row", async () => {
    const user = userEvent.setup();
    const dismissSpy = vi.fn();
    const alert = makeAlert({
      id: "a-42",
      alert_type: "unusual_amount",
      detail: "Charge is 2x median.",
      transaction: makeTx({ id: 10, description: "Big Charge", suspicious_score: null }),
    });
    server.use(
      http.get("/api/alerts", () => alertsResponse([alert])),
      http.post("/api/alerts/:alertId/dismiss", ({ params }) => {
        dismissSpy(params.alertId);
        return HttpResponse.json({ ok: true });
      })
    );
    renderPage();
    await screen.findByText("Big Charge");
    await user.click(screen.getByRole("button", { name: /dismiss/i }));
    await waitFor(() => expect(screen.queryByText("Big Charge")).not.toBeInTheDocument());
    expect(dismissSpy).toHaveBeenCalledWith("42");
  });

  it("mark merchant safe dismisses all rows from that merchant", async () => {
    const user = userEvent.setup();
    const tx1 = makeTx({ id: 1, description: "Charge A", merchant_id: 5, merchant: "ACME" });
    const tx2 = makeTx({ id: 2, description: "Charge B", merchant_id: 5, merchant: "ACME" });
    const alerts = [
      makeAlert({ id: "s-1", alert_type: "suspicious", transaction: tx1 }),
      makeAlert({ id: "s-2", alert_type: "suspicious", transaction: tx2 }),
    ];
    server.use(
      http.get("/api/alerts", () => alertsResponse(alerts)),
      http.patch("/api/merchants/5", async ({ request }) => {
        const body = await request.json();
        return HttpResponse.json({
          id: 5,
          name: "ACME",
          not_suspicious: true,
          ...(body as object),
        });
      })
    );
    renderPage();
    await screen.findByText("Charge A");
    const safeBtns = screen.getAllByRole("button", { name: /never flag acme/i });
    await user.click(safeBtns[0]);
    await waitFor(() => {
      expect(screen.queryByText("Charge A")).not.toBeInTheDocument();
      expect(screen.queryByText("Charge B")).not.toBeInTheDocument();
    });
  });

  it("shows Load more when has_more and clicking appends rows", async () => {
    const user = userEvent.setup();
    const alert1 = makeAlert({
      id: "s-1",
      transaction: makeTx({ id: 1, description: "First Alert" }),
    });
    const alert2 = makeAlert({
      id: "s-2",
      transaction: makeTx({ id: 2, description: "Second Alert" }),
    });
    server.use(
      http.get("/api/alerts", ({ request }) => {
        const after = new URL(request.url).searchParams.get("after_id");
        if (!after) {
          return HttpResponse.json({
            items: [alert1],
            has_more: true,
            next_cursor: "2024-03-01:1",
          });
        }
        return HttpResponse.json({ items: [alert2], has_more: false, next_cursor: null });
      })
    );
    renderPage();
    await screen.findByText("First Alert");
    const loadMoreBtn = screen.getByRole("button", { name: /load more/i });
    expect(loadMoreBtn).toBeInTheDocument();
    await user.click(loadMoreBtn);
    await screen.findByText("Second Alert");
    expect(screen.getByText("First Alert")).toBeInTheDocument();
  });

  it("shows filter chips for all alert types", async () => {
    renderPage();
    await screen.findByText(/No alerts found/);
    expect(screen.getByRole("button", { name: "All" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Suspicious" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Unusual Amount" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New Merchant" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bill Increase" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Possible Duplicate" })).toBeInTheDocument();
  });

  it("clicking a type chip calls API with alert_type param", async () => {
    const user = userEvent.setup();
    const spy = vi.fn();
    server.use(
      http.get("/api/alerts", ({ request }) => {
        spy(new URL(request.url).searchParams.get("alert_type"));
        return HttpResponse.json({ items: [], has_more: false, next_cursor: null });
      })
    );
    renderPage();
    await waitFor(() => expect(spy).toHaveBeenCalledWith(null));
    await user.click(screen.getByRole("button", { name: "Suspicious" }));
    await waitFor(() => expect(spy).toHaveBeenCalledWith("suspicious"));
  });

  it("shows error state on API failure", async () => {
    server.use(
      http.get("/api/alerts", () => HttpResponse.json({ detail: "Server error" }, { status: 500 }))
    );
    renderPage();
    await screen.findByText(/Failed to load|Server error/);
  });
});
