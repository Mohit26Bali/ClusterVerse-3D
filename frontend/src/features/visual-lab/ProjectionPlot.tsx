import type { Data, Layout, PlotMouseEvent } from "plotly.js";
import { Chart } from "@/components/charts/Chart";
import { clusterTraces, displayIndices, MAX_POINTS_3D } from "@/components/charts/clusters";
import { SERIES } from "@/lib/colors";
import { formatCount, formatNumber } from "@/lib/format";

export type Colouring =
  | { type: "none" }
  | { type: "clusters"; labels: number[]; centroids: (number | null)[][] | null; highlight: number | null }
  | { type: "feature"; name: string; values: (number | null)[] };

interface Props {
  label: string;
  coordinates: (number | null)[][];
  rowIndices: number[];
  axisLabels: string[];
  colouring: Colouring;
  equal: boolean;
  onSelect?: (index: number) => void;
}

const SEQUENTIAL: [number, string][] = [
  [0, "#0e3d7e"],
  [0.5, "#338ced"],
  [1, "#cce3fd"],
];

export function ProjectionPlot({ label, coordinates, rowIndices, axisLabels, colouring, equal, onSelect }: Props) {
  const is3d = axisLabels.length === 3;
  const shown = displayIndices(coordinates.length, is3d ? MAX_POINTS_3D : coordinates.length);
  let traces: Data[];
  if (colouring.type === "clusters") {
    traces = clusterTraces({
      coordinates,
      labels: colouring.labels,
      rowIndices,
      axisLabels,
      centroids: colouring.centroids,
      highlight: colouring.highlight,
    }).traces;
  } else {
    const hover = axisLabels.map((name, i) => `${name}: %{${"xyz"[i]}:.3f}`).join("<br>");
    const feature = colouring.type === "feature" ? colouring : null;
    traces = [
      {
        type: is3d ? "scatter3d" : "scattergl",
        mode: "markers",
        x: shown.map((i) => coordinates[i]![0]!),
        y: shown.map((i) => coordinates[i]![1]!),
        ...(is3d ? { z: shown.map((i) => coordinates[i]![2]!) } : {}),
        customdata: shown,
        text: shown.map(
          (i) => `Row ${rowIndices[i]! + 1}${feature ? ` · ${feature.name}: ${formatNumber(feature.values[i])}` : ""}`,
        ),
        hovertemplate: `%{text}<br>${hover}<extra></extra>`,
        marker: feature
          ? {
              size: is3d ? 4 : 8,
              color: shown.map((i) => feature.values[i]!),
              colorscale: SEQUENTIAL,
              showscale: true,
              colorbar: { title: { text: feature.name, side: "right" }, thickness: 12 },
            }
          : { size: is3d ? 4 : 8, color: SERIES, opacity: 0.85 },
      } as Data,
    ];
  }

  const layout: Partial<Layout> = {
    showlegend: colouring.type === "clusters",
    legend: { orientation: "h", y: -0.2 },
    uirevision: axisLabels.join("|"),
    ...(is3d
      ? {
          // Room for the colour bar and its title.
          margin: { l: 0, r: colouring.type === "feature" ? 72 : 0, t: 0, b: 0 },
          scene: {
            xaxis: { title: { text: axisLabels[0] }, gridcolor: "#232e47" },
            yaxis: { title: { text: axisLabels[1] }, gridcolor: "#232e47" },
            zaxis: { title: { text: axisLabels[2] }, gridcolor: "#232e47" },
            aspectmode: equal ? "data" : "cube",
          },
        }
      : {
          xaxis: { title: { text: axisLabels[0] } },
          yaxis: { title: { text: axisLabels[1] }, ...(equal ? { scaleanchor: "x" as const } : {}) },
        }),
  };

  return (
    <div>
      <Chart
        label={label}
        data={traces}
        layout={layout}
        height={520}
        onClick={(event: Readonly<PlotMouseEvent>) => {
          const index = event.points[0]?.customdata;
          if (typeof index === "number") onSelect?.(index);
        }}
      />
      {shown.length < coordinates.length && (
        <p className="text-xs text-warning">
          Showing an evenly spaced {formatCount(MAX_POINTS_3D)} of {formatCount(coordinates.length)} points in 3D.
        </p>
      )}
    </div>
  );
}
