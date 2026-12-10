"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { CategoryBreakdownChart, TrendsChart } from "@/components/charts/OverviewCharts";
import { CategoryBadge, StatCard } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { DashboardOverview } from "@/lib/types";

export default function OverviewPage() {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DashboardOverview>("/dashboard/overview")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load overview"));
  }, []);

  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error}
      </div>
    );
  }

  if (!data) {
    return <div className="text-sm text-slate-500">Loading failure intelligence overview...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Deployment Failure Overview</h1>
          <p className="text-sm text-slate-600">
            Execution health, recurring error patterns, and failure classifications across connected repositories.
          </p>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total Workflow Runs"
          value={data.total_runs}
          icon={<Activity className="h-4 w-4" />}
        />
        <StatCard
          label="Successful Runs"
          value={data.successful_runs}
          icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
        />
        <StatCard
          label="Failed Runs"
          value={data.failed_runs}
          icon={<XCircle className="h-4 w-4 text-red-600" />}
        />
        <StatCard
          label="Success Rate"
          value={`${data.success_rate}%`}
          hint={`${data.cancelled_runs} cancelled`}
          icon={<AlertTriangle className="h-4 w-4 text-amber-600" />}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="mb-1 text-sm font-semibold text-slate-900">Workflow Trends (14 Days)</h2>
          <p className="mb-4 text-xs text-slate-500">Daily successful vs failed workflow runs</p>
          <TrendsChart data={data.trends} />
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="mb-1 text-sm font-semibold text-slate-900">
            Frequent Failure Categories
          </h2>
          <p className="mb-4 text-xs text-slate-500">
            Deterministic classification breakdown across recorded failures
          </p>
          <CategoryBreakdownChart data={data.category_counts} />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-slate-900">Recent Failures</h2>
            <Link href="/history" className="text-xs font-medium text-slate-600 hover:text-slate-900">
              View all runs →
            </Link>
          </div>
          <div className="divide-y divide-slate-100">
            {data.recent_failures.length === 0 ? (
              <div className="p-5 text-sm text-slate-500">No failures recorded yet.</div>
            ) : (
              data.recent_failures.map((f) => (
                <Link
                  key={f.id}
                  href={`/failures/${f.id}`}
                  className="block px-5 py-3.5 transition-colors hover:bg-slate-50"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-900">
                      {f.repository_name} · {f.workflow_name}
                    </span>
                    <CategoryBadge category={f.category} label={f.category_label} />
                  </div>
                  <p className="mt-1 truncate font-mono text-xs text-slate-600">
                    {f.error_summary}
                  </p>
                  <div className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-500">
                    <span>Branch: {f.branch}</span>
                    <span>Commit: {f.commit_sha.slice(0, 7)}</span>
                    <span>Seen {f.occurrence_count}x</span>
                  </div>
                </Link>
              ))
            )}
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-slate-900">Recurring Error Patterns</h2>
            <Link href="/failures" className="text-xs font-medium text-slate-600 hover:text-slate-900">
              All fingerprints →
            </Link>
          </div>
          <div className="divide-y divide-slate-100">
            {data.recurring_fingerprints.length === 0 ? (
              <div className="p-5 text-sm text-slate-500">No error fingerprints generated yet.</div>
            ) : (
              data.recurring_fingerprints.map((fp) => (
                <div key={fp.id} className="px-5 py-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <CategoryBadge category={fp.category} label={fp.category_label} />
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
                      {fp.occurrence_count} occurrence{fp.occurrence_count === 1 ? "" : "s"}
                    </span>
                  </div>
                  <p className="mt-1.5 truncate font-mono text-xs text-slate-700">
                    {fp.sample_message}
                  </p>
                  <div className="mt-1 text-[11px] text-slate-500">
                    Hash {fp.fingerprint_hash.slice(0, 12)} · {fp.affected_repos_count} repo(s) ·
                    Last seen {new Date(fp.last_seen_at).toLocaleString()}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
