import type { Layout, PlotMouseEvent } from "plotly.js";
import { useState } from "react";
import { Chart } from "@/components/charts/Chart";
import { clusterTraces, MAX_POINTS_3D } from "@/components/charts/clusters";
import { ErrorNotice, Loading } from "@/components/feedback/messages";
import { Checkbox, Field, Segmented, Select } from "@/components/ui/fields";
import { Panel, Table } from "@/components/ui/layout";
import { useComputed } from "@/lib/api/jobs";
import type { ClusterRunResult } from "@/lib/api/types";
import { clusterStyle } from "@/lib/colors";
import { palette } from "@/lib/theme";
import { formatCount, formatNumber } from "@/lib/format";

const TABLE_ROWS = 100;

type View = "features" | "pca";

interface Props {
  result: ClusterRunResult;
  /** The data fields of the request that produced the result. */
  data: object;
}

export function ClusterPlot({ result, data }: Props) {
  const { context, run } = result;
  const features = context.features;
  const [view, setView] = useState<View>(features.length > 3 ? "pca" : "features");
  const [dimensions, setDimensions] = useState<2 | 3>(features.length === 3 ? 3 : 2);
  const [picked, setPicked] = useState<string[]>([]);
  const [highlight, setHighlight] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [table, setTable] = useState(false);

  const axes = Array.from({ length: dimensions }, (_, i) =>
    picked[i] && features.includes(picked[i]) ? picked[i] : features[i]!,
  );
  const centroids = run.model.type === "kmeans" ? run.model.centroids : null;
  const possible = features.length >= 2;
  const body = possible
    ? {
        ...data,
        view: view === "pca" ? { type: "pca", n_components: dimensions } : { type: "features", axes },
        overlay: centroids,
      }
    : null;
  const points = useComputed("/api/visualization/points", body, "points");

  if (!possible) {
    return (
      <Panel title="Plot">
        <p className="text-muted">A scatter plot needs at least two features.</p>
      </Panel>
    );
  }

  const sameRows =
    points.data !== undefined &&
    points.data.context.row_indices.length === context.row_indices.length &&
    points.data.context.row_indices.every((row, i) => row === context.row_indices[i]);

  let chart;
  if (points.isError) chart = <ErrorNotice error={points.error} />;
  else if (!points.data) chart = <Loading label="Preparing coordinates…" />;
  else if (!sameRows) chart = <ErrorNotice error={new Error("The data changed since this run. Run clustering again.")} />;
  else {
    const { coordinates, overlay, axis_labels: labels, caveat } = points.data;
    const roles = run.model.type === "dbscan" ? run.model.roles : undefined;
    const { traces, shown } = clusterTraces({
      coordinates,
      labels: run.labels,
      rowIndices: context.row_indices,
      axisLabels: labels,
      roles,
      centroids: overlay,
      highlight,
    });
    const is3d = labels.length === 3;
    // A radius is only truthful when the plot is the whole feature space, with equal axis units.
    const radius =
      run.algorithm.name === "dbscan" && run.algorithm.params.metric === "euclidean" && view === "features" && !is3d && features.length === 2
        ? run.algorithm.params.eps
        : null;
    const centre = radius !== null && selected !== null ? coordinates[selected] : null;
    const equal = view === "pca" || radius !== null;
    const layout: Partial<Layout> = {
      legend: { orientation: "h", y: -0.2 },
      uirevision: `${view}-${dimensions}`,
      ...(is3d
        ? {
            margin: { l: 0, r: 0, t: 0, b: 0 },
            scene: {
              xaxis: { title: { text: labels[0] }, gridcolor: palette().grid },
              yaxis: { title: { text: labels[1] }, gridcolor: palette().grid },
              zaxis: { title: { text: labels[2] }, gridcolor: palette().grid },
              aspectmode: view === "pca" ? "data" : "cube",
            },
          }
        : {
            xaxis: { title: { text: labels[0] } },
            yaxis: { title: { text: labels[1] }, ...(equal ? { scaleanchor: "x" as const } : {}) },
            shapes:
              centre && radius !== null
                ? [{ type: "circle", x0: centre[0]! - radius, x1: centre[0]! + radius, y0: centre[1]! - radius, y1: centre[1]! + radius, line: { color: palette().ink, width: 1 } }]
                : [],
          }),
    };
    chart = (
      <div className="space-y-2">
        <Chart
          label="Cluster scatter plot"
          data={traces}
          layout={layout}
          height={460}
          onClick={(event: Readonly<PlotMouseEvent>) => {
            const index = event.points[0]?.customdata;
            if (typeof index === "number") setSelected(index);
          }}
        />
        <ul className="space-y-1 text-xs text-muted">
          {caveat && <li>{caveat}</li>}
          <li>Clustering used all {features.length} preprocessed feature(s); this plot is only a view of the result.</li>
          {radius !== null && <li>Click a point to draw its ε = {formatNumber(radius)} neighbourhood.</li>}
          {run.model.type === "dbscan" && <li>Core points are drawn larger; border points are smaller and fainter.</li>}
          {run.summary.n_clusters > 3 && <li>Use shapes, numbers and the highlight control as well as colour to tell clusters apart.</li>}
          {run.summary.n_clusters > 8 && <li>Clusters 8 and above share one neutral colour. Highlight one to isolate it.</li>}
          {shown < run.labels.length && (
            <li className="text-warning">
              Showing an evenly spaced {formatCount(MAX_POINTS_3D)} of {formatCount(run.labels.length)} points in 3D. Results use all of them.
            </li>
          )}
          {selected !== null && (
            <li className="text-text">
              Selected row {context.row_indices[selected]! + 1}: {clusterStyle(run.labels[selected]!).name}
              {roles ? `, ${roles[selected]} point` : ""} ({labels.map((l, i) => `${l} ${formatNumber(coordinates[selected]![i])}`).join(", ")})
            </li>
          )}
        </ul>
        <Checkbox label="View as table" checked={table} onChange={(e) => setTable(e.target.checked)} />
        {table && (
          <Table
            caption={`First ${TABLE_ROWS} plotted points`}
            head={["Row", "Cluster", ...labels]}
            rows={coordinates.slice(0, TABLE_ROWS).map((c, i) => [context.row_indices[i]! + 1, clusterStyle(run.labels[i]!).name, ...c.map((v) => formatNumber(v))])}
          />
        )}
      </div>
    );
  }

  const clusterIds = Object.keys(run.summary.sizes).map(Number);

  return (
    <Panel title="Result in space">
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Segmented
          label="View"
          value={view}
          onChange={(v) => { setView(v); setSelected(null); }}
          options={[{ value: "features", label: "Feature axes" }, { value: "pca", label: "PCA projection" }]}
        />
        <Segmented
          label="Dimensions"
          value={dimensions}
          onChange={(d) => { setDimensions(d); setSelected(null); }}
          options={[{ value: 2, label: "2D" }, { value: 3, label: "3D", disabled: features.length < 3 }]}
        />
        {view === "features" &&
          axes.map((axis, i) => (
            <div key={i} className="w-40">
              <Field label={`${"XYZ"[i]} axis`}>
                {(props) => (
                  <Select {...props} value={axis} onChange={(e) => setPicked(axes.map((a, j) => (j === i ? e.target.value : a)))}>
                    {features.map((f) => <option key={f}>{f}</option>)}
                  </Select>
                )}
              </Field>
            </div>
          ))}
        <div className="w-40">
          <Field label="Highlight">
            {(props) => (
              <Select {...props} value={highlight ?? "all"} onChange={(e) => setHighlight(e.target.value === "all" ? null : Number(e.target.value))}>
                <option value="all">All clusters</option>
                {clusterIds.map((id) => <option key={id} value={id}>{clusterStyle(id).name}</option>)}
                {run.summary.noise_count > 0 && <option value={-1}>Noise</option>}
              </Select>
            )}
          </Field>
        </div>
      </div>
      {chart}
    </Panel>
  );
}
