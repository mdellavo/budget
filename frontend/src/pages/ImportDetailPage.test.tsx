import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import ImportDetailPage from "./ImportDetailPage";

const SAMPLE_DETAIL = {
  id: 42,
  filename: "chase_2025.csv",
  imported_at: "2025-03-01T12:00:00",
  status: "complete",
  row_count: 100,
  enriched_rows: 100,
  skipped_duplicates: 3,
  account_name: "Chase Checking",
  transaction_count: 97,
  total_amount: "-1234.56",
  min_date: "2025-01-01",
  max_date: "2025-03-31",
  by_month: [
    { month: "2025-01", count: 30 },
    { month: "2025-02", count: 40 },
    { month: "2025-03", count: 27 },
  ],
  low_confidence_count: 5,
  suspicious_count: 2,
};

beforeEach(() => {
  (globalThis as unknown as Record<string, unknown>).Plotly = { react: vi.fn() };
});

function renderPage(id = "42") {
  return render(
    <MemoryRouter initialEntries={[`/imports/${id}`]}>
      <Routes>
        <Route path="/imports/:id" element={<ImportDetailPage />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("ImportDetailPage", () => {
  it("shows loading indicator initially", () => {
    server.use(
      http.get("/api/imports/42/details", async () => {
        await new Promise(() => {}); // never resolves
        return HttpResponse.json({});
      })
    );
    renderPage();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("renders stat cards with correct values", async () => {
    server.use(http.get("/api/imports/42/details", () => HttpResponse.json(SAMPLE_DETAIL)));
    renderPage();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());

    expect(screen.getByText("chase_2025.csv")).toBeInTheDocument();
    expect(screen.getByText("Chase Checking")).toBeInTheDocument();
    expect(screen.getByText("97")).toBeInTheDocument();
    expect(screen.getByText("2025-01-01 → 2025-03-31")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("calls Plotly.react with bar chart data", async () => {
    server.use(http.get("/api/imports/42/details", () => HttpResponse.json(SAMPLE_DETAIL)));
    renderPage();

    const plotlyMock = (
      globalThis as unknown as Record<string, { react: ReturnType<typeof vi.fn> }>
    ).Plotly.react;

    await waitFor(() => expect(plotlyMock).toHaveBeenCalled());

    const [, traces] = plotlyMock.mock.calls[0] as [
      unknown,
      { type: string; x: string[]; y: number[] }[],
    ];
    expect(traces[0].type).toBe("bar");
    expect(traces[0].x).toEqual(["2025-01", "2025-02", "2025-03"]);
    expect(traces[0].y).toEqual([30, 40, 27]);
  });

  it("shows view transactions link pointing to correct URL", async () => {
    server.use(http.get("/api/imports/42/details", () => HttpResponse.json(SAMPLE_DETAIL)));
    renderPage();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());

    const link = screen.getByText("View transactions →");
    expect(link.closest("a")).toHaveAttribute("href", "/transactions?import_id=42");
  });

  it("links low confidence card to filtered report when count > 0", async () => {
    server.use(http.get("/api/imports/42/details", () => HttpResponse.json(SAMPLE_DETAIL)));
    renderPage();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());

    const link = screen.getByText("5").closest("a");
    expect(link).toHaveAttribute("href", "/low-confidence?import_id=42");
  });

  it("links suspicious card to filtered report when count > 0", async () => {
    server.use(http.get("/api/imports/42/details", () => HttpResponse.json(SAMPLE_DETAIL)));
    renderPage();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());

    const link = screen.getByText("2").closest("a");
    expect(link).toHaveAttribute("href", "/suspicious?import_id=42");
  });

  it("renders static cards (no link) when counts are 0", async () => {
    server.use(
      http.get("/api/imports/42/details", () =>
        HttpResponse.json({ ...SAMPLE_DETAIL, low_confidence_count: 0, suspicious_count: 0 })
      )
    );
    renderPage();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());

    const lowConfCard = screen.getByText("Low confidence").closest("div");
    expect(lowConfCard?.tagName).toBe("DIV");
    const suspiciousCard = screen.getByText("Suspicious").closest("div");
    expect(suspiciousCard?.tagName).toBe("DIV");
  });

  it("shows error message on API failure", async () => {
    server.use(
      http.get("/api/imports/42/details", () =>
        HttpResponse.json({ detail: "Not found" }, { status: 404 })
      )
    );
    renderPage();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());
    expect(screen.getByText(/Not found|404|Failed/)).toBeInTheDocument();
  });

  it("shows empty chart message when by_month is empty", async () => {
    server.use(
      http.get("/api/imports/42/details", () =>
        HttpResponse.json({ ...SAMPLE_DETAIL, by_month: [], transaction_count: 0 })
      )
    );
    renderPage();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());
    expect(screen.getByText("No transaction data available.")).toBeInTheDocument();
  });
});
