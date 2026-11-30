"use client";

import type { ComponentProps } from "react";
import { Tooltip, useChartWidth, usePlotArea } from "recharts";

export const barTooltipCursor = { fill: "var(--bg-hover)", stroke: "none" };

const tooltipMaxWidth = 384;

export function ChartTooltip(props: ComponentProps<typeof Tooltip>) {
  const width = useChartWidth();
  const plotArea = usePlotArea();
  const maxWidth = Math.min(width ?? tooltipMaxWidth, tooltipMaxWidth);

  return (
    <Tooltip
      {...props}
      position={plotArea && plotArea.width < maxWidth ? { x: 0 } : undefined}
      contentStyle={{
        borderRadius: "8px",
        borderColor: "var(--border-strong)",
        backgroundColor: "var(--bg-surface)",
        color: "var(--ink-primary)",
        fontSize: "13px",
        maxWidth,
        whiteSpace: "normal",
        overflowWrap: "anywhere",
      }}
      labelStyle={{ fontWeight: 600 }}
      itemStyle={{ color: "var(--ink-primary)" }}
    />
  );
}
