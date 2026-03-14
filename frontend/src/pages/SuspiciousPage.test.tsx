import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import SuspiciousPage from "./SuspiciousPage";
import type { TransactionItem } from "../types";

function makeTx(overrides: Partial<TransactionItem> = {}): TransactionItem {
  return {
    id: 1,
    date: "2024-03-01",
    description: "Sketchy ATM",
    amount: "-500.00",
    account_id: 1,
    account: "Checking",
    merchant: null,
    merchant_website: null,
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
    ...overrides,
  };
}

function renderPage(url = "/suspicious") {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <SuspiciousPage />
    </MemoryRouter>
  );
}

describe("SuspiciousPage", () => {
  beforeEach(() => {
    (globalThis as unknown as Record<string, unknown>).Plotly = { react: vi.fn() };
  });

  it("shows loading initially", () => {
    server.use(http.get("/api/transactions", () => new Promise(() => {})));
    renderPage();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("renders table with scores, descriptions, and reason text", async () => {
    const tx1 = makeTx({ id: 1, suspicious_score: 90, description: "Odd Purchase" });
    const tx2 = makeTx({
      id: 2,
      suspicious_score: 55,
      description: "Foreign Charge",
      suspicious_reason: "International charge from unknown merchant.",
    });
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [tx1, tx2],
          has_more: false,
          next_cursor: null,
          total_count: 2,
          total_amount: "-1000.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Odd Purchase");
    expect(screen.getByText("Foreign Charge")).toBeInTheDocument();
    expect(screen.getByText("90/100")).toBeInTheDocument();
    expect(screen.getByText("55/100")).toBeInTheDocument();
    expect(screen.getByText("International charge from unknown merchant.")).toBeInTheDocument();
  });

  it("shows em dash when suspicious_reason is null", async () => {
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [makeTx({ suspicious_reason: null })],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-500.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Sketchy ATM");
    // The reason column should show "—"
    const dashes = screen.getAllByText("—");
    expect(dashes.length).toBeGreaterThan(0);
  });

  it("shows filter bar with From, Description, Account labels", async () => {
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({ items: [], has_more: false, next_cursor: null, total_count: 0 })
      )
    );
    renderPage();
    expect(screen.getByText("From")).toBeInTheDocument();
    expect(screen.getByText("Description")).toBeInTheDocument();
    expect(screen.getByText("Account")).toBeInTheDocument();
  });

  it("applying description filter calls API with description param", async () => {
    const user = userEvent.setup();
    const spy = vi.fn();
    server.use(
      http.get("/api/transactions", ({ request }) => {
        spy(new URL(request.url).searchParams.get("description"));
        return HttpResponse.json({
          items: [],
          has_more: false,
          next_cursor: null,
          total_count: 0,
          total_amount: "0",
        });
      })
    );
    renderPage();
    await waitFor(() => expect(spy).toHaveBeenCalledWith(null));
    const descInput = screen.getByPlaceholderText("Search…");
    await user.type(descInput, "atm");
    await user.click(screen.getByRole("button", { name: /apply/i }));
    await waitFor(() => expect(spy).toHaveBeenCalledWith("atm"));
  });

  it("shows Load more button when has_more is true and clicking appends rows", async () => {
    const user = userEvent.setup();
    const tx1 = makeTx({ id: 1, description: "First Row" });
    const tx2 = makeTx({ id: 2, description: "Second Row" });
    server.use(
      http.get("/api/transactions", ({ request }) => {
        const after = new URL(request.url).searchParams.get("after");
        if (!after) {
          return HttpResponse.json({
            items: [tx1],
            has_more: true,
            next_cursor: 99,
            total_count: 2,
            total_amount: "-1000.00",
          });
        }
        return HttpResponse.json({
          items: [tx2],
          has_more: false,
          next_cursor: null,
          total_count: 2,
          total_amount: "-1000.00",
        });
      })
    );
    renderPage();
    await screen.findByText("First Row");
    const loadMoreBtn = screen.getByRole("button", { name: /load more/i });
    expect(loadMoreBtn).toBeInTheDocument();
    await user.click(loadMoreBtn);
    await screen.findByText("Second Row");
    expect(screen.getByText("First Row")).toBeInTheDocument();
  });

  it("shows empty state when no transactions returned", async () => {
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({ items: [], has_more: false, next_cursor: null, total_count: 0 })
      )
    );
    renderPage();
    await screen.findByText(
      /No suspicious transactions found\. This report updates automatically as new transactions are enriched\./
    );
  });

  it("passes import_id query param to API when present in URL", async () => {
    const spy = vi.fn();
    server.use(
      http.get("/api/transactions", ({ request }) => {
        spy(new URL(request.url).searchParams.get("import_id"));
        return HttpResponse.json({
          items: [],
          has_more: false,
          next_cursor: null,
          total_count: 0,
          total_amount: "0",
        });
      })
    );
    renderPage("/suspicious?import_id=42");
    await waitFor(() => expect(spy).toHaveBeenCalledWith("42"));
  });

  it("does not show action buttons (read-only, no re-enrich)", async () => {
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [makeTx()],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-500.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Sketchy ATM");
    // Only the Apply button from the filter bar; no re-enrich or action buttons
    const buttons = screen.getAllByRole("button");
    expect(buttons.every((b) => /apply/i.test(b.textContent ?? ""))).toBe(true);
  });
});
