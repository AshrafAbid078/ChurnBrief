"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { HistogramBin } from "@/lib/api/types";
import { formatInteger, formatProbability } from "@/lib/format";
import { EvidenceBadge } from "../ui/Badges";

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

  return (
    <section className="h-full rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            Predicted Churn Probability Distribution
          </h2>
          <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
            Customer counts in 10-percentage-point probability ranges.
          </p>
        </div>
        <EvidenceBadge kind="predicted" />
      </div>

      <div className="mt-4 h-[250px] w-full min-w-0">
        <ResponsiveContainer width="100%" height={250} minWidth={220}>
          <BarChart
            data={data}
            margin={{ top: 8, right: 12, left: 0, bottom: 8 }}
          >
            <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
            <XAxis
              type="number"
              dataKey="center"
              domain={[0, 1]}
              ticks={[0, 0.25, 0.5, 0.75, 1]}
              tickFormatter={(value: number) => axisPercent.format(value)}
              tick={{ fill: "#475569", fontSize: 11 }}
              tickLine={false}
              axisLine={{ stroke: "#cbd5e1" }}
              interval="preserveStartEnd"
            />
            <YAxis
              tick={{ fill: "#475569", fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              width={44}
            />
            <Tooltip
              labelFormatter={(_, entries) => entries[0]?.payload.label ?? ""}
              formatter={(value) => [
                `${formatInteger(Number(value ?? 0))} customers`,
                "Count",
              ]}
              contentStyle={{
                borderRadius: "8px",
                borderColor: "#cbd5e1",
                fontSize: "12px",
              }}
            />
            <Bar dataKey="count" fill="#1e40af" radius={[3, 3, 0, 0]} maxBarSize={32} isAnimationActive={false} />
            <ReferenceLine x={mediumThreshold} stroke="#b45309" strokeDasharray="5 4" strokeWidth={2} />
            <ReferenceLine x={highThreshold} stroke="#b91c1c" strokeDasharray="5 4" strokeWidth={2} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-[var(--ink-secondary)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#1e40af]" aria-hidden="true" />
          Scored customers
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 border-t-2 border-dashed border-[#b45309]" aria-hidden="true" />
          Medium starts at {formatProbability(mediumThreshold)}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 border-t-2 border-dashed border-[#b91c1c]" aria-hidden="true" />
          High starts at {formatProbability(highThreshold)}
        </span>
      </div>
    </section>
  );
}
