import { useState } from "react";
import { CorrelationHeatmap, Histogram } from "@/components/charts/basic";
import { ErrorNotice, Loading } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Field, Segmented, Select } from "@/components/ui/fields";
import { Panel, Table } from "@/components/ui/layout";
import { usePreview, useStatistics } from "@/lib/api/datasets";
import type { DatasetStatistics } from "@/lib/api/types";
import { formatCount, formatNumber } from "@/lib/format";
import { FLAG_LABELS } from "@/lib/pipeline";

const PAGE = 25;

export function PreviewTab({ datasetId }: { datasetId: string }) {
  const [offset, setOffset] = useState(0);
  const preview = usePreview(datasetId, offset, PAGE);
  if (preview.isError) return <ErrorNotice error={preview.error} />;
  if (!preview.data) return <Loading />;
  const { columns, rows, total } = preview.data.data;
  return (
    <Panel
      title={`Rows ${formatCount(offset + 1)}–${formatCount(offset + rows.length)} of ${formatCount(total)}`}
      actions={
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            Previous
          </Button>
          <Button variant="secondary" size="sm" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
            Next
          </Button>
        </div>
      }
    >
      <Table
        caption="Dataset preview"
        head={["Row", ...columns]}
        rows={rows.map((row, i) => [
          offset + i + 1,
          ...row.map((value) => (value === null ? <span className="text-warning">missing</span> : String(value))),
        ])}
      />
    </Panel>
  );
}

function WithStatistics({
  datasetId,
  method = "pearson",
  children,
}: {
  datasetId: string;
  method?: "pearson" | "spearman";
  children: (statistics: DatasetStatistics) => React.ReactNode;
}) {
  const statistics = useStatistics(datasetId, method);
  if (statistics.isError) return <ErrorNotice error={statistics.error} />;
  if (!statistics.data) return <Loading label="Computing statistics…" />;
  return children(statistics.data.data);
}

export function ColumnsTab({ datasetId, rows }: { datasetId: string; rows: number }) {
  return (
    <WithStatistics datasetId={datasetId}>
      {({ columns, duplicate_rows }) => (
        <div className="space-y-4">
          <p className="text-muted">
            {formatCount(duplicate_rows)} duplicate row(s). They are kept; they add weight to clusters.
          </p>
          <Panel title="Columns">
            <Table
              caption="Column profile"
              head={["Column", "Type", "Missing", "Infinite", "Unique", "Notes"]}
              rows={columns.map((c) => [
                c.info.name,
                c.info.kind,
                `${formatCount(c.info.missing)} (${((100 * c.info.missing) / rows).toFixed(1)}%)`,
                formatCount(c.info.infinite),
                formatCount(c.unique),
                c.flags.map((f) => FLAG_LABELS[f] ?? f).join(", ") || "—",
              ])}
            />
          </Panel>
          <Panel title="Descriptive statistics">
            <p className="mb-2 text-xs text-muted">Finite values only. Standard deviation is the sample one (ddof = 1).</p>
            <Table
              caption="Descriptive statistics"
              head={["Column", "Count", "Mean", "Std", "Min", "Q1", "Median", "Q3", "Max"]}
              rows={columns
                .filter((c) => c.numeric)
                .map((c) => {
                  const n = c.numeric!;
                  return [c.info.name, formatCount(n.count), ...[n.mean, n.std, n.minimum, n.q1, n.median, n.q3, n.maximum].map((v) => formatNumber(v))];
                })}
            />
          </Panel>
        </div>
      )}
    </WithStatistics>
  );
}

export function DistributionsTab({ datasetId }: { datasetId: string }) {
  return (
    <WithStatistics datasetId={datasetId}>
      {({ columns }) => (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {columns.map((column) => (
            <Panel key={column.info.name} title={column.info.name}>
              {column.numeric && column.numeric.count > 0 ? (
                <Histogram label={column.info.name} summary={column.numeric} />
              ) : (
                <Table
                  caption={`Most frequent values of ${column.info.name}`}
                  head={["Value", "Rows"]}
                  rows={column.top_values.map(([value, count]) => [value, formatCount(count)])}
                />
              )}
            </Panel>
          ))}
        </div>
      )}
    </WithStatistics>
  );
}

export function CorrelationTab({ datasetId }: { datasetId: string }) {
  const [method, setMethod] = useState<"pearson" | "spearman">("pearson");
  return (
    <div className="space-y-4">
      <Segmented
        label="Correlation method"
        value={method}
        onChange={setMethod}
        options={[
          { value: "pearson", label: "Pearson (linear)" },
          { value: "spearman", label: "Spearman (rank)" },
        ]}
      />
      <WithStatistics datasetId={datasetId} method={method}>
        {({ correlation }) =>
          correlation.columns.length < 2 ? (
            <p className="text-muted">At least two numeric columns are needed.</p>
          ) : (
            <Panel title="Correlation between numeric columns">
              <p className="mb-2 text-xs text-muted">Pairwise complete rows. Blank cells are undefined (for example a constant column).</p>
              <CorrelationHeatmap columns={correlation.columns} values={correlation.values} />
              <details className="mt-3">
                <summary className="cursor-pointer text-xs text-muted">View as table</summary>
                <Table
                  caption="Correlation values"
                  head={[<span key="name" className="sr-only">Column</span>, ...correlation.columns]}
                  rows={correlation.columns.map((name, i) => [name, ...correlation.values[i]!.map((v) => formatNumber(v, 3))])}
                />
              </details>
            </Panel>
          )
        }
      </WithStatistics>
    </div>
  );
}

export function OutliersTab({ datasetId }: { datasetId: string }) {
  const [column, setColumn] = useState<string | null>(null);
  return (
    <WithStatistics datasetId={datasetId}>
      {({ columns }) => {
        const numeric = columns.filter((c) => c.numeric && c.numeric.count > 0);
        if (numeric.length === 0) return <p className="text-muted">There are no numeric columns.</p>;
        const chosen = numeric.find((c) => c.info.name === column) ?? numeric[0]!;
        return (
          <div className="space-y-4">
            <p className="text-muted">
              Descriptive only. Nothing is removed, and a flagged value is not necessarily wrong.
            </p>
            <Panel title="Flagged values per column">
              <Table
                caption="Outlier counts"
                head={["Column", "Outside 1.5 × IQR", "Robust |z| > 3.5"]}
                rows={numeric.map((c) => [
                  c.info.name,
                  formatCount(c.numeric!.iqr_outliers ?? 0),
                  c.numeric!.robust_z_outliers === null ? "n/a (zero MAD)" : formatCount(c.numeric!.robust_z_outliers),
                ])}
              />
            </Panel>
            <Panel title="Distribution">
              <div className="mb-3 max-w-xs">
                <Field label="Column">
                  {(props) => (
                    <Select {...props} value={chosen.info.name} onChange={(e) => setColumn(e.target.value)}>
                      {numeric.map((c) => (
                        <option key={c.info.name}>{c.info.name}</option>
                      ))}
                    </Select>
                  )}
                </Field>
              </div>
              <Histogram label={chosen.info.name} summary={chosen.numeric!} height={240} />
            </Panel>
          </div>
        );
      }}
    </WithStatistics>
  );
}
