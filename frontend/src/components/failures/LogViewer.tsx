"use client";

import { useMemo, useState } from "react";
import { Search, ShieldCheck } from "lucide-react";

export function LogViewer({
  logText,
  evidenceLines,
  redactionCount,
  logTruncated,
  logFetchStatus,
  highlightedLine,
}: {
  logText: string;
  evidenceLines: { line_number: number; text: string }[];
  redactionCount: number;
  logTruncated: boolean;
  logFetchStatus: string;
  highlightedLine?: number | null;
}) {
  const [filterQuery, setFilterQuery] = useState("");
  const evidenceLineSet = useMemo(
    () => new Set(evidenceLines.map((e) => e.line_number)),
    [evidenceLines]
  );

  const lines = useMemo(() => {
    if (!logText) return [];
    return logText.split("\n").map((text, idx) => ({
      number: idx + 1,
      text,
    }));
  }, [logText]);

  const filtered = useMemo(() => {
    const q = filterQuery.trim().toLowerCase();
    if (!q) return lines;
    return lines.filter((l) => l.text.toLowerCase().includes(q));
  }, [lines, filterQuery]);

  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold text-slate-900">Job Log (Redacted)</h3>
          {redactionCount > 0 && (
            <span className="inline-flex items-center gap-1 rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">
              <ShieldCheck className="h-3.5 w-3.5" />
              {redactionCount} secret{redactionCount === 1 ? "" : "s"} redacted
            </span>
          )}
          {logTruncated && (
            <span className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs text-amber-800">
              Tail truncated to size limit
            </span>
          )}
        </div>
        <div className="relative w-64">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            placeholder="Filter log lines..."
            value={filterQuery}
            onChange={(e) => setFilterQuery(e.target.value)}
            className="w-full rounded-md border border-slate-300 py-1.5 pl-8 pr-2.5 text-xs focus:border-slate-900 focus:outline-none"
          />
        </div>
      </div>

      {!logText ? (
        <div className="p-6 text-sm text-slate-500">
          Logs unavailable (status: <span className="font-mono">{logFetchStatus}</span>).
          GitHub logs may have expired or permissions may be restricted.
        </div>
      ) : (
        <div className="max-h-[460px] overflow-auto bg-slate-950 p-3 font-mono text-xs leading-5 text-slate-200">
          {filtered.map((line) => {
            const isEvidence = evidenceLineSet.has(line.number);
            const isFocused = highlightedLine === line.number;
            return (
              <div
                key={line.number}
                id={`log-line-${line.number}`}
                className={`flex gap-3 rounded px-1.5 py-0.5 ${
                  isFocused
                    ? "bg-amber-500/30 text-amber-100"
                    : isEvidence
                    ? "bg-red-500/20 text-red-100"
                    : "hover:bg-slate-900"
                }`}
              >
                <span className="w-10 shrink-0 select-none text-right text-slate-500">
                  {line.number}
                </span>
                <span className="whitespace-pre-wrap break-all">{line.text || " "}</span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
