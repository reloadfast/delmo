import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { type Column, Table } from "../components/ui/Table";
import { Badge } from "../components/ui/Badge";
import { Card, CardHeader, CardTitle } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";
import {
  dashboardApi,
  logsApi,
  schedulerApi,
  type DashboardStats,
  type MoveLog,
  type SchedulerStatus,
} from "../lib/api";

const PAGE_SIZE = 10;

// ── Helpers ───────────────────────────────────────────────────────────────────

const EM_DASH = "—";

/** Render a UTC ISO timestamp as local time; em-dash for null/invalid values. */
function formatPollTime(value: string | null | undefined): string {
  if (!value) return EM_DASH;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? EM_DASH : date.toLocaleTimeString();
}

/** Human countdown to a UTC ISO timestamp ("in ~4m"), relative to now. */
function formatCountdown(value: string | null | undefined): string | null {
  if (!value) return null;
  const target = new Date(value).getTime();
  if (Number.isNaN(target)) return null;
  const ms = target - Date.now();
  if (ms <= 0) return "now";
  const minutes = Math.round(ms / 60_000);
  if (minutes < 60) return `in ~${minutes}m`;
  return `in ~${Math.round(minutes / 60)}h`;
}

// ── Sub-components ────────────────────────────────────────────────────────────

function ConnectionWidget({
  stats,
  loading,
}: {
  stats: DashboardStats | undefined;
  loading: boolean;
}) {
  if (loading) return <Skeleton className="h-14" />;

  const connected = stats?.connected ?? false;
  const label = connected
    ? `Connected · Deluge ${stats?.daemon_version ?? "unknown"}`
    : (stats?.error ?? "Not connected");

  return (
    <div className="flex items-center gap-3 px-5 py-3 rounded-xl border border-border bg-surface">
      <span
        className={`h-3 w-3 rounded-full shrink-0 ${
          connected ? "bg-accent-positive" : "bg-accent-danger"
        }`}
      />
      <span
        className={`text-sm font-medium ${connected ? "text-text-primary" : "text-accent-danger"}`}
      >
        {label}
      </span>
    </div>
  );
}

function SchedulerPollStatus({ status }: { status: SchedulerStatus | undefined }) {
  const last = formatPollTime(status?.last_run_at);
  const next = formatPollTime(status?.next_run_at);
  const countdown = formatCountdown(status?.next_run_at);

  return (
    <p className="text-xs text-text-secondary">
      Last poll: {last} · Next poll: {next}
      {countdown ? ` (${countdown})` : ""}
    </p>
  );
}

/** Manual poll-cycle trigger; mirrors the Settings-page Run Now button. */
function RunNowButton() {
  const qc = useQueryClient();
  const [feedback, setFeedback] = useState("");

  const runNowMutation = useMutation({
    mutationFn: schedulerApi.runNow,
    onSuccess: () => {
      // Refresh the status line immediately instead of waiting for the 30s refetch.
      qc.invalidateQueries({ queryKey: ["scheduler-status"] });
      setFeedback("Poll cycle triggered.");
      setTimeout(() => setFeedback(""), 3000);
    },
    onError: () => {
      setFeedback("Failed to trigger.");
      setTimeout(() => setFeedback(""), 3000);
    },
  });

  return (
    <div className="flex items-center gap-3">
      <button
        onClick={() => runNowMutation.mutate()}
        disabled={runNowMutation.isPending}
        className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border border-border text-text-primary hover:bg-surface-hover disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
      >
        <Play size={14} />
        {runNowMutation.isPending ? "Triggering…" : "Run Now"}
      </button>
      {feedback && <span className="text-xs text-text-secondary">{feedback}</span>}
    </div>
  );
}

