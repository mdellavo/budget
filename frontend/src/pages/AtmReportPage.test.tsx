import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import AtmReportPage from "./AtmReportPage";
import type { AtmReport } from "../types";

function makeReport(overrides: Partial<AtmReport> = {}): AtmReport {
  return {
    transaction_count: 0,
    total_charged: "0",
    total_fees: "0",
    transactions: [],
    ...overrides,
  };
}

function renderPage() {
  return render(
    <MemoryRouter>
      <AtmReportPage />
    </MemoryRouter>
  );
}

describe("AtmReportPage", () => {
  beforeEach(() => {
    server.use(http.get("/api/atm-report", () => HttpResponse.json(makeReport())));
  });

  it("renders heading", async () => {
    renderPage();
    expect(await screen.findByText("ATM Fee Report")).toBeInTheDocument();
  });

  it("shows empty state when no transactions", async () => {
    renderPage();
    expect(await screen.findByText(/No ATM fee transactions found/i)).toBeInTheDocument();
  });

  it("shows period selector buttons", async () => {
    renderPage();
    await screen.findByText("ATM Fee Report");
    expect(screen.getByText("Month to date")).toBeInTheDocument();
    expect(screen.getByText("Year to date")).toBeInTheDocument();
    expect(screen.getByText("All time")).toBeInTheDocument();
  });

  it("displays stat cards with totals when data present", async () => {
    server.use(
      http.get("/api/atm-report", () =>
        HttpResponse.json(
          makeReport({
            transaction_count: 3,
            total_charged: "69.00",
            total_fees: "9.00",
            transactions: [
              {
                id: 1,
                date: "2024-03-01",
                description: "ATM WITHDRAWAL",
                amount: "-23.00",
                withdrawal: "-20.00",
                fee: "3.00",
              },
              {
                id: 2,
                date: "2024-03-05",
                description: "ATM CASH",
                amount: "-22.50",
                withdrawal: "-20.00",
                fee: "2.50",
              },
              {
                id: 3,
                date: "2024-03-10",
                description: "ATM WITHDRAWAL",
                amount: "-23.50",
                withdrawal: "-20.00",
                fee: "3.50",
              },
            ],
          })
        )
      )
    );
    renderPage();
    expect(await screen.findByText("3")).toBeInTheDocument();
    // Total fees shows in red (may appear in stat card and table footer)
    expect(screen.getAllByText("$9.00").length).toBeGreaterThan(0);
  });

  it("renders transaction rows with description, amount, and fee", async () => {
    server.use(
      http.get("/api/atm-report", () =>
        HttpResponse.json(
          makeReport({
            transaction_count: 1,
            total_charged: "23.50",
            total_fees: "3.50",
            transactions: [
              {
                id: 1,
                date: "2024-03-01",
                description: "ATM WITHDRAWAL BANK",
                amount: "-23.50",
                withdrawal: "-20.00",
                fee: "3.50",
              },
            ],
          })
        )
      )
    );
    renderPage();
    expect(await screen.findByText("ATM WITHDRAWAL BANK")).toBeInTheDocument();
    expect(screen.getAllByText("$3.50").length).toBeGreaterThan(0);
    expect(screen.getAllByText("$23.50").length).toBeGreaterThan(0);
  });

  it("switches period when button clicked", async () => {
    const user = userEvent.setup();
    let capturedPeriod = "mtd";
    server.use(
      http.get("/api/atm-report", ({ request }) => {
        const url = new URL(request.url);
        capturedPeriod = url.searchParams.get("period") ?? "mtd";
        return HttpResponse.json(makeReport());
      })
    );
    renderPage();
    await screen.findByText("ATM Fee Report");
    await user.click(screen.getByText("All time"));
    await screen.findByText(/No ATM fee transactions/i);
    expect(capturedPeriod).toBe("all");
  });
});
