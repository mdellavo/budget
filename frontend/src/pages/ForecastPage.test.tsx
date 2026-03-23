import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import ForecastPage from "./ForecastPage";
import type { ForecastResponse } from "../types";

const FULL_FORECAST: ForecastResponse = {
  current_month: {
    month: "2024-03",
    days_elapsed: 15,
    days_in_month: 31,
    fixed_categories: [
      {
        category: "Housing",
        projected: "-2000.00",
        budget: null,
        over_budget: false,
        items: [{ label: "Rent", monthly_cost: "-2000.00" }],
      },
    ],
    variable_categories: [
      {
        category: "Dining",
        spent: "-90.00",
        projected: "-186.00",
        budget: "-150.00",
        over_budget: true,
      },
      {
        category: "Groceries",
        spent: "-60.00",
        projected: "-124.00",
        budget: "-200.00",
        over_budget: false,
      },
    ],
    total_projected: "-2310.00",
  },
  cash_flow: [
    {
      month: "2024-04",
      projected_income: "4500.00",
      projected_expenses: "-3200.00",
      projected_net: "1300.00",
      cumulative_net: "1300.00",
      income_items: [{ label: "Employer Payroll", amount: "4500.00", is_recurring: true }],
      expense_items: [
        { label: "Rent", amount: "-2000.00", is_recurring: true },
        { label: "Dining", amount: "-320.00", is_recurring: false },
      ],
    },
    {
      month: "2024-05",
      projected_income: "4500.00",
      projected_expenses: "-3200.00",
      projected_net: "1300.00",
      cumulative_net: "2600.00",
      income_items: [{ label: "Employer Payroll", amount: "4500.00", is_recurring: true }],
      expense_items: [
        { label: "Rent", amount: "-2000.00", is_recurring: true },
        { label: "Dining", amount: "-320.00", is_recurring: false },
      ],
    },
    {
      month: "2024-06",
      projected_income: "4500.00",
      projected_expenses: "-3200.00",
      projected_net: "1300.00",
      cumulative_net: "3900.00",
      income_items: [{ label: "Employer Payroll", amount: "4500.00", is_recurring: true }],
      expense_items: [
        { label: "Rent", amount: "-2000.00", is_recurring: true },
        { label: "Dining", amount: "-320.00", is_recurring: false },
      ],
    },
  ],
};

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/forecast"]}>
      <ForecastPage />
    </MemoryRouter>
  );
}

describe("ForecastPage", () => {
  beforeEach(() => {
    (globalThis as unknown as Record<string, unknown>).Plotly = { react: vi.fn() };
  });

  it("shows loading initially", () => {
    server.use(http.get("/api/forecast", () => new Promise(() => {})));
    renderPage();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("shows empty state when no data", async () => {
    server.use(
      http.get("/api/forecast", () =>
        HttpResponse.json({
          current_month: {
            month: "2024-03",
            days_elapsed: 15,
            days_in_month: 31,
            fixed_categories: [],
            variable_categories: [],
            total_projected: "0.00",
          },
          cash_flow: [],
        })
      )
    );
    renderPage();
    await screen.findByText(/day 15 of 31/);
    expect(screen.getByText(/No transaction data yet this month/)).toBeInTheDocument();
  });

  it("shows error state on API failure", async () => {
    server.use(
      http.get("/api/forecast", () => HttpResponse.json({ detail: "err" }, { status: 500 }))
    );
    renderPage();
    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());
    expect(document.querySelector(".bg-red-50")).toBeInTheDocument();
  });

  it("renders fixed category with Housing row", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Housing");
    expect(screen.getByText("Dining")).toBeInTheDocument();
    expect(screen.getByText("Groceries")).toBeInTheDocument();
  });

  it("renders Dining variable row highlighted red (over budget)", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Dining");
    const row = screen.getByText("Dining").closest("tr");
    expect(row?.className).toContain("bg-red-50");
  });

  it("groups 'This month' table rows under Fixed and Variable sub-headers", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Housing");
    expect(screen.getByText("Fixed")).toBeInTheDocument();
    expect(screen.getByText("Variable")).toBeInTheDocument();
  });

  it("expands a fixed category accordion to show individual recurring items", async () => {
    const user = userEvent.setup();
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Housing");
    await user.click(screen.getByText("Housing").closest("tr")!);
    expect(screen.getByText("Rent")).toBeInTheDocument();
  });

  it("shows projected totals in the table footer", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Housing");
    expect(screen.getByText("Total")).toBeInTheDocument();
  });

  it("shows 'This month' heading with day progress", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText(/day 15 of 31/);
  });

  it("shows 'Next 3 months' section heading when cash_flow data present", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Next 3 months");
  });

  it("calls Plotly.react when cash flow data is present", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await waitFor(() => {
      expect(
        (globalThis as unknown as Record<string, { react: ReturnType<typeof vi.fn> }>).Plotly.react
      ).toHaveBeenCalled();
    });
  });

  it("renders one accordion row per forecast month", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Next 3 months");
    // 3 accordion buttons — one per forecast month
    const monthButtons = screen
      .getAllByRole("button")
      .filter((btn) => /Apr|May|Jun/i.test(btn.textContent ?? ""));
    expect(monthButtons).toHaveLength(3);
  });

  it("expands an accordion row to show income and expense items grouped by Fixed/Variable", async () => {
    const user = userEvent.setup();
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Next 3 months");
    const buttons = screen
      .getAllByRole("button")
      .filter((btn) => /Apr/i.test(btn.textContent ?? ""));
    await user.click(buttons[0]);
    await screen.findByText("Employer Payroll");
    expect(screen.getAllByText("Rent")[0]).toBeInTheDocument();
    // Fixed/Variable sub-labels should appear
    expect(screen.getAllByText("Fixed")[0]).toBeInTheDocument();
    expect(screen.getAllByText("Variable")[0]).toBeInTheDocument();
  });

  it("shows fixed · variable expense breakdown in accordion header", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Next 3 months");
    expect(document.body.textContent).toContain("fixed ·");
    expect(document.body.textContent).toContain("variable");
  });

  it("shows cumulative net summary line", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Next 3 months");
    expect(screen.getByText(/Cumulative net after 3 months/)).toBeInTheDocument();
  });

  it("shows positive over/under amount when projected exceeds budget", async () => {
    server.use(http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST)));
    renderPage();
    await screen.findByText("Dining");
    // Dining: |186| - |150| = 36 over budget → displayed as "+$36.00"
    expect(document.body.textContent).toMatch(/\+\$36\.00|\+36\.00/);
  });

  it("shows AI summary loading skeleton while summary is pending", () => {
    server.use(
      http.get("/api/forecast/summary", () => new Promise(() => {})),
      http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST))
    );
    const { container } = renderPage();
    expect(container.querySelector(".animate-pulse")).toBeInTheDocument();
  });

  it("renders AI summary when loaded", async () => {
    server.use(
      http.get("/api/forecast/summary", () =>
        HttpResponse.json({
          narrative: "Dining is on track to exceed budget this month.",
          insights: ["Dining projected 24% over budget."],
          recommendations: ["Cut back on dining this week."],
        })
      ),
      http.get("/api/forecast", () => HttpResponse.json(FULL_FORECAST))
    );
    renderPage();
    await screen.findByText("AI Summary");
    expect(document.body.textContent).toContain("Dining is on track to exceed budget this month.");
  });
});
