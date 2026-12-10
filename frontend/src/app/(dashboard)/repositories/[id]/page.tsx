"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CategoryBadge, ConclusionBadge, StatCard } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { FailureSummaryItem, RepositoryItem, WorkflowRunItem } from "@/lib/types";

interface RepoDetailResponse {
  repository: RepositoryItem;
  recent_runs: WorkflowRunItem[];
  recent_failures: FailureSummaryItem[];
}

export default function RepositoryDetailPage() {
  const params = useParams<{ id: string }>();
  const [detail, setDetail] = useState<RepoDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<RepoDetailResponse>(`/repositories/${params.id}`)
      .then(setDetail)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load repository"));
  }, [params.id]);

  if (error) return <div className="text-sm text-red-600">{error}</div>;
  if (!detail) return <div className="text-sm text-slate-500">Loading repository details...</div>;

  const { repository, recent_runs, recent_failures } = detail;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/repositories" className="text-xs text-slate-500 hover:text-slate-900">
          ← Back to Repositories
        </Link>
        <h1 className="mt-1 text-xl font-semibold text-slate-900">{repository.full_name}</h1>
        <p className="text-xs text-slate-500">Default branch: {repository.default_branch}</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Total Workflow Runs" value={repository.total_runs} />
        <StatCard label="Failed Runs" value={repository.failed_runs} />
        <StatCard label="Success Rate" value={`${repository.success_rate}%`} />
      </div>

      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Recent Failure Investigations</h2>
        </div>
        <div className="divide-y divide-slate-100">
          {recent_failures.length === 0 ? (
            <div className="p-5 text-sm text-slate-500">No failures recorded for this repo.</div>
          ) : (
            recent_failures.map((f) => (
              <Link
                key={f.id}
                href={`/failures/${f.id}`}
                className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 hover:bg-slate-50"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-slate-900">
                      {f.workflow_name} / {f.job_name}
                    </span>
                    <CategoryBadge category={f.category} label={f.category_label} />
                  </div>
                  <p className="mt-1 truncate font-mono text-xs text-slate-600">{f.error_summary}</p>
                </div>
                <div className="text-right text-xs text-slate-500">
                  <div>{f.branch}</div>
                  <div>{new Date(f.created_at).toLocaleString()}</div>
                </div>
              </Link>
            ))
          )}
        </div>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Recent Workflow Activity</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2.5 font-medium">Run</th>
                <th className="px-4 py-2.5 font-medium">Workflow</th>
                <th className="px-4 py-2.5 font-medium">Branch / Commit</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recent_runs.map((run) => (
                <tr key={run.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-mono">#{run.run_number}</td>
                  <td className="px-4 py-2.5 font-medium text-slate-900">{run.workflow_name}</td>
                  <td className="px-4 py-2.5 text-slate-600">
                    {run.branch} · <span className="font-mono">{run.commit_sha.slice(0, 7)}</span>
                  </td>
                  <td className="px-4 py-2.5">
                    <ConclusionBadge conclusion={run.conclusion} />
                  </td>
                  <td className="px-4 py-2.5">
                    {run.failure_id ? (
                      <Link
                        href={`/failures/${run.failure_id}`}
                        className="font-medium text-slate-900 underline"
                      >
                        Investigate
                      </Link>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
