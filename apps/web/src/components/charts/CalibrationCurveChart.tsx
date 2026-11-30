"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import type { CalibrationCurvePayload } from "@/lib/api/types";
import { MODEL_LABELS } from "@/lib/labels";
import { EvidenceBadge } from "../ui/Badges";
import { ChartTooltip } from "./ChartTooltip";

export function CalibrationCurveChart({
  curve,
}: {
  curve: CalibrationCurvePayload | undefined;
}) {
  if (
    !curve ||
    !Array.isArray(curve.prob_pred) ||
    curve.prob_pred.length === 0
  ) {
    return (
      <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
        <h2 className="text-[17px] font-semibold text-[var(--ink-primary)]">
          Calibration Curve (Untouched Test Split)
        </h2>
        <p className="mt-2 text-sm text-[var(--ink-muted)]">
          Calibration curve coordinates are not present in this model&apos;s
          metrics payload.
        </p>
      </section>
    );
  }

  const points = curve.prob_pred.map((pred, idx) => ({
    probPred: pred,
    probTrue: curve.prob_true[idx] ?? null,
    count: curve.bin_counts[idx] ?? 0,
  }));

  return (
    <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            Calibration Curve (Untouched Test Split)
          </h2>
          <p className="mt-0.5 max-w-[70ch] text-xs text-[var(--ink-muted)]">
            {MODEL_LABELS.calibrationNote}
          </p>
        </div>
        <EvidenceBadge kind="predicted" />
      </div>

      <div className="mt-4 h-[280px] w-full min-w-0">
        <ResponsiveContainer width="100%" height={280} minWidth={220}>
          <LineChart
            data={points}
            margin={{ top: 10, right: 16, left: 0, bottom: 12 }}
          >
            <CartesianGrid stroke="var(--border-subtle)" strokeDasharray="3 3" />
            <XAxis
              dataKey="probPred"
              type="number"
              domain={[0, 1]}
              tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
              tickFormatter={(v) => `${Math.round(Number(v) * 100)}%`}
              axisLine={{ stroke: "var(--border-strong)" }}
            />
            <YAxis
              type="number"
              domain={[0, 1]}
              tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
              tickFormatter={(v) => `${Math.round(Number(v) * 100)}%`}
              axisLine={false}
              tickLine={false}
              width={44}
            />
            <ChartTooltip
              cursor={{ stroke: "var(--border-strong)" }}
              labelFormatter={(label) =>
                `Mean predicted: ${(Number(label) * 100).toFixed(1)}%`
              }
              formatter={(value, _, item) => {
                const payload = item?.payload as { count?: number } | undefined;
                return [
                  `${(Number(value) * 100).toFixed(1)}% (n=${payload?.count ?? 0})`,
                  "Observed churn rate",
                ];
              }}
            />
            <ReferenceLine
              segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]}
              stroke="var(--ink-muted)"
              strokeDasharray="5 5"
            />
            <Line
              type="monotone"
              dataKey="probTrue"
              stroke="var(--accent-primary)"
              strokeWidth={2.5}
              dot={{ r: 4, fill: "var(--accent-primary)" }}
              activeDot={{ r: 5 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-[var(--ink-secondary)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 bg-[var(--accent-primary)]" aria-hidden="true" />
          Calibrated model (observed vs. predicted)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 border-t border-dashed border-[var(--ink-muted)]" aria-hidden="true" />
          Perfect calibration diagonal
        </span>
      </div>
    </section>
  );
}
