"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { HistogramBin } from "@/lib/api/types";
import { formatInteger } from "@/lib/format";
import { EvidenceBadge } from "../ui/Badges";

interface HistogramChartProps {
  bins: HistogramBin[];
  highThreshold: number;
  mediumThreshold: number;
}

function getBinColor(binStart: number, mediumThreshold: number, highThreshold: number) {
  if (binStart >= highThreshold) {
    return "#b91c1c";
  }
  if (binStart >= mediumThreshold) {
    return "#d97706";
  }
  return "#1e40af";
}

export function ProbabilityHistogramChart({
  bins,
  highThreshold,
  mediumThreshold,
}: HistogramChartProps) {
  const data = bins.map((b) => ({
    label: `${Math.round(b.bin_start * 100)}–${Math.round(b.bin_end * 100)}%`,
    count: b.count,
    binStart: b.bin_start,
  }));

  return (
    <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            Predicted Churn Probability Distribution
          </h2>
          <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
            Customer counts across 10% calibrated probability bins. Thresholds:{" "}
            {Math.round(mediumThreshold * 100)}% Medium,{" "}
            {Math.round(highThreshold * 100)}% High.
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
              dataKey="label"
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
            <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={false}>
              {data.map((entry) => (
                <Cell
                  key={entry.label}
                  fill={getBinColor(entry.binStart, mediumThreshold, highThreshold)}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-[var(--ink-secondary)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#1e40af]" aria-hidden="true" />
          Low (&lt; {Math.round(mediumThreshold * 100)}%)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#d97706]" aria-hidden="true" />
          Medium ({Math.round(mediumThreshold * 100)}–{Math.round(highThreshold * 100)}%)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#b91c1c]" aria-hidden="true" />
          High (&ge; {Math.round(highThreshold * 100)}%)
        </span>
      </div>
    </section>
  );
}