function StatCard({
  label,
  value,
  loading,
}: {
  label: string;
  value: number | string;
  loading: boolean;
}) {
  return (
    <Card>
      {loading ? (
        <>
          <Skeleton className="h-4 w-24 mb-3" />
          <Skeleton className="h-8 w-16" />
        </>
      ) : (
        <>
          <p className="text-xs font-medium text-text-secondary uppercase tracking-wide mb-1">
            {label}
          </p>
          <p className="text-3xl font-bold text-text-primary">{value}</p>
        </>
      )}
    </Card>
  );
}

const LOG_COLUMNS: Column<MoveLog>[] = [
  {
    key: "torrent_name",
    header: "Torrent",
    render: (r) => <span className="font-medium truncate max-w-xs block">{r.torrent_name}</span>,
  },
  {
    key: "rule_name",
    header: "Rule",
    render: (r) => <span className="text-text-secondary">{r.rule_name ?? "—"}</span>,
  },
  {
    key: "destination_path",
    header: "Destination",
    render: (r) => (
      <span className="font-mono text-xs text-text-secondary">{r.destination_path}</span>
    ),
  },
  {
    key: "status",
    header: "Status",
    render: (r) => (
      <Badge
        variant={r.status === "success" ? "positive" : r.status === "error" ? "danger" : "neutral"}
      >
        {r.status}
      </Badge>
    ),
  },
  {
    key: "created_at",
    header: "When",
    render: (r) => (
      <span className="text-text-secondary text-xs">{new Date(r.created_at).toLocaleString()}</span>
    ),
  },
];

// ── Page ─────────────────────────────────────────────────────────────────────

export function DashboardPage() {
  const [page, setPage] = useState(1);

  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: dashboardApi.get,
    refetchInterval: 30_000,
  });

  const { data: logs = [], isLoading: logsLoading } = useQuery({
    queryKey: ["logs", page],
    queryFn: () => logsApi.list(PAGE_SIZE, (page - 1) * PAGE_SIZE),
    refetchInterval: 30_000,
  });

  const { data: countData } = useQuery({
    queryKey: ["logs-count"],
    queryFn: () => logsApi.count(),
    refetchInterval: 30_000,
  });

  const { data: schedStatus } = useQuery({
    queryKey: ["scheduler-status"],
    queryFn: schedulerApi.status,
    refetchInterval: 30_000,
  });

  const total = countData?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const from = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const to = Math.min(page * PAGE_SIZE, total);

  const na = "—";

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <ConnectionWidget stats={stats} loading={statsLoading} />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SchedulerPollStatus status={schedStatus} />
          <RunNowButton />
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Total Torrents"
          value={stats?.total_torrents ?? na}
          loading={statsLoading}
        />
        <StatCard
          label="Matching Rules"
          value={stats?.matching_torrents ?? na}
          loading={statsLoading}
        />
        <StatCard label="Moves Today" value={stats?.moves_today ?? 0} loading={statsLoading} />
        <StatCard
          label="Moves All Time"
          value={stats?.moves_all_time ?? 0}
          loading={statsLoading}
        />
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <CardTitle>Recent Moves</CardTitle>
            {total > 0 && (
              <span className="text-xs text-text-secondary">
                {from}–{to} of {total}
              </span>
            )}
          </div>
        </CardHeader>
        {logsLoading ? (
          <Skeleton className="h-32" />
        ) : (
          <>
            <Table
              columns={LOG_COLUMNS}
              rows={logs}
              keyFn={(r) => String(r.id)}
              emptyMessage="No moves recorded yet."
            />
            {totalPages > 1 && (
              <div className="flex items-center justify-end gap-2 pt-3 border-t border-border mt-3">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="px-3 py-1 text-xs rounded-lg border border-border bg-surface text-text-primary disabled:opacity-40 hover:bg-background transition-colors"
                >
                  Prev
                </button>
                <span className="text-xs text-text-secondary">
                  Page {page} of {totalPages}
                </span>
                <button
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                  className="px-3 py-1 text-xs rounded-lg border border-border bg-surface text-text-primary disabled:opacity-40 hover:bg-background transition-colors"
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
