import type { ReactNode } from "react";

const CATEGORY_COLORS: Record<string, string> = {
  build_failure: "bg-amber-50 text-amber-800 border-amber-200",
  test_failure: "bg-rose-50 text-rose-800 border-rose-200",
  docker_container_failure: "bg-sky-50 text-sky-800 border-sky-200",
  deployment_config_failure: "bg-indigo-50 text-indigo-800 border-indigo-200",
  env_credential_issue: "bg-purple-50 text-purple-800 border-purple-200",
  dependency_installation_failure: "bg-orange-50 text-orange-800 border-orange-200",
  database_migration_failure: "bg-red-50 text-red-800 border-red-200",
  network_connectivity_failure: "bg-cyan-50 text-cyan-800 border-cyan-200",
  infrastructure_resource_failure: "bg-fuchsia-50 text-fuchsia-800 border-fuchsia-200",
  k8s_healthcheck_readiness_failure: "bg-teal-50 text-teal-800 border-teal-200",
  unknown_unclassified: "bg-slate-100 text-slate-700 border-slate-300",
};

export function CategoryBadge({
  category,
  label,
}: {
  category: string;
  label?: string;
}) {
  const cls = CATEGORY_COLORS[category] || CATEGORY_COLORS.unknown_unclassified;
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${cls}`}
    >
      {label || category}
    </span>
  );
}

export function ConclusionBadge({ conclusion }: { conclusion: string | null }) {
  const val = conclusion || "pending";
  const styles: Record<string, string> = {
    success: "bg-emerald-50 text-emerald-700 border-emerald-200",
    failure: "bg-red-50 text-red-700 border-red-200",
    timed_out: "bg-orange-50 text-orange-700 border-orange-200",
    cancelled: "bg-slate-100 text-slate-600 border-slate-300",
    pending: "bg-slate-100 text-slate-600 border-slate-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize ${
        styles[val] || styles.pending
      }`}
    >
      {val.replace("_", " ")}
    </span>
  );
}

export function ConfidenceBadge({ level }: { level: string }) {
  const styles: Record<string, string> = {
    high: "bg-emerald-50 text-emerald-800 border-emerald-200",
    medium: "bg-amber-50 text-amber-800 border-amber-200",
    low: "bg-red-50 text-red-800 border-red-200",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold uppercase tracking-wide ${
        styles[level.toLowerCase()] || styles.low
      }`}
    >
      {level} confidence
    </span>
  );
}

export function StatCard({
  label,
  value,
  hint,
  icon,
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon?: ReactNode;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
          {label}
        </span>
        {icon && <span className="text-slate-400">{icon}</span>}
      </div>
      <div className="mt-2 text-2xl font-semibold text-slate-900">{value}</div>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}
