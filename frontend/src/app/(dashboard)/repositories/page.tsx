"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { FolderGit2 } from "lucide-react";
import { ConclusionBadge } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { RepositoryItem } from "@/lib/types";

export default function RepositoriesPage() {
  const [repos, setRepos] = useState<RepositoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<RepositoryItem[]>("/repositories")
      .then(setRepos)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Connected Repositories</h1>
        <p className="text-sm text-slate-600">
          Repository-level deployment health, workflow counts, and failure frequency.
        </p>
      </div>

      {loading ? (
        <div className="text-sm text-slate-500">Loading repositories...</div>
      ) : repos.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600">
          No repositories connected yet. Connect a GitHub App installation or seed demo data in
          Settings.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {repos.map((repo) => (
            <Link
              key={repo.id}
              href={`/repositories/${repo.id}`}
              className="rounded-lg border border-slate-200 bg-white p-5 transition-colors hover:border-slate-400"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FolderGit2 className="h-4 w-4 text-slate-500" />
                  <span className="text-sm font-semibold text-slate-900">{repo.full_name}</span>
                </div>
                {repo.is_mock && (
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-amber-800">
                    Mock
                  </span>
                )}
              </div>

              <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 text-center">
                <div>
                  <div className="text-base font-semibold text-slate-900">{repo.total_runs}</div>
                  <div className="text-[11px] text-slate-500">Runs</div>
                </div>
                <div>
                  <div className="text-base font-semibold text-red-600">{repo.failed_runs}</div>
                  <div className="text-[11px] text-slate-500">Failures</div>
                </div>
                <div>
                  <div className="text-base font-semibold text-slate-900">{repo.success_rate}%</div>
                  <div className="text-[11px] text-slate-500">Success</div>
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
                <span>Default: {repo.default_branch}</span>
                <ConclusionBadge conclusion={repo.last_conclusion} />
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
