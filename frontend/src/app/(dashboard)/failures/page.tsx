"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CategoryBadge } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { FailureSummaryItem, FingerprintSummary } from "@/lib/types";

export default function FailuresPage() {
  const [fingerprints, setFingerprints] = useState<FingerprintSummary[]>([]);
  const [failures, setFailures] = useState<FailureSummaryItem[]>([]);
  const [selectedFingerprintId, setSelectedFingerprintId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiFetch<FingerprintSummary[]>("/fingerprints"),
      apiFetch<FailureSummaryItem[]>("/failures"),
    ])
      .then(([fps, fls]) => {
        setFingerprints(fps);
        setFailures(fls);
      })
      .finally(() => setLoading(false));
  }, []);

  const visibleFailures = selectedFingerprintId
    ? failures.filter((f) => f.fingerprint_id === selectedFingerprintId)
    : failures;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">
          Recurring Incidents & Error Fingerprints
        </h1>
        <p className="text-sm text-slate-600">
          Normalized error signatures grouped across workflow runs and repositories.
        </p>
      </div>

      {loading ? (
        <div className="text-sm text-slate-500">Loading recurring failure patterns...</div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="space-y-3 lg:col-span-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Error Fingerprints</h2>
              {selectedFingerprintId && (
                <button
                  onClick={() => setSelectedFingerprintId(null)}
                  className="text-xs text-slate-600 underline"
                >
                  Clear filter
                </button>
              )}
            </div>
            <div className="space-y-2.5">
              {fingerprints.map((fp) => {
                const active = selectedFingerprintId === fp.id;
                return (
                  <button
                    key={fp.id}
                    onClick={() =>
                      setSelectedFingerprintId(active ? null : fp.id)
                    }
                    className={`w-full rounded-lg border p-3.5 text-left transition-colors ${
                      active
                        ? "border-slate-900 bg-slate-900/5"
                        : "border-slate-200 bg-white hover:border-slate-300"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <CategoryBadge category={fp.category} label={fp.category_label} />
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
                        {fp.occurrence_count}x
                      </span>
                    </div>
                    <p className="mt-2 line-clamp-2 font-mono text-xs text-slate-800">
                      {fp.sample_message}
                    </p>
                    <div className="mt-2 text-[11px] text-slate-500">
                      {fp.affected_repos_count} repo(s) · Last seen{" "}
                      {new Date(fp.last_seen_at).toLocaleDateString()}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="space-y-3 lg:col-span-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Failure Events ({visibleFailures.length})
            </h2>
            <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
              {visibleFailures.map((f) => (
                <Link
                  key={f.id}
                  href={`/failures/${f.id}`}
                  className="block p-4 transition-colors hover:bg-slate-50"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-900">
                      {f.repository_name} · {f.workflow_name}
                    </span>
                    <CategoryBadge category={f.category} label={f.category_label} />
                  </div>
                  <p className="mt-1.5 font-mono text-xs text-slate-700">{f.error_summary}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                    <span>Job: {f.job_name}</span>
                    <span>Branch: {f.branch}</span>
                    <span>Commit: {f.commit_sha.slice(0, 7)}</span>
                    <span>Fingerprint: {f.fingerprint_hash.slice(0, 10)}</span>
                    {f.rerun_succeeded === true && (
                      <span className="font-medium text-emerald-700">Rerun succeeded</span>
                    )}
                  </div>
                </Link>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
