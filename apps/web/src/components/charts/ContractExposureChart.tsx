"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import type { ContractExposureItem } from "@/lib/api/types";
import { formatCurrency, formatInteger, formatProbability } from "@/lib/format";
import { EXPOSURE_LABELS } from "@/lib/labels";
import { EvidenceBadge } from "../ui/Badges";
import { barTooltipCursor, ChartTooltip } from "./ChartTooltip";

const compactCurrency = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});

export function ContractExposureChart({
  items,
}: {
  items: ContractExposureItem[];
}) {
  const data = items.map((item) => ({
    contract: item.contract,
    revenueAtRisk: item.revenue_at_risk,
    customerCount: item.customer_count,
    highRiskCount: item.high_risk_count,
    avgProbability: item.avg_probability,
  }));

  return (
    <section className="h-full rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
          {EXPOSURE_LABELS.revenueAtRiskTitle} by contract
        </h2>
        <EvidenceBadge kind="predicted" />
      </div>
      <p className="mt-1 text-xs text-[var(--ink-muted)]">
        {EXPOSURE_LABELS.revenueAtRiskFormula}
      </p>

      <div className="mt-4 h-[210px] w-full min-w-0">
        <ResponsiveContainer width="100%" height={210} minWidth={220}>
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 18, left: 8, bottom: 4 }}
          >
            <CartesianGrid stroke="var(--border-subtle)" strokeDasharray="3 3" horizontal={false} />
            <XAxis
              type="number"
              tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
              tickFormatter={(value: number) => compactCurrency.format(value)}
              axisLine={{ stroke: "var(--border-strong)" }}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey="contract"
              width={112}
              tick={{ fill: "var(--ink-secondary)", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
            />
            <ChartTooltip
              cursor={barTooltipCursor}
              formatter={(value) => [
                formatCurrency(Number(value ?? 0)),
                EXPOSURE_LABELS.revenueAtRiskTitle,
              ]}
            />
            <Bar
              dataKey="revenueAtRisk"
              fill="var(--risk-low)"
              radius={[0, 4, 4, 0]}
              barSize={24}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3 divide-y divide-[var(--border-subtle)] border-t border-[var(--border-subtle)] text-xs">
        {data.map((row) => (
          <div
            key={row.contract}
            className="flex flex-wrap items-center justify-between gap-2 py-2"
          >
            <span className="font-medium text-[var(--ink-primary)]">
              {row.contract}
            </span>
            <div className="flex flex-wrap items-center gap-4 tabular-nums text-[var(--ink-secondary)]">
              <span>{formatInteger(row.customerCount)} total</span>
              <span>{formatInteger(row.highRiskCount)} High risk</span>
              <span>Avg {formatProbability(row.avgProbability)}</span>
              <span className="font-semibold text-[var(--ink-primary)]">
                {formatCurrency(row.revenueAtRisk)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
