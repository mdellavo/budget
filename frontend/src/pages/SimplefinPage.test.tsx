import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import SimplefinPage from "./SimplefinPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <SimplefinPage />
    </MemoryRouter>
  );
}

describe("SimplefinPage", () => {
  it("shows setup instructions when disconnected", async () => {
    renderPage();
    await screen.findByText("SimpleFIN");
    expect(screen.getByText(/Visit/)).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Paste Setup Token…")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Connect" })).toBeInTheDocument();
  });

  it("shows connection info and sync button when connected", async () => {
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: "2026-03-02T12:00:00",
        })
      )
    );
    renderPage();
    await screen.findByText("Connected");
    expect(screen.getByRole("button", { name: "Sync Now" })).toBeInTheDocument();
    expect(screen.getByText(/Last synced/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Disconnect" })).toBeInTheDocument();
  });

  it("submitting token calls POST /simplefin/connect", async () => {
    let called = false;
    server.use(
      http.post("/api/simplefin/connect", async () => {
        called = true;
        return HttpResponse.json({ connected: true });
      })
      // leave GET /simplefin/connection returning { connected: false } (default)
    );
    renderPage();
    await screen.findByPlaceholderText("Paste Setup Token…");
    await userEvent.type(screen.getByPlaceholderText("Paste Setup Token…"), "mytoken");
    await userEvent.click(screen.getByRole("button", { name: "Connect" }));
    await waitFor(() => expect(called).toBe(true));
  });

  it("sync button calls POST /simplefin/sync and shows progress bar", async () => {
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
        })
      ),
      http.post("/api/simplefin/sync", () =>
        HttpResponse.json({ sync_id: 42, status: "processing" })
      ),
      http.get("/api/simplefin/sync/:id/progress", () =>
        HttpResponse.json({
          sync_id: 42,
          row_count: 10,
          enriched_rows: 5,
          skipped_duplicates: 2,
          status: "in-progress",
          complete: false,
        })
      )
    );
    renderPage();
    await screen.findByRole("button", { name: "Sync Now" });
    await userEvent.click(screen.getByRole("button", { name: "Sync Now" }));
    await screen.findByText("Sync Progress");
  });

  it("disconnect button calls DELETE /simplefin/connection", async () => {
    let deleteCalled = false;
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
        })
      ),
      http.delete("/api/simplefin/connection", () => {
        deleteCalled = true;
        return new HttpResponse(null, { status: 204 });
      })
    );

    // Mock window.confirm
    vi.stubGlobal("confirm", () => true);

    renderPage();
    await screen.findByRole("button", { name: "Disconnect" });
    await userEvent.click(screen.getByRole("button", { name: "Disconnect" }));
    await waitFor(() => expect(deleteCalled).toBe(true));

    vi.unstubAllGlobals();
  });

  it("resumes polling and shows progress bar when navigating to page mid-sync", async () => {
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
        })
      ),
      http.get("/api/simplefin/syncs", () =>
        HttpResponse.json({
          items: [
            {
              id: 5,
              synced_at: "2026-03-14T10:00:00",
              row_count: 20,
              enriched_rows: 5,
              skipped_duplicates: 0,
              status: "in-progress",
            },
          ],
        })
      ),
      http.get("/api/simplefin/sync/:id/progress", () =>
        HttpResponse.json({
          sync_id: 5,
          row_count: 20,
          enriched_rows: 5,
          skipped_duplicates: 0,
          status: "in-progress",
          complete: false,
        })
      )
    );
    renderPage();
    await screen.findByText("Sync Progress");
  });

  it("shows linked accounts with sync toggle", async () => {
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: "2026-03-02T12:00:00",
        })
      ),
      http.get("/api/simplefin/accounts", () =>
        HttpResponse.json({
          accounts: [
            {
              sfin_id: "sfin-1",
              name: "ACME Checking",
              balance: "1234.56",
              local_account_id: 1,
              local_account_name: "My Checking",
              sync_enabled: true,
            },
          ],
        })
      )
    );
    renderPage();
    await screen.findByText("Linked Accounts");
    expect(screen.getByText("ACME Checking")).toBeInTheDocument();
    const checkbox = screen.getByRole("checkbox", { name: "Toggle sync for ACME Checking" });
    expect(checkbox).toBeChecked();
  });

  it("toggle sync calls PATCH /accounts/:id", async () => {
    let patchBody: unknown = null;
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: "2026-03-02T12:00:00",
        })
      ),
      http.get("/api/simplefin/accounts", () =>
        HttpResponse.json({
          accounts: [
            {
              sfin_id: "sfin-1",
              name: "Savings",
              balance: null,
              local_account_id: 7,
              local_account_name: "Savings",
              sync_enabled: true,
            },
          ],
        })
      ),
      http.patch("/api/accounts/:id", async ({ request }) => {
        patchBody = await request.json();
        return HttpResponse.json({
          id: 7,
          name: "Savings",
          institution: null,
          account_type: null,
          simplefin_sync_enabled: false,
          created_at: "2026-03-01T10:00:00",
        });
      })
    );
    renderPage();
    const checkbox = await screen.findByRole("checkbox", { name: "Toggle sync for Savings" });
    await userEvent.click(checkbox);
    await waitFor(() => expect(patchBody).toEqual({ simplefin_sync_enabled: false }));
  });

  it("shows sync history table when syncs exist", async () => {
    server.use(
      http.get("/api/simplefin/syncs", () =>
        HttpResponse.json({
          items: [
            {
              id: 1,
              synced_at: "2026-03-05T10:00:00",
              row_count: 20,
              enriched_rows: 18,
              skipped_duplicates: 2,
              status: "complete",
            },
          ],
        })
      )
    );
    renderPage();
    await screen.findByText("complete");
    expect(screen.getByText("18")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
  });

  it("shows auto-sync toggle when connected", async () => {
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
          sync_interval_hours: 12,
          auto_sync_enabled: true,
          scheduled_job_id: "abc-123",
          next_run_at: "2026-03-22T22:00:00.000Z",
        })
      )
    );
    renderPage();
    await screen.findByText("Connected");
    expect(screen.getByRole("switch", { name: "Auto-sync" })).toBeInTheDocument();
    expect(screen.getByText(/Next scheduled sync/)).toBeInTheDocument();
    expect(screen.getByLabelText("Sync every")).toBeInTheDocument();
  });

  it("hides interval editor when auto-sync is disabled", async () => {
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
          sync_interval_hours: 12,
          auto_sync_enabled: false,
          scheduled_job_id: null,
          next_run_at: null,
        })
      )
    );
    renderPage();
    await screen.findByText("Connected");
    expect(screen.getByRole("switch", { name: "Auto-sync" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Sync every")).not.toBeInTheDocument();
  });

  it("toggling auto-sync off calls PATCH with auto_sync_enabled: false", async () => {
    let patchBody: unknown = null;
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
          sync_interval_hours: 12,
          auto_sync_enabled: true,
          scheduled_job_id: "abc-123",
          next_run_at: null,
        })
      ),
      http.patch("/api/simplefin/connection", async ({ request }) => {
        patchBody = await request.json();
        return HttpResponse.json({
          sync_interval_hours: 12,
          auto_sync_enabled: false,
          scheduled_job_id: null,
          next_run_at: null,
        });
      })
    );
    renderPage();
    await screen.findByRole("switch", { name: "Auto-sync" });
    await userEvent.click(screen.getByRole("switch", { name: "Auto-sync" }));
    await waitFor(() => expect(patchBody).toEqual({ auto_sync_enabled: false }));
  });

  it("save interval button calls PATCH with sync_interval_hours", async () => {
    let patchBody: unknown = null;
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
          sync_interval_hours: 12,
          auto_sync_enabled: true,
          scheduled_job_id: "abc-123",
          next_run_at: null,
        })
      ),
      http.patch("/api/simplefin/connection", async ({ request }) => {
        patchBody = await request.json();
        return HttpResponse.json({
          sync_interval_hours: 8,
          auto_sync_enabled: true,
          scheduled_job_id: "abc-123",
          next_run_at: "2026-03-23T08:00:00.000Z",
        });
      })
    );
    renderPage();
    await screen.findByRole("button", { name: "Save" });
    const input = screen.getByLabelText("Sync every");
    await userEvent.clear(input);
    await userEvent.type(input, "8");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(patchBody).toEqual({ sync_interval_hours: 8 }));
  });

  it("shows validation error when interval is below 6", async () => {
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: null,
          sync_interval_hours: 12,
          auto_sync_enabled: true,
          scheduled_job_id: null,
          next_run_at: null,
        })
      )
    );
    renderPage();
    await screen.findByRole("button", { name: "Save" });
    const input = screen.getByLabelText("Sync every");
    await userEvent.clear(input);
    await userEvent.type(input, "3");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Minimum interval is 6 hours");
  });

  it("shows confirm dialog when syncing within 4 hours of last sync", async () => {
    const recentSync = new Date(Date.now() - 30 * 60 * 1000).toISOString(); // 30 min ago
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: recentSync,
        })
      )
    );
    let syncCalled = false;
    server.use(
      http.post("/api/simplefin/sync", () => {
        syncCalled = true;
        return HttpResponse.json({ sync_id: 1, status: "processing" });
      })
    );

    vi.stubGlobal("confirm", () => false);
    renderPage();
    await screen.findByRole("button", { name: "Sync Now" });
    await userEvent.click(screen.getByRole("button", { name: "Sync Now" }));
    await waitFor(() => expect(syncCalled).toBe(false));
    vi.unstubAllGlobals();
  });

  it("proceeds with sync when user confirms the dialog", async () => {
    const recentSync = new Date(Date.now() - 30 * 60 * 1000).toISOString(); // 30 min ago
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: recentSync,
        })
      ),
      http.post("/api/simplefin/sync", () =>
        HttpResponse.json({ sync_id: 99, status: "processing" })
      ),
      http.get("/api/simplefin/sync/:id/progress", () =>
        HttpResponse.json({
          sync_id: 99,
          row_count: 0,
          enriched_rows: 0,
          skipped_duplicates: 0,
          status: "in-progress",
          complete: false,
        })
      )
    );

    vi.stubGlobal("confirm", () => true);
    renderPage();
    await screen.findByRole("button", { name: "Sync Now" });
    await userEvent.click(screen.getByRole("button", { name: "Sync Now" }));
    await screen.findByText("Sync Progress");
    vi.unstubAllGlobals();
  });

  it("skips confirm dialog when last sync was more than 4 hours ago", async () => {
    const oldSync = new Date(Date.now() - 5 * 60 * 60 * 1000).toISOString(); // 5 hours ago
    server.use(
      http.get("/api/simplefin/connection", () =>
        HttpResponse.json({
          connected: true,
          created_at: "2026-03-01T10:00:00",
          last_synced_at: oldSync,
        })
      ),
      http.post("/api/simplefin/sync", () =>
        HttpResponse.json({ sync_id: 55, status: "processing" })
      ),
      http.get("/api/simplefin/sync/:id/progress", () =>
        HttpResponse.json({
          sync_id: 55,
          row_count: 0,
          enriched_rows: 0,
          skipped_duplicates: 0,
          status: "in-progress",
          complete: false,
        })
      )
    );

    const confirmSpy = vi.fn(() => true);
    vi.stubGlobal("confirm", confirmSpy);
    renderPage();
    await screen.findByRole("button", { name: "Sync Now" });
    await userEvent.click(screen.getByRole("button", { name: "Sync Now" }));
    await screen.findByText("Sync Progress");
    expect(confirmSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});
