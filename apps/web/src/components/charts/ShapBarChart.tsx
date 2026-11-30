"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import type { ShapFactorItem } from "@/lib/api/types";
import { formatFeatureName, formatSignedLogOdds } from "@/lib/format";
import { SHAP_LABELS } from "@/lib/labels";
import { EvidenceBadge } from "../ui/Badges";
import { barTooltipCursor, ChartTooltip } from "./ChartTooltip";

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
          <span className="h-2.5 w-2.5 rounded-xs bg-[var(--risk-high)]" aria-hidden="true" />
          Positive SHAP: {SHAP_LABELS.pushesUp}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[var(--risk-low)]" aria-hidden="true" />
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
            <CartesianGrid stroke="var(--border-subtle)" strokeDasharray="3 3" horizontal={false} />
            <XAxis
              type="number"
              tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
              axisLine={{ stroke: "var(--border-strong)" }}
              tickLine={false}
              tickFormatter={(v) => Number(v).toFixed(2)}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={148}
              tick={{ fill: "var(--ink-secondary)", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
            />
            <ReferenceLine x={0} stroke="var(--ink-muted)" strokeWidth={1.5} />
            <ChartTooltip
              cursor={barTooltipCursor}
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
                  fill={entry.shap >= 0 ? "var(--risk-high)" : "var(--risk-low)"}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
