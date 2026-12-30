import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  dashboardGet: vi.fn(),
  logsList: vi.fn(),
  logsCount: vi.fn(),
  schedulerStatus: vi.fn(),
  schedulerRunNow: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  dashboardApi: { get: mocks.dashboardGet },
  logsApi: { list: mocks.logsList, count: mocks.logsCount },
  schedulerApi: { status: mocks.schedulerStatus, runNow: mocks.schedulerRunNow },
}));

import { DashboardPage } from "./Dashboard";

function renderDashboard() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <DashboardPage />
    </QueryClientProvider>
  );
  return queryClient;
}

describe("DashboardPage Run Now button", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.dashboardGet.mockResolvedValue({
      connected: false,
      daemon_version: null,
      error: null,
      total_torrents: 0,
      matching_torrents: 0,
      moves_today: 0,
      moves_all_time: 0,
    });
    mocks.logsList.mockResolvedValue([]);
    mocks.logsCount.mockResolvedValue({ total: 0 });
    mocks.schedulerStatus.mockResolvedValue({
      last_run_at: null,
      next_run_at: null,
      interval_seconds: 300,
    });
    mocks.schedulerRunNow.mockResolvedValue({ status: "triggered" });
  });

  it("triggers the poll cycle and invalidates the scheduler status on success", async () => {
    renderDashboard();
    const button = screen.getByRole("button", { name: /run now/i });

    await userEvent.click(button);

    await waitFor(() => expect(mocks.schedulerRunNow).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByText("Poll cycle triggered.")).toBeInTheDocument());
    // Invalidation refetches the active scheduler-status query right away.
    await waitFor(() => expect(mocks.schedulerStatus).toHaveBeenCalledTimes(2));
  });

  it("disables the button while a trigger is in flight", async () => {
    let resolveRun: () => void = () => {};
    mocks.schedulerRunNow.mockReturnValueOnce(new Promise<void>((r) => (resolveRun = r)));

    renderDashboard();
    const button = screen.getByRole("button", { name: /run now/i });

    await userEvent.click(button);

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /triggering…/i })).toBeDisabled()
    );

    resolveRun();
    await waitFor(() => expect(screen.getByRole("button", { name: /run now/i })).toBeEnabled());
  });

  it("shows failure feedback when the trigger errors", async () => {
    mocks.schedulerRunNow.mockRejectedValueOnce(new Error("500 boom"));

    renderDashboard();
    await userEvent.click(screen.getByRole("button", { name: /run now/i }));

    await waitFor(() => expect(screen.getByText("Failed to trigger.")).toBeInTheDocument());
  });
});
