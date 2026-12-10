"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export function TrendsChart({
  data,
}: {
  data: { date: string; success: number; failure: number }[];
}) {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 11, fill: "#64748b" }}
            tickFormatter={(v: string) => v.slice(5)}
          />
          <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
          <Tooltip
            contentStyle={{
              fontSize: "12px",
              borderRadius: "6px",
              borderColor: "#cbd5e1",
            }}
          />
          <Bar dataKey="success" name="Succeeded" stackId="a" fill="#10b981" radius={[0, 0, 0, 0]} />
          <Bar dataKey="failure" name="Failed" stackId="a" fill="#ef4444" radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function CategoryBreakdownChart({
  data,
}: {
  data: { category: string; label: string; count: number }[];
}) {
  const shortData = data.slice(0, 7).map((d) => ({
    ...d,
    shortLabel: d.label.replace(" Failure", "").replace(" Issue", ""),
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={shortData}
          layout="vertical"
          margin={{ top: 4, right: 16, left: 10, bottom: 4 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
          <YAxis
            type="category"
            dataKey="shortLabel"
            width={150}
            tick={{ fontSize: 11, fill: "#334155" }}
          />
          <Tooltip
            contentStyle={{
              fontSize: "12px",
              borderRadius: "6px",
              borderColor: "#cbd5e1",
            }}
          />
          <Bar dataKey="count" name="Failures" fill="#0f172a" radius={[0, 3, 3, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
