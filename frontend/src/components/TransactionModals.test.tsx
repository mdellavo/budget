import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import { EditTransactionModal } from "./TransactionModals";
import type { TransactionItem } from "../types";

const BASE_TX: TransactionItem = {
  id: 1,
  date: "2026-03-01",
  description: "WHOLE FOODS",
  amount: "-45.00",
  account_id: 1,
  account: "Checking",
  merchant: null,
  merchant_id: null,
  merchant_website: null,
  merchant_location: null,
  category: null,
  subcategory: null,
  notes: null,
  is_recurring: false,
  is_excluded: false,
  is_refund: false,
  is_international: false,
  payment_channel: null,
  raw_description: "WHOLE FOODS MKT",
  cardholder_name: null,
  card_number: null,
  tags: [],
  linked_transaction_id: null,
  confidence_score: null,
  suspicious_score: null,
  suspicious_reason: null,
  is_pending: false,
  simplefin_raw_json: null,
};

function renderModal(tx: TransactionItem = BASE_TX) {
  return render(
    <MemoryRouter>
      <EditTransactionModal tx={tx} onClose={vi.fn()} onSaved={vi.fn()} />
    </MemoryRouter>
  );
}

describe("EditTransactionModal — subcategory auto-fills category", () => {
  it("sets category when a known subcategory is selected from the dropdown", async () => {
    server.use(
      http.get("/api/categories", () =>
        HttpResponse.json({
          items: [
            {
              category: "Food",
              subcategory: "Groceries",
              transaction_count: 5,
              total_amount: "-200.00",
              category_id: 1,
              subcategory_id: 2,
              classification: null,
              subcategory_classification: null,
            },
          ],
        })
      )
    );

    renderModal();

    // Type in subcategory to open dropdown
    const subcategoryInput = await screen.findByPlaceholderText("e.g. Groceries");
    await userEvent.clear(subcategoryInput);
    await userEvent.type(subcategoryInput, "Groceries");

    // The ComboBox renders <li> items triggered by onMouseDown
    const item = await screen.findByText("Groceries");
    fireEvent.mouseDown(item);

    // Category should now be auto-filled
    const categoryInput = screen.getByPlaceholderText("e.g. Food");
    await waitFor(() => expect(categoryInput).toHaveValue("Food"));
  });

  it("does not overwrite category when typing a free-form subcategory with no match", async () => {
    server.use(
      http.get("/api/categories", () =>
        HttpResponse.json({
          items: [
            {
              category: "Food",
              subcategory: "Groceries",
              transaction_count: 5,
              total_amount: "-200.00",
              category_id: 1,
              subcategory_id: 2,
              classification: null,
              subcategory_classification: null,
            },
          ],
        })
      )
    );

    renderModal({ ...BASE_TX, category: "Shopping" });

    const subcategoryInput = await screen.findByPlaceholderText("e.g. Groceries");
    await userEvent.clear(subcategoryInput);
    await userEvent.type(subcategoryInput, "Electronics");

    // Category should remain unchanged since "Electronics" has no known parent
    const categoryInput = screen.getByPlaceholderText("e.g. Food");
    expect(categoryInput).toHaveValue("Shopping");
  });
});
