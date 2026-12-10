"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { OrganizationSettings, ProcessingJobItem } from "@/lib/types";

interface GitHubStatus {
  configured: boolean;
  mock_mode: boolean;
  app_slug: string | null;
  installations_count: number;
  message: string;
}

export default function SettingsPage() {
  const [org, setOrg] = useState<OrganizationSettings | null>(null);
  const [ghStatus, setGhStatus] = useState<GitHubStatus | null>(null);
  const [jobs, setJobs] = useState<ProcessingJobItem[]>([]);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function loadAll() {
    const [o, gh, j] = await Promise.all([
      apiFetch<OrganizationSettings>("/organizations/current"),
      apiFetch<GitHubStatus>("/github/status"),
      apiFetch<ProcessingJobItem[]>("/jobs"),
    ]);
    setOrg(o);
    setGhStatus(gh);
    setJobs(j);
  }

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  async function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    if (!org) return;
    setSaving(true);
    setMessage(null);
    try {
      const updated = await apiFetch<OrganizationSettings>("/organizations/current", {
        method: "PATCH",
        body: JSON.stringify({
          name: org.name,
          ai_enabled: org.ai_enabled,
          log_retention_days: org.log_retention_days,
        }),
      });
      setOrg(updated);
      setMessage("Organization settings updated.");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Failed to save settings");
    } finally {
      setSaving(false);
    }
  }

  async function handleSeedMock() {
    setMessage(null);
    try {
      const res = await apiFetch<{ repositories_created: number; runs_created: number }>(
        "/organizations/current/seed-mock",
        { method: "POST" }
      );
      setMessage(
        `Mock data check complete: ${res.repositories_created} repos, ${res.runs_created} runs created.`
      );
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Mock seeding failed");
    }
  }

  async function handleRetryJob(jobId: string) {
    try {
      await apiFetch(`/jobs/${jobId}/retry`, { method: "POST" });
      await loadAll();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Retry failed");
    }
  }

  if (!org) return <div className="text-sm text-slate-500">Loading settings...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Organization & Integration Settings</h1>
        <p className="text-sm text-slate-600">
          Manage AI privacy controls, log retention, GitHub App status, and background job recovery.
        </p>
      </div>

      {message && (
        <div className="rounded-md border border-slate-300 bg-white px-4 py-2.5 text-xs text-slate-800">
          {message}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={handleSaveSettings}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5"
        >
          <h2 className="text-sm font-semibold text-slate-900">Privacy & Retention Controls</h2>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Organization Name
            </label>
            <input
              type="text"
              value={org.name}
              onChange={(e) => setOrg({ ...org, name: e.target.value })}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Log Retention (days)
            </label>
            <input
              type="number"
              min={1}
              max={365}
              value={org.log_retention_days}
              onChange={(e) =>
                setOrg({ ...org, log_retention_days: Number(e.target.value) || 30 })
              }
              className="w-32 rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5">
            <label className="flex items-start gap-2.5">
              <input
                type="checkbox"
                checked={org.ai_enabled}
                onChange={(e) => setOrg({ ...org, ai_enabled: e.target.checked })}
                className="mt-0.5"
              />
              <span className="text-xs text-slate-800">
                <strong className="block text-slate-900">
                  Enable AI-Powered Failure Investigation (Provider: {org.llm_provider})
                </strong>
                {org.ai_data_notice}
              </span>
            </label>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </form>

        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">GitHub App Integration</h2>
          {ghStatus && (
            <div className="space-y-2 text-xs text-slate-700">
              <div>
                <span className="font-medium">Mode:</span>{" "}
                {ghStatus.configured ? "Live GitHub App" : "Mock / Demo Mode"}
              </div>
              <div>
                <span className="font-medium">Connected Installations:</span>{" "}
                {ghStatus.installations_count}
              </div>
              <p className="rounded-md border border-slate-200 bg-slate-50 p-3 text-slate-600">
                {ghStatus.message}
              </p>
              {ghStatus.mock_mode && (
                <button
                  type="button"
                  onClick={handleSeedMock}
                  className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
                >
                  Seed Sample Failure Data
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Background Processing Jobs</h2>
        </div>
        {jobs.length === 0 ? (
          <div className="p-5 text-xs text-slate-500">No webhook processing jobs recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Task</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Attempts</th>
                  <th className="px-4 py-2.5 font-medium">Error</th>
                  <th className="px-4 py-2.5 font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {jobs.map((job) => (
                  <tr key={job.id}>
                    <td className="px-4 py-2.5 font-mono">{job.task_name}</td>
                    <td className="px-4 py-2.5 capitalize">{job.status}</td>
                    <td className="px-4 py-2.5">{job.attempts}</td>
                    <td className="max-w-xs truncate px-4 py-2.5 font-mono text-red-600">
                      {job.last_error || "—"}
                    </td>
                    <td className="px-4 py-2.5">
                      {job.status === "failed" && (
                        <button
                          onClick={() => handleRetryJob(job.id)}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-50"
                        >
                          <RefreshCw className="h-3 w-3" />
                          Retry
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
