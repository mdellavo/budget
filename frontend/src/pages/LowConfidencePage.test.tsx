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
    is_pending: false,
    ...overrides,
  } as TransactionItem;
}

function renderPage(url = "/low-confidence") {
  return render(
    <MemoryRouter initialEntries={[url]}>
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
          items: [tx1, tx2],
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
    await screen.findByText(/RAW DESC 001/);
  });

  it("shows Amount column with formatted value", async () => {
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [makeTx({ amount: "-42.00" })],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-42.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Mystery Purchase");
    expect(screen.getByText("-$42.00")).toBeInTheDocument();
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
    await user.type(descInput, "coffee");
    await user.click(screen.getByRole("button", { name: /apply/i }));
    await waitFor(() => expect(spy).toHaveBeenCalledWith("coffee"));
  });

  it("shows Load more button when has_more is true and clicking appends rows", async () => {
    const user = userEvent.setup();
    const tx1 = makeTx({ id: 1, description: "First Row" });
    const tx2 = makeTx({ id: 2, description: "Second Row" });
    let callCount = 0;
    server.use(
      http.get("/api/transactions", ({ request }) => {
        callCount++;
        const after = new URL(request.url).searchParams.get("after");
        if (!after) {
          return HttpResponse.json({
            items: [tx1],
            has_more: true,
            next_cursor: 99,
            total_count: 2,
            total_amount: "-84.00",
          });
        }
        return HttpResponse.json({
          items: [tx2],
          has_more: false,
          next_cursor: null,
          total_count: 2,
          total_amount: "-84.00",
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
    expect(callCount).toBe(2);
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
    renderPage("/low-confidence?import_id=42");
    await waitFor(() => expect(spy).toHaveBeenCalledWith("42"));
  });

  it("renders an edit button per row", async () => {
    const tx1 = makeTx({ id: 1, description: "Weird Shop" });
    const tx2 = makeTx({ id: 2, description: "Unknown Vendor" });
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [tx1, tx2],
          has_more: false,
          next_cursor: null,
          total_count: 2,
          total_amount: "-84.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Weird Shop");
    expect(screen.getByRole("button", { name: /edit weird shop/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /edit unknown vendor/i })).toBeInTheDocument();
  });

  it("clicking edit button opens transaction detail modal", async () => {
    const user = userEvent.setup();
    const tx = makeTx({ id: 1, description: "Mystery Purchase" });
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [tx],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-42.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Mystery Purchase");
    await user.click(screen.getByRole("button", { name: /edit mystery purchase/i }));
    await screen.findByRole("dialog");
    expect(screen.getByText("Transaction Details")).toBeInTheDocument();
  });

  it("clicking Edit in detail modal opens edit form", async () => {
    const user = userEvent.setup();
    const tx = makeTx({ id: 1, description: "Mystery Purchase" });
    server.use(
      http.get("/api/transactions", () =>
        HttpResponse.json({
          items: [tx],
          has_more: false,
          next_cursor: null,
          total_count: 1,
          total_amount: "-42.00",
        })
      )
    );
    renderPage();
    await screen.findByText("Mystery Purchase");
    await user.click(screen.getByRole("button", { name: /edit mystery purchase/i }));
    await screen.findByRole("dialog");
    await user.click(screen.getByRole("button", { name: /^edit$/i }));
    await screen.findByText("Edit Transaction");
    expect(screen.getByDisplayValue("Mystery Purchase")).toBeInTheDocument();
  });

  it("saving updated transaction removes row when confidence_score >= 60", async () => {
    const user = userEvent.setup();
    const tx = makeTx({ id: 1, description: "Mystery Purchase", confidence_score: 35 });
    const updated = { ...tx, confidence_score: 75 };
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
      http.patch("/api/transactions/1", () => HttpResponse.json(updated))
    );
    renderPage();
    await screen.findByText("Mystery Purchase");
    await user.click(screen.getByRole("button", { name: /edit mystery purchase/i }));
    await screen.findByRole("dialog");
    await user.click(screen.getByRole("button", { name: /^edit$/i }));
    await screen.findByText("Edit Transaction");
    await user.click(screen.getByRole("button", { name: /save changes/i }));
    await waitFor(() => {
      expect(screen.queryByText("Mystery Purchase")).not.toBeInTheDocument();
    });
  });

  it("dismiss button hides transaction and calls PATCH with low_confidence_override", async () => {
    const user = userEvent.setup();
    const tx = makeTx({ id: 7 });
    let patchBody: unknown = null;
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
      http.patch("/api/transactions/:id", async ({ request }) => {
        patchBody = await request.json();
        return HttpResponse.json({ ...tx, low_confidence_override: true });
      })
    );
    renderPage();
    await screen.findByText("Mystery Purchase");
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => expect(screen.queryByText("Mystery Purchase")).not.toBeInTheDocument());
    expect(patchBody).toMatchObject({ low_confidence_override: true });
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
