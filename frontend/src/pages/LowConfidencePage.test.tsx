import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import LowConfidencePage from "./LowConfidencePage";
import type { TransactionItem } from "../types";

function makeTx(overrides: Partial<TransactionItem> = {}): TransactionItem {
  return {
    id: 1,
    date: "2024-03-01",
    description: "Mystery Purchase",
    amount: "-42.00",
    account_id: 1,
    account: "Checking",
    merchant: null,
    merchant_website: null,
    category: "Shopping",
    subcategory: null,
    notes: null,
    is_recurring: false,
    is_excluded: false,
    is_refund: false,
    is_international: false,
    payment_channel: "purchase",
    raw_description: "MSTY PRCHSE 0001",
    cardholder_name: null,
    card_number: null,
    tags: [],
    linked_transaction_id: null,
    confidence_score: 35,
    suspicious_score: null,
    suspicious_reason: null,
    ...overrides,
  };
}

function renderPage() {
  return render(
    <MemoryRouter>
      <LowConfidencePage />
    </MemoryRouter>
  );
}

describe("LowConfidencePage", () => {
  beforeEach(() => {
    (globalThis as unknown as Record<string, unknown>).Plotly = { react: vi.fn() };
  });

  it("shows loading initially", () => {
    server.use(http.get("/api/transactions", () => new Promise(() => {})));
    renderPage();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("renders table with confidence scores and descriptions", async () => {
    const tx1 = makeTx({ id: 1, confidence_score: 20, description: "Weird Shop" });
    const tx2 = makeTx({ id: 2, confidence_score: 45, description: "Unknown Vendor" });
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [tx2, tx1],
          has_more: false,
          next_cursor: null,
          total_count: 2,
          total_amount: "-87.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Weird Shop");
    expect(screen.getByText("Unknown Vendor")).toBeInTheDocument();
    expect(screen.getByText("20/100")).toBeInTheDocument();
    expect(screen.getByText("45/100")).toBeInTheDocument();
    // sorted lowest first
    const scores = screen.getAllByText(/\/100/);
    expect(scores[0].textContent).toBe("20/100");
    expect(scores[1].textContent).toBe("45/100");
  });

  it("shows raw description in table", async () => {
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [makeTx({ raw_description: "RAW DESC 001" })],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-42.00",
        })
      )
    );
    renderPage();
    await screen.findByText("RAW DESC 001");
  });

  it("shows Re-enrich selected button when a row is selected", async () => {
    const user = userEvent.setup();
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [makeTx()],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-42.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Mystery Purchase");
    const checkbox = screen.getAllByRole("checkbox")[1]; // first is select-all
    await user.click(checkbox);
    expect(screen.getByRole("button", { name: /re-enrich selected/i })).toBeInTheDocument();
  });

  it("shows empty state when no transactions returned", async () => {
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({ items: [], has_more: false, next_cursor: null, total_count: 0 })
      )
    );
    renderPage();
    await screen.findByText(
      /No low-confidence transactions\. All enrichments look good, or import data first\./
    );
  });

  it("calls re-enrich API and removes resolved rows", async () => {
    const user = userEvent.setup();
    const tx = makeTx({ id: 1, confidence_score: 30 });
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [tx],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-42.00",
        })
      ),
      http.post("/api/transactions/re-enrich", () =>
        HttpResponse.json({ items: [{ ...tx, confidence_score: 75 }] })
      )
    );
    renderPage();
    await screen.findByText("Mystery Purchase");
    const checkbox = screen.getAllByRole("checkbox")[1];
    await user.click(checkbox);
    await user.click(screen.getByRole("button", { name: /re-enrich selected/i }));
    await waitFor(() => {
      expect(screen.queryByText("Mystery Purchase")).not.toBeInTheDocument();
    });
  });
});
