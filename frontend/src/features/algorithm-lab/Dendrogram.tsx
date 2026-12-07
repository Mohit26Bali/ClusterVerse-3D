/** Drawn from coordinates the server computed from the fitted model's own merge distances. */
import type { Data } from "plotly.js";
import { Chart } from "@/components/charts/Chart";
import { Panel, Table } from "@/components/ui/layout";
import type { HierarchicalModel } from "@/lib/api/types";
import { clusterStyle } from "@/lib/colors";
import { palette } from "@/lib/theme";
import { formatCount, formatNumber } from "@/lib/format";

const LAST_MERGES = 10;

export function Dendrogram({ model, rowIndices }: { model: HierarchicalModel; rowIndices: number[] }) {
  const { dendrogram, cut, linkage_matrix: merges } = model;
  const n = merges.length + 1;
  const positions = dendrogram.leaf_nodes.map((_, i) => 5 + 10 * i);
  const names = dendrogram.leaf_nodes.map((node, i) =>
    node < n ? `row ${rowIndices[node]! + 1}` : `(${dendrogram.leaf_sizes[i]})`,
  );

  const links: Data = {
    type: "scatter",
    mode: "lines",
    // Gaps (null) separate the links within a single trace.
    x: dendrogram.icoord.flatMap((link) => [...link, null]) as number[],
    y: dendrogram.dcoord.flatMap((link) => [...link, null]) as number[],
    line: { color: palette().muted, width: 1 },
    hovertemplate: "merge height %{y:.4g}<extra></extra>",
    showlegend: false,
  };
  const leaves = {
    type: "scatter",
    mode: "markers",
    x: positions,
    y: positions.map(() => 0),
    marker: {
      size: 8,
      color: dendrogram.leaf_clusters.map((c) => (c === null ? palette().other : clusterStyle(c).color)),
      symbol: dendrogram.leaf_clusters.map((c) => (c === null ? "circle-open" : clusterStyle(c).symbol2d)),
    },
    text: dendrogram.leaf_clusters.map((c, i) => `${names[i]} · ${c === null ? "spans clusters" : clusterStyle(c).name}`),
    hovertemplate: "%{text}<extra></extra>",
    showlegend: false,
  } as Data;

  const next = cut.next_merge_height;
  const line = next === null || cut.tied ? null : (cut.last_merge_height + next) / 2;

  return (
    <Panel title="Dendrogram">
      <Chart
        label="Dendrogram"
        height={340}
        data={[links, leaves]}
        layout={{
          xaxis: { tickvals: positions, ticktext: names, tickangle: -90, showgrid: false, zeroline: false },
          yaxis: { title: { text: "merge distance" }, rangemode: "tozero" },
          margin: { l: 56, r: 8, t: 8, b: 72 },
          shapes: line === null ? [] : [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: line, y1: line, line: { color: palette().ink, width: 1 } }],
        }}
      />
      <ul className="mt-2 space-y-1 text-xs text-muted">
        <li>
          {cut.next_merge_height === null
            ? "One cluster: every merge is applied."
            : cut.tied
              ? "Merges on both sides of the cut share a height, so tie-breaking decides this cut."
              : `The line cuts the tree into ${cut.n_clusters} clusters: any threshold between ${formatNumber(cut.last_merge_height)} and ${formatNumber(cut.next_merge_height)} gives the same result.`}
        </li>
        {dendrogram.truncated && (
          <li>Shortened view: a label in brackets is a branch holding that many of the {formatCount(n)} rows.</li>
        )}
        <li>Ward heights follow SciPy’s definition; they are not raw sums of squares.</li>
      </ul>
      <details className="mt-3">
        <summary className="cursor-pointer text-xs text-muted">Last merges</summary>
        <Table
          caption="Final merges"
          head={["Clusters afterwards", "Merge distance", "Rows in new cluster"]}
          rows={merges
            .slice(-LAST_MERGES)
            .map((m, i, list) => [list.length - i, formatNumber(m[2]), formatCount(m[3]!)])
            .reverse()}
        />
      </details>
    </Panel>
  );
}
