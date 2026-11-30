"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import type { HistogramBin } from "@/lib/api/types";
import { formatInteger, formatProbability } from "@/lib/format";
import { EvidenceBadge } from "../ui/Badges";
import { barTooltipCursor, ChartTooltip } from "./ChartTooltip";

interface HistogramChartProps {
  bins: HistogramBin[];
  highThreshold: number;
  mediumThreshold: number;
}

const axisPercent = new Intl.NumberFormat("en-US", { style: "percent" });

export function ProbabilityHistogramChart({
  bins,
  highThreshold,
  mediumThreshold,
}: HistogramChartProps) {
  const data = bins.map((b) => ({
    center: (b.bin_start + b.bin_end) / 2,
    count: b.count,
    label: `${axisPercent.format(b.bin_start)}–${axisPercent.format(b.bin_end)}`,
  }));
  const mediumLabel = `Medium starts at ${formatProbability(mediumThreshold)}`;
  const highLabel = `High starts at ${formatProbability(highThreshold)}`;
  const labelsHaveRoom = highThreshold - mediumThreshold >= 0.24 && highThreshold <= 0.75;
  const inlineLabelStyle = {
    position: "insideTopRight" as const,
    fill: "var(--ink-secondary)",
    fontSize: 12,
    className: "hidden md:block",
    "aria-hidden": true,
  };

  return (
    <section className="dashboard-card">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
          How churn risk is spread
        </h2>
        <EvidenceBadge kind="predicted" />
      </div>
      <p className="mt-1 text-xs text-[var(--ink-muted)]">
        Each bar counts customers in a 10-point range of predicted churn risk.
      </p>

      <div className="mt-4 h-[240px] w-full min-w-0 sm:h-[300px]">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart
            data={data}
            margin={{ top: 8, right: 12, left: 0, bottom: 8 }}
          >
            <CartesianGrid stroke="var(--border-subtle)" />
            <XAxis
              type="number"
              dataKey="center"
              domain={[0, 1]}
              ticks={[0, 0.25, 0.5, 0.75, 1]}
              tickFormatter={(value: number) => axisPercent.format(value)}
              tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: "var(--border-strong)" }}
              interval="preserveStartEnd"
            />
            <YAxis
              tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              tickFormatter={formatInteger}
              width={48}
            />
            <ChartTooltip
              cursor={barTooltipCursor}
              labelFormatter={(_, entries) => entries[0]?.payload.label ?? ""}
              formatter={(value) => [
                `${formatInteger(Number(value ?? 0))} customers`,
                "Count",
              ]}
            />
            <Bar dataKey="count" fill="var(--chart-bar)" radius={[2, 2, 0, 0]} maxBarSize={80} isAnimationActive={false} />
            <ReferenceLine
              x={mediumThreshold}
              stroke="var(--ink-muted)"
              strokeDasharray="5 4"
              label={labelsHaveRoom ? { ...inlineLabelStyle, value: mediumLabel } : undefined}
            />
            <ReferenceLine
              x={highThreshold}
              stroke="var(--ink-muted)"
              strokeDasharray="2 3"
              label={labelsHaveRoom ? { ...inlineLabelStyle, value: highLabel } : undefined}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-[var(--ink-secondary)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[var(--chart-bar)]" aria-hidden="true" />
          Scored customers
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 border-t-2 border-dashed border-[var(--ink-muted)]" aria-hidden="true" />
          {mediumLabel}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 border-t-2 border-dotted border-[var(--ink-muted)]" aria-hidden="true" />
          {highLabel}
        </span>
      </div>
    </section>
  );
}
