"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CalibrationCurvePayload } from "@/lib/api/types";
import { MODEL_LABELS } from "@/lib/labels";
import { EvidenceBadge } from "../ui/Badges";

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
    probTrue: curve.prob_true[idx] ?? pred,
    ideal: pred,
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
            <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" />
            <XAxis
              dataKey="probPred"
              type="number"
              domain={[0, 1]}
              tick={{ fill: "#475569", fontSize: 11 }}
              tickFormatter={(v) => `${Math.round(Number(v) * 100)}%`}
              axisLine={{ stroke: "#cbd5e1" }}
            />
            <YAxis
              type="number"
              domain={[0, 1]}
              tick={{ fill: "#475569", fontSize: 11 }}
              tickFormatter={(v) => `${Math.round(Number(v) * 100)}%`}
              axisLine={false}
              tickLine={false}
              width={44}
            />
            <Tooltip
              labelFormatter={(label) =>
                `Mean predicted: ${(Number(label) * 100).toFixed(1)}%`
              }
              formatter={(value, name, item) => {
                if (name === "ideal") {
                  return [`${(Number(value ?? 0) * 100).toFixed(1)}%`, "Perfect diagonal"];
                }
                const payload = item?.payload as { count?: number } | undefined;
                return [
                  `${(Number(value ?? 0) * 100).toFixed(1)}% (n=${payload?.count ?? 0})`,
                  "Observed churn rate",
                ];
              }}
              contentStyle={{
                borderRadius: "8px",
                borderColor: "#cbd5e1",
                fontSize: "12px",
              }}
            />
            <Line
              type="linear"
              dataKey="ideal"
              stroke="#64748b"
              strokeDasharray="5 5"
              dot={false}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="probTrue"
              stroke="#1e40af"
              strokeWidth={2.5}
              dot={{ r: 4, fill: "#1e40af" }}
              activeDot={{ r: 5 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-[var(--ink-secondary)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 bg-[#1e40af]" aria-hidden="true" />
          Calibrated model (observed vs. predicted)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 border-t border-dashed border-[#64748b]" aria-hidden="true" />
          Perfect calibration diagonal
        </span>
      </div>
    </section>
  );
}
