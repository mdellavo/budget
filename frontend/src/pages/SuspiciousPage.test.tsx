import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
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

function renderPage() {
  return render(
    <MemoryRouter>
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
          items: [tx2, tx1],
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
    // sorted highest first
    const scores = screen.getAllByText(/\/100/);
    expect(scores[0].textContent).toBe("90/100");
    expect(scores[1].textContent).toBe("55/100");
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

  it("does not show any action buttons (read-only)", async () => {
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
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
