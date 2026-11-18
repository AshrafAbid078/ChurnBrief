"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ShapFactorItem } from "@/lib/api/types";
import { formatFeatureName, formatSignedLogOdds } from "@/lib/format";
import { SHAP_LABELS } from "@/lib/labels";
import { EvidenceBadge } from "../ui/Badges";

export function ShapBarChart({
  title,
  factors,
}: {
  title: string;
  factors: ShapFactorItem[];
}) {
  const sorted = [...factors].sort(
    (a, b) => Math.abs(b.shap) - Math.abs(a.shap)
  );
  const data = sorted.map((item) => ({
    featureKey: item.feature,
    label: formatFeatureName(item.feature),
    value: String(item.value),
    shap: item.shap,
    direction:
      item.shap > 0
        ? SHAP_LABELS.pushesUp
        : item.shap < 0
          ? SHAP_LABELS.pushesDown
          : SHAP_LABELS.neutral,
  }));

  const chartHeight = Math.max(240, data.length * 28);

  return (
    <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            {title}
          </h2>
          <p className="mt-1 max-w-[75ch] text-xs text-[var(--ink-muted)]">
            {SHAP_LABELS.scaleNote}
          </p>
        </div>
        <EvidenceBadge kind="predicted" />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-[var(--ink-secondary)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#b91c1c]" aria-hidden="true" />
          Positive SHAP: {SHAP_LABELS.pushesUp}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#0f766e]" aria-hidden="true" />
          Negative SHAP: {SHAP_LABELS.pushesDown}
        </span>
      </div>

      <div className="mt-4 w-full min-w-0" style={{ height: `${chartHeight}px` }}>
        <ResponsiveContainer width="100%" height={chartHeight} minWidth={240}>
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 20, left: 8, bottom: 8 }}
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
            <ReferenceLine x={0} stroke="#64748b" strokeWidth={1.5} />
            <Tooltip
              formatter={(value, _name, item) => {
                const raw = Number(value ?? 0);
                const payload = item?.payload as
                  | { value?: string; direction?: string }
                  | undefined;
                return [
                  `${formatSignedLogOdds(raw)} ${SHAP_LABELS.logOddsUnit} (${payload?.direction ?? ""})`,
                  `Value: ${payload?.value ?? ""}`,
                ];
              }}
              contentStyle={{
                borderRadius: "8px",
                borderColor: "#cbd5e1",
                fontSize: "12px",
              }}
            />
            <Bar
              dataKey="shap"
              barSize={16}
              radius={[3, 3, 3, 3]}
              isAnimationActive={false}
            >
              {data.map((entry) => (
                <Cell
                  key={entry.featureKey}
                  fill={entry.shap >= 0 ? "#b91c1c" : "#0f766e"}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
