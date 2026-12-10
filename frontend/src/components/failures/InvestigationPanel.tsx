"use client";

import { AlertCircle, CheckCircle2, FileText, HelpCircle, RefreshCw } from "lucide-react";
import { ConfidenceBadge } from "@/components/ui/Badges";
import type { InvestigationData } from "@/lib/types";

export function InvestigationPanel({
  investigation,
  onRegenerate,
  regenerating,
  onCreateReport,
  creatingReport,
  onJumpToLine,
}: {
  investigation: InvestigationData | null;
  onRegenerate: () => void;
  regenerating: boolean;
  onCreateReport: () => void;
  creatingReport: boolean;
  onJumpToLine: (lineNumber: number) => void;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h3 className="text-base font-semibold text-slate-900">AI Failure Investigation</h3>
            {investigation && investigation.status === "completed" && (
              <ConfidenceBadge level={investigation.confidence_level} />
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {investigation
              ? `Provider: ${investigation.provider_name} (${investigation.model_name}) · Status: ${investigation.status}`
              : "No investigation generated yet."}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={onRegenerate}
            disabled={regenerating}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${regenerating ? "animate-spin" : ""}`} />
            {regenerating ? "Investigating..." : "Regenerate"}
          </button>
          <button
            onClick={onCreateReport}
            disabled={creatingReport}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <FileText className="h-3.5 w-3.5" />
            {creatingReport ? "Generating..." : "Create Incident Report"}
          </button>
        </div>
      </div>

      {!investigation ? (
        <div className="py-6 text-sm text-slate-600">
          AI investigation has not been run for this failure yet. Click{" "}
          <span className="font-medium">Regenerate</span> if AI investigation is enabled in
          Organization Settings.
        </div>
      ) : investigation.status !== "completed" ? (
        <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <div className="font-medium">{investigation.summary}</div>
          <p className="mt-1 text-xs">{investigation.most_likely_cause}</p>
          {investigation.error_message && (
            <p className="mt-2 font-mono text-xs text-amber-800">{investigation.error_message}</p>
          )}
        </div>
      ) : (
        <div className="mt-4 space-y-5 text-sm">
          {investigation.insufficient_evidence && (
            <div className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                <strong>Insufficient Evidence:</strong> Captured logs lack enough diagnostic
                detail for a high-confidence diagnosis. Review raw steps or enable debug
                logging before rerunning.
              </span>
            </div>
          )}

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Summary
            </h4>
            <p className="mt-1 text-slate-800">{investigation.summary}</p>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-md border border-emerald-200 bg-emerald-50/50 p-3.5">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-emerald-900">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Confirmed Facts (Observed in Logs)
              </h4>
              <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs text-slate-800">
                {investigation.confirmed_facts.map((fact, idx) => (
                  <li key={idx}>{fact}</li>
                ))}
              </ul>
            </div>

            <div className="rounded-md border border-amber-200 bg-amber-50/50 p-3.5">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-amber-900">
                <HelpCircle className="h-3.5 w-3.5" />
                Most Likely Cause & Hypotheses (Unconfirmed)
              </h4>
              <p className="mt-2 text-xs font-medium text-slate-900">
                {investigation.most_likely_cause}
              </p>
              {investigation.hypotheses.length > 0 && (
                <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-slate-700">
                  {investigation.hypotheses.map((h, idx) => (
                    <li key={idx}>{h}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {investigation.supporting_evidence.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Supporting Log Evidence
              </h4>
              <div className="mt-2 space-y-1.5">
                {investigation.supporting_evidence.map((ev, idx) => (
                  <div
                    key={idx}
                    className="flex items-start justify-between gap-3 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                  >
                    <div className="font-mono text-slate-800">
                      <span className="font-semibold text-slate-600">L{ev.line_number}:</span>{" "}
                      {ev.excerpt}
                    </div>
                    <button
                      onClick={() => onJumpToLine(ev.line_number)}
                      className="shrink-0 font-medium text-slate-700 underline hover:text-slate-900"
                    >
                      Jump to line
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Recommended Debugging Steps
              </h4>
              <ol className="mt-2 list-decimal space-y-1.5 pl-4 text-xs text-slate-800">
                {investigation.recommended_steps.map((step, idx) => (
                  <li key={idx}>{step}</li>
                ))}
              </ol>
            </div>
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Alternative Possible Causes
              </h4>
              <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs text-slate-700">
                {investigation.alternative_causes.map((alt, idx) => (
                  <li key={idx}>{alt}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Historical Context
              </h4>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-700">
                {investigation.historical_context.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Recent Changes Since Last Success (Correlation ≠ Causation)
              </h4>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-700">
                {investigation.recent_changes.map((chg, idx) => (
                  <li key={idx}>{chg}</li>
                ))}
              </ul>
            </div>
          </div>

          <p className="border-t border-slate-200 pt-3 text-[11px] text-slate-500">
            Disclaimer: AI-generated explanations are diagnostic hypotheses derived from redacted
            log evidence and may be incorrect. Always verify against original logs before making
            production changes.
          </p>
        </div>
      )}
    </div>
  );
}
