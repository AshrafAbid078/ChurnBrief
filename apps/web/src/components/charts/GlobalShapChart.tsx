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
import type { GlobalShapEntry } from "@/lib/api/types";
import { formatFeatureName } from "@/lib/format";
import { SHAP_LABELS } from "@/lib/labels";
import { EvidenceBadge } from "../ui/Badges";

export function GlobalShapChart({ entries }: { entries: GlobalShapEntry[] }) {
  const sorted = [...entries].sort(
    (a, b) => b.mean_abs_shap - a.mean_abs_shap
  );
  const top = sorted.slice(0, 15).map((entry) => ({
    feature: entry.feature,
    label: formatFeatureName(entry.feature),
    meanAbsShap: entry.mean_abs_shap,
  }));

  const height = Math.max(260, top.length * 26);

  return (
    <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            {SHAP_LABELS.globalImportanceTitle}
          </h2>
          <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
            {SHAP_LABELS.globalImportanceNote} Showing top {top.length} of{" "}
            {sorted.length} model features.
          </p>
        </div>
        <EvidenceBadge kind="predicted" />
      </div>

      <div className="mt-4 w-full min-w-0" style={{ height: `${height}px` }}>
        <ResponsiveContainer width="100%" height={height} minWidth={220}>
          <BarChart
            data={top}
            layout="vertical"
            margin={{ top: 4, right: 16, left: 8, bottom: 4 }}
          >
            <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" horizontal={false} />
            <XAxis
              type="number"
              tick={{ fill: "#475569", fontSize: 11 }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickLine={false}
              tickFormatter={(v) => Number(v).toFixed(2)}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={148}
              tick={{ fill: "#334155", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              formatter={(value) => [
                `${Number(value ?? 0).toFixed(4)} mean |log-odds|`,
                "Importance",
              ]}
              contentStyle={{
                borderRadius: "8px",
                borderColor: "#cbd5e1",
                fontSize: "12px",
              }}
            />
            <Bar
              dataKey="meanAbsShap"
              fill="#1e40af"
              radius={[0, 4, 4, 0]}
              barSize={16}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
