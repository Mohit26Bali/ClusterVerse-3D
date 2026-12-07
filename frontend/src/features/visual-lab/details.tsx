import { LineChart } from "@/components/charts/basic";
import { Chart } from "@/components/charts/Chart";
import { Panel, Stat, Table } from "@/components/ui/layout";
import { usePreview } from "@/lib/api/datasets";
import type { ReductionResult } from "@/lib/api/types";
import { seriesColor } from "@/lib/colors";
import { formatNumber } from "@/lib/format";

const percent = (value: number | null) => (value === null ? "n/a" : `${(100 * value).toFixed(1)}%`);

export function PCADetails({ result }: { result: ReductionResult }) {
  const pca = result.pca!;
  const features = result.context.features;
  const numbers = pca.explained_variance_ratio.map((_, i) => i + 1);
  const shown = pca.components.map((_, i) => `PC${i + 1}`);
  const byFeature = (matrix: (number | null)[][]) =>
    features.map((feature, f) => [feature, ...matrix.map((component) => formatNumber(component[f], 3))]);

  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-3">
        <Stat label="Variance kept by this view" value={percent(pca.retained_ratio)} />
        <Stat label="Variance not shown" value={percent(1 - pca.retained_ratio)} note="Differences along the other components are lost." />
      </dl>
      <Panel title="Scree plot">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Chart
            label="Explained variance per component"
            height={220}
            data={[{ type: "bar", x: numbers, y: pca.explained_variance_ratio as number[], marker: { color: seriesColor() }, hovertemplate: "PC%{x}: %{y:.1%}<extra></extra>" }]}
            layout={{ xaxis: { title: { text: "component" }, dtick: numbers.length > 20 ? undefined : 1 }, yaxis: { title: { text: "share of variance" }, tickformat: ".0%" } }}
          />
          <LineChart label="Cumulative explained variance" x={numbers} y={pca.cumulative_ratio} xTitle="components" yTitle="cumulative share" />
        </div>
        <details className="mt-3">
          <summary className="cursor-pointer text-xs text-muted">View as table</summary>
          <Table
            caption="Explained variance"
            head={["Component", "Variance", "Share", "Cumulative"]}
            rows={numbers.map((n, i) => [`PC${n}`, formatNumber(pca.explained_variance[i]), percent(pca.explained_variance_ratio[i]!), percent(pca.cumulative_ratio[i]!)])}
          />
        </details>
      </Panel>
      <Panel title="What the components are made of">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div>
            <h3 className="mb-1 text-xs font-medium text-muted">Eigenvectors (contribution weights)</h3>
            <Table caption="Eigenvectors" head={["Feature", ...shown]} rows={byFeature(pca.components)} />
          </div>
          <div>
            <h3 className="mb-1 text-xs font-medium text-muted">Loadings (eigenvector × √eigenvalue)</h3>
            <Table caption="Loadings" head={["Feature", ...shown]} rows={byFeature(pca.loadings)} />
          </div>
        </div>
        <p className="mt-2 text-xs text-muted">The sign of a whole component is arbitrary; only relative signs within it mean something.</p>
      </Panel>
    </div>
  );
}

export function TSNEDetails({ result }: { result: ReductionResult }) {
  const tsne = result.tsne!;
  return (
    <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <Stat label="KL divergence" value={formatNumber(tsne.kl_divergence)} note="Not comparable across perplexities." />
      <Stat label="Iterations run" value={tsne.iterations} />
      <Stat label="Learning rate used" value={formatNumber(tsne.learning_rate)} />
    </dl>
  );
}

/** The uploaded values of one row, fetched from the server. */
export function SelectedRow({ datasetId, row }: { datasetId: string; row: number }) {
  const preview = usePreview(datasetId, row, 1);
  const data = preview.data?.data;
  if (!data?.rows[0]) return <p className="text-muted">Loading row {row + 1}…</p>;
  return (
    <Table
      caption={`Uploaded values of row ${row + 1}`}
      head={["Row", ...data.columns]}
      rows={[[row + 1, ...data.rows[0].map((v) => (v === null ? "missing" : String(v)))]]}
    />
  );
}
