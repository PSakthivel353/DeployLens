"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { apiFetch, getReportDownloadUrl } from "@/lib/api";
import type { IncidentReportItem } from "@/lib/types";

export default function ReportsPage() {
  const [reports, setReports] = useState<IncidentReportItem[]>([]);
  const [selected, setSelected] = useState<IncidentReportItem | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<IncidentReportItem[]>("/reports")
      .then((items) => {
        setReports(items);
        if (items[0]) setSelected(items[0]);
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Incident Reports</h1>
        <p className="text-sm text-slate-600">
          Structured post-failure reports ready to export as Markdown or PDF.
        </p>
      </div>

      {loading ? (
        <div className="text-sm text-slate-500">Loading incident reports...</div>
      ) : reports.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600">
          No incident reports created yet. Open any{" "}
          <Link href="/failures" className="font-medium text-slate-900 underline">
            failure investigation
          </Link>{" "}
          and click <strong>Create Incident Report</strong>.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-2">
            {reports.map((rep) => (
              <button
                key={rep.id}
                onClick={() => setSelected(rep)}
                className={`w-full rounded-lg border p-3.5 text-left transition-colors ${
                  selected?.id === rep.id
                    ? "border-slate-900 bg-slate-900/5"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="text-xs font-semibold text-slate-900">{rep.title}</div>
                <div className="mt-1 text-[11px] text-slate-500">
                  {new Date(rep.created_at).toLocaleString()}
                </div>
              </button>
            ))}
          </div>

          {selected && (
            <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
                <h2 className="text-sm font-semibold text-slate-900">{selected.title}</h2>
                <div className="flex items-center gap-2">
                  <a
                    href={getReportDownloadUrl(selected.id, "markdown")}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Markdown (.md)
                  </a>
                  <a
                    href={getReportDownloadUrl(selected.id, "pdf")}
                    className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                  >
                    <Download className="h-3.5 w-3.5" />
                    PDF (.pdf)
                  </a>
                </div>
              </div>
              <pre className="mt-4 max-h-[540px] overflow-auto whitespace-pre-wrap rounded-md bg-slate-50 p-4 font-mono text-xs text-slate-800">
                {selected.report_markdown}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
