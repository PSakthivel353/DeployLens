"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ExternalLink, GitBranch, GitCommit } from "lucide-react";
import { InvestigationPanel } from "@/components/failures/InvestigationPanel";
import { LogViewer } from "@/components/failures/LogViewer";
import { CategoryBadge } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { FailureDetail, IncidentReportItem, InvestigationData } from "@/lib/types";

export default function FailureDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [detail, setDetail] = useState<FailureDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const [creatingReport, setCreatingReport] = useState(false);
  const [highlightedLine, setHighlightedLine] = useState<number | null>(null);

  const loadDetail = useCallback(async () => {
    try {
      const data = await apiFetch<FailureDetail>(`/failures/${params.id}`);
      setDetail(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load failure detail");
    }
  }, [params.id]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  async function handleRegenerate() {
    if (!detail) return;
    setRegenerating(true);
    try {
      const inv = await apiFetch<InvestigationData>(`/failures/${detail.id}/investigate`, {
        method: "POST",
      });
      setDetail({ ...detail, investigation: inv });
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to regenerate investigation");
    } finally {
      setRegenerating(false);
    }
  }

  async function handleCreateReport() {
    if (!detail) return;
    setCreatingReport(true);
    try {
      await apiFetch<IncidentReportItem>("/reports", {
        method: "POST",
        body: JSON.stringify({ failure_event_id: detail.id }),
      });
      router.push("/reports");
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to create incident report");
    } finally {
      setCreatingReport(false);
    }
  }

  function handleJumpToLine(lineNumber: number) {
    setHighlightedLine(lineNumber);
    const el = document.getElementById(`log-line-${lineNumber}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  if (error) return <div className="text-sm text-red-600">{error}</div>;
  if (!detail) return <div className="text-sm text-slate-500">Loading failure investigation...</div>;

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <Link href="/failures" className="text-xs text-slate-500 hover:text-slate-900">
              ← Back to Incidents
            </Link>
            <div className="mt-1 flex flex-wrap items-center gap-2.5">
              <h1 className="text-lg font-semibold text-slate-900">
                {detail.repository_name} · {detail.workflow_name} (#{detail.run_number})
              </h1>
              <CategoryBadge category={detail.category} label={detail.category_label} />
              <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                {Math.round(detail.classification_confidence * 100)}% match ({detail.matched_rule})
              </span>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-600">
              <span>Job: {detail.job_name}</span>
              <span className="inline-flex items-center gap-1">
                <GitBranch className="h-3.5 w-3.5" />
                {detail.branch}
              </span>
              <span className="inline-flex items-center gap-1 font-mono">
                <GitCommit className="h-3.5 w-3.5" />
                {detail.commit_sha.slice(0, 7)}
              </span>
              {detail.commit_message && <span>“{detail.commit_message}”</span>}
              <span>{new Date(detail.created_at).toLocaleString()}</span>
            </div>
          </div>

          {detail.html_url && (
            <a
              href={detail.html_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              View in GitHub
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>

        <div className="mt-4 grid gap-3 border-t border-slate-100 pt-4 text-xs md:grid-cols-3">
          <div>
            <span className="text-slate-500">Fingerprint Hash:</span>{" "}
            <span className="font-mono font-medium text-slate-900">
              {detail.fingerprint.fingerprint_hash.slice(0, 16)}
            </span>
          </div>
          <div>
            <span className="text-slate-500">Recurrence:</span>{" "}
            <span className="font-medium text-slate-900">
              {detail.fingerprint.occurrence_count} total occurrence(s) across{" "}
              {detail.fingerprint.affected_repos_count} repo(s)
            </span>
          </div>
          <div>
            <span className="text-slate-500">Rerun Status:</span>{" "}
            <span className="font-medium text-slate-900">
              {detail.rerun_succeeded === true
                ? "Subsequent rerun succeeded"
                : detail.rerun_succeeded === false
                ? "Subsequent rerun failed"
                : "Not rerun / unknown"}
            </span>
          </div>
        </div>
      </div>

      <InvestigationPanel
        investigation={detail.investigation}
        onRegenerate={handleRegenerate}
        regenerating={regenerating}
        onCreateReport={handleCreateReport}
        creatingReport={creatingReport}
        onJumpToLine={handleJumpToLine}
      />

      <LogViewer
        logText={detail.redacted_log_text}
        evidenceLines={detail.evidence_lines}
        redactionCount={detail.redaction_count}
        logTruncated={detail.log_truncated}
        logFetchStatus={detail.log_fetch_status}
        highlightedLine={highlightedLine}
      />

      {detail.similar_incidents.length > 0 && (
        <div className="rounded-lg border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-slate-900">
              Similar Incidents Sharing This Fingerprint ({detail.similar_incidents.length})
            </h2>
          </div>
          <div className="divide-y divide-slate-100">
            {detail.similar_incidents.map((sim) => (
              <Link
                key={sim.id}
                href={`/failures/${sim.id}`}
                className="flex items-center justify-between px-5 py-3 text-xs hover:bg-slate-50"
              >
                <div>
                  <span className="font-semibold text-slate-900">
                    {sim.repository_name} · {sim.workflow_name}
                  </span>
                  <div className="mt-0.5 text-slate-600">
                    Branch: {sim.branch} · Commit {sim.commit_sha.slice(0, 7)}
                  </div>
                </div>
                <span className="text-slate-500">
                  {new Date(sim.created_at).toLocaleString()}
                </span>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
