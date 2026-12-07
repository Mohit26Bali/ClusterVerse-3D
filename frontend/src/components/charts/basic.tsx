import { seriesColor } from "@/lib/colors";
import { palette } from "@/lib/theme";
import type { NumericSummary } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { Chart } from "./Chart";

/** Bins and counts come from the server. */
export function Histogram({ label, summary, height = 180 }: { label: string; summary: NumericSummary; height?: number }) {
  const edges = summary.histogram_edges;
  const centres = summary.histogram_counts.map((_, i) => (edges[i]! + edges[i + 1]!) / 2);
  return (
    <Chart
      label={`Histogram of ${label}`}
      height={height}
      data={[
        {
          type: "bar",
          x: centres,
          y: summary.histogram_counts,
          width: summary.histogram_counts.map((_, i) => (edges[i + 1]! - edges[i]!) * 0.94),
          marker: { color: seriesColor() },
          customdata: summary.histogram_counts.map(
            (_, i) => `${formatNumber(edges[i])} to ${formatNumber(edges[i + 1])}`,
          ),
          hovertemplate: "%{customdata}<br>%{y} rows<extra></extra>",
        },
      ]}
      layout={{ margin: { l: 36, r: 8, t: 4, b: 28 }, bargap: 0 }}
    />
  );
}

export function CorrelationHeatmap({ columns, values }: { columns: string[]; values: (number | null)[][] }) {
  return (
    <Chart
      label="Correlation heatmap"
      height={Math.min(640, 140 + columns.length * 28)}
      data={[
        {
          type: "heatmap",
          x: columns,
          y: columns,
          z: values,
          zmin: -1,
          zmax: 1,
          colorscale: palette().diverging,
          xgap: 2,
          ygap: 2,
          hoverongaps: false,
          hovertemplate: "%{y} × %{x}<br>r = %{z:.3f}<extra></extra>",
        },
      ]}
      layout={{ yaxis: { autorange: "reversed" } }}
    />
  );
}

interface LineProps {
  label: string;
  x: number[];
  y: (number | null)[];
  xTitle: string;
  yTitle: string;
  mark?: { x?: number; y?: number; text: string };
}

/** One measure per chart: two scales never share an axis. */
export function LineChart({ label, x, y, xTitle, yTitle, mark }: LineProps) {
  return (
    <Chart
      label={label}
      height={220}
      data={[
        {
          type: "scatter",
          mode: x.length > 60 ? "lines" : "lines+markers",
          x,
          y,
          line: { color: seriesColor(), width: 2 },
          marker: { size: 8 },
          connectgaps: false,
          hovertemplate: `${xTitle}: %{x}<br>${yTitle}: %{y:.4g}<extra></extra>`,
        },
      ]}
      layout={{
        xaxis: { title: { text: xTitle } },
        yaxis: { title: { text: yTitle } },
        shapes: mark
          ? [
              mark.x !== undefined
                ? { type: "line", x0: mark.x, x1: mark.x, yref: "paper", y0: 0, y1: 1, line: { color: palette().ink, width: 1 } }
                : { type: "line", xref: "paper", x0: 0, x1: 1, y0: mark.y, y1: mark.y, line: { color: palette().ink, width: 1 } },
            ]
          : [],
        annotations: mark
          ? [{ text: mark.text, showarrow: false, xref: mark.x !== undefined ? "x" : "paper", x: mark.x ?? 0.02, yref: mark.x !== undefined ? "paper" : "y", y: mark.x !== undefined ? 1 : mark.y, xanchor: "left", yanchor: "bottom", font: { color: palette().ink } }]
          : [],
      }}
    />
  );
}
