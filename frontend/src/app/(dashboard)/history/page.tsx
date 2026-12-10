"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { CategoryBadge, ConclusionBadge } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { RepositoryItem, WorkflowRunItem } from "@/lib/types";

const CATEGORIES = [
  { value: "", label: "All Categories" },
  { value: "build_failure", label: "Build Failure" },
  { value: "test_failure", label: "Test Failure" },
  { value: "docker_container_failure", label: "Docker & Container" },
  { value: "deployment_config_failure", label: "Deployment Config" },
  { value: "env_credential_issue", label: "Env & Credentials" },
  { value: "dependency_installation_failure", label: "Dependency Install" },
  { value: "database_migration_failure", label: "DB Migration" },
  { value: "network_connectivity_failure", label: "Network & Connectivity" },
  { value: "infrastructure_resource_failure", label: "Infra & Resource" },
  { value: "k8s_healthcheck_readiness_failure", label: "K8s Readiness" },
  { value: "unknown_unclassified", label: "Unknown" },
];

export default function HistoryPage() {
  const [runs, setRuns] = useState<WorkflowRunItem[]>([]);
  const [repos, setRepos] = useState<RepositoryItem[]>([]);
  const [search, setSearch] = useState("");
  const [repositoryId, setRepositoryId] = useState("");
  const [branch, setBranch] = useState("");
  const [conclusion, setConclusion] = useState("");
  const [category, setCategory] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [compareIds, setCompareIds] = useState<string[]>([]);

  const loadRuns = useCallback(async () => {
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (repositoryId) params.set("repository_id", repositoryId);
    if (branch) params.set("branch", branch);
    if (conclusion) params.set("conclusion", conclusion);
    if (category) params.set("category", category);
    if (dateFrom) params.set("date_from", dateFrom);
    const data = await apiFetch<WorkflowRunItem[]>(`/runs?${params.toString()}`);
    setRuns(data);
  }, [search, repositoryId, branch, conclusion, category, dateFrom]);

  useEffect(() => {
    apiFetch<RepositoryItem[]>("/repositories").then(setRepos).catch(() => {});
  }, []);

  useEffect(() => {
    loadRuns().catch(() => {});
  }, [loadRuns]);

  function toggleCompare(runId: string) {
    setCompareIds((prev) =>
      prev.includes(runId)
        ? prev.filter((id) => id !== runId)
        : prev.length < 2
        ? [...prev, runId]
        : [prev[1], runId]
    );
  }

  const comparedRuns = runs.filter((r) => compareIds.includes(r.id));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Workflow Run History</h1>
        <p className="text-sm text-slate-600">
          Search and filter runs across repositories, branches, conclusions, categories, and dates.
        </p>
      </div>

      <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-6">
        <input
          type="text"
          placeholder="Search workflow, commit..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
        />
        <select
          value={repositoryId}
          onChange={(e) => setRepositoryId(e.target.value)}
          className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
        >
          <option value="">All Repositories</option>
          {repos.map((r) => (
            <option key={r.id} value={r.id}>
              {r.full_name}
            </option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Branch filter..."
          value={branch}
          onChange={(e) => setBranch(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
        />
        <select
          value={conclusion}
          onChange={(e) => setConclusion(e.target.value)}
          className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
        >
          <option value="">All Conclusions</option>
          <option value="success">Success</option>
          <option value="failure">Failure</option>
          <option value="cancelled">Cancelled</option>
          <option value="timed_out">Timed Out</option>
        </select>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
        >
          {CATEGORIES.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
        />
      </div>

      {comparedRuns.length === 2 && (
        <div className="rounded-lg border border-slate-300 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Side-by-Side Run Comparison
            </h2>
            <button
              onClick={() => setCompareIds([])}
              className="text-xs text-slate-600 underline"
            >
              Clear comparison
            </button>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            {comparedRuns.map((cr) => (
              <div key={cr.id} className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="font-semibold text-slate-900">
                  {cr.repository_name} · #{cr.run_number} ({cr.workflow_name})
                </div>
                <div className="mt-1 text-slate-600">
                  Branch: {cr.branch} · Commit {cr.commit_sha.slice(0, 7)}
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <ConclusionBadge conclusion={cr.conclusion} />
                  {cr.failure_category && (
                    <CategoryBadge
                      category={cr.failure_category}
                      label={cr.failure_category_label || undefined}
                    />
                  )}
                </div>
                <div className="mt-2 font-mono text-[11px] text-slate-600">
                  Fingerprint: {cr.fingerprint_hash ? cr.fingerprint_hash.slice(0, 16) : "N/A"}
                </div>
              </div>
            ))}
          </div>
          {comparedRuns[0].fingerprint_hash &&
            comparedRuns[0].fingerprint_hash === comparedRuns[1].fingerprint_hash && (
              <p className="mt-3 text-xs font-medium text-amber-800">
                Both runs share the same normalized error fingerprint (
                {comparedRuns[0].fingerprint_hash.slice(0, 12)}).
              </p>
            )}
        </div>
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
            <tr>
              <th className="px-4 py-2.5 font-medium">Compare</th>
              <th className="px-4 py-2.5 font-medium">Repository & Workflow</th>
              <th className="px-4 py-2.5 font-medium">Branch / Commit</th>
              <th className="px-4 py-2.5 font-medium">Conclusion</th>
              <th className="px-4 py-2.5 font-medium">Category</th>
              <th className="px-4 py-2.5 font-medium">Date</th>
              <th className="px-4 py-2.5 font-medium">Investigation</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {runs.map((run) => (
              <tr key={run.id} className="hover:bg-slate-50">
                <td className="px-4 py-2.5">
                  <input
                    type="checkbox"
                    checked={compareIds.includes(run.id)}
                    onChange={() => toggleCompare(run.id)}
                    aria-label={`Compare run ${run.run_number}`}
                  />
                </td>
                <td className="px-4 py-2.5">
                  <div className="font-semibold text-slate-900">{run.repository_name}</div>
                  <div className="text-slate-600">
                    {run.workflow_name} #{run.run_number}
                  </div>
                </td>
                <td className="px-4 py-2.5 text-slate-600">
                  <div>{run.branch}</div>
                  <div className="font-mono text-[11px]">{run.commit_sha.slice(0, 7)}</div>
                </td>
                <td className="px-4 py-2.5">
                  <ConclusionBadge conclusion={run.conclusion} />
                </td>
                <td className="px-4 py-2.5">
                  {run.failure_category ? (
                    <CategoryBadge
                      category={run.failure_category}
                      label={run.failure_category_label || undefined}
                    />
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-slate-500">
                  {new Date(run.created_at).toLocaleString()}
                </td>
                <td className="px-4 py-2.5">
                  {run.failure_id ? (
                    <Link
                      href={`/failures/${run.failure_id}`}
                      className="font-medium text-slate-900 underline"
                    >
                      Open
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
  );
}
