import { useState } from "react";
import { Link } from "react-router";
import { Histogram } from "@/components/charts/basic";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select } from "@/components/ui/fields";
import { Panel, Stat, Table } from "@/components/ui/layout";
import { usePreprocessingPreview } from "@/lib/api/datasets";
import type { DatasetDetail } from "@/lib/api/types";
import { formatCount, formatNumber } from "@/lib/format";
import {
  dataRequest,
  MISSING_LABELS,
  NON_FINITE_LABELS,
  SCALERS,
  type Missing,
  type NonFinite,
  type Pipeline,
  type Scaler,
} from "@/lib/pipeline";
import { useWorkspace } from "@/stores/workspace";

function Features({ dataset, pipeline, update }: Props) {
  const chosen = new Set(pipeline.features);
  const numeric = dataset.columns.filter((c) => c.kind === "numeric").map((c) => c.name);
  return (
    <Panel
      title={`Features (${pipeline.features.length} selected)`}
      actions={
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" onClick={() => update({ features: numeric })}>All numeric</Button>
          <Button variant="secondary" size="sm" onClick={() => update({ features: [] })}>Clear</Button>
        </div>
      }
    >
      <fieldset className="max-h-72 space-y-1.5 overflow-auto">
        <legend className="sr-only">Features used for clustering</legend>
        {dataset.columns.map((column) => (
          <Checkbox
            key={column.name}
            disabled={column.kind !== "numeric"}
            checked={chosen.has(column.name)}
            onChange={(e) =>
              update({
                features: dataset.columns
                  .map((c) => c.name)
                  .filter((name) => (name === column.name ? e.target.checked : chosen.has(name))),
              })
            }
            label={
              <span>
                {column.name}{" "}
                <span className="text-xs text-muted">
                  {column.kind !== "numeric" && `${column.kind}: not used, categories are never turned into numbers`}
                  {column.missing > 0 && column.kind === "numeric" && `${formatCount(column.missing)} missing`}
                </span>
              </span>
            }
          />
        ))}
      </fieldset>
    </Panel>
  );
}

interface Props {
  dataset: DatasetDetail;
  pipeline: Pipeline;
  update: (patch: Partial<Pipeline>) => void;
}

function Handling({ pipeline, update }: Props) {
  return (
    <Panel title="Gaps and sampling">
      <div className="space-y-3">
        <Field label="Missing values" hint="Mean or median filling shrinks variance and can create an artificial dense spot.">
          {(props) => (
            <Select {...props} value={pipeline.missing} onChange={(e) => update({ missing: e.target.value as Missing })}>
              {Object.entries(MISSING_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Infinite values">
          {(props) => (
            <Select {...props} value={pipeline.non_finite} onChange={(e) => update({ non_finite: e.target.value as NonFinite })}>
              {Object.entries(NON_FINITE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          )}
        </Field>
        <Checkbox label="Remove constant features" checked={pipeline.drop_constant} onChange={(e) => update({ drop_constant: e.target.checked })} />
        <Checkbox
          label="Work on a random sample"
          checked={pipeline.sampleSize !== null}
          onChange={(e) => update({ sampleSize: e.target.checked ? 1000 : null })}
        />
        {pipeline.sampleSize !== null && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Sample size">
              {(props) => <Input {...props} type="number" min={2} value={pipeline.sampleSize ?? ""} onChange={(e) => update({ sampleSize: Math.max(2, Math.floor(Number(e.target.value)) || 2) })} />}
            </Field>
            <Field label="Sample seed">
              {(props) => <Input {...props} type="number" min={0} value={pipeline.sampleSeed} onChange={(e) => update({ sampleSeed: Math.max(0, Math.floor(Number(e.target.value)) || 0) })} />}
            </Field>
          </div>
        )}
      </div>
    </Panel>
  );
}

function Scaling({ pipeline, update }: Props) {
  return (
    <Panel title="Scaling">
      <fieldset className="grid gap-2 sm:grid-cols-2">
        <legend className="sr-only">Scaling method</legend>
        {(Object.keys(SCALERS) as Scaler[]).map((name) => (
          <label key={name} className="flex cursor-pointer gap-3 rounded-card border border-border p-3 has-[:checked]:border-violet has-[:checked]:bg-elevated">
            <input type="radio" name="scaler" className="mt-1 accent-violet" checked={pipeline.scaler === name} onChange={() => update({ scaler: name })} />
            <span>
              <span className="block font-medium">{SCALERS[name].label}</span>
              <span className="block font-mono text-xs text-cyan">{SCALERS[name].formula}</span>
              <span className="block text-xs text-muted">{SCALERS[name].note}</span>
            </span>
          </label>
        ))}
      </fieldset>
    </Panel>
  );
}

function Effect({ datasetId, pipeline }: { datasetId: string; pipeline: Pipeline }) {
  const request = dataRequest(datasetId, pipeline);
  const preview = usePreprocessingPreview(request && { ...request, sampling: null });
  const [feature, setFeature] = useState<string | null>(null);

  if (!request) {
    return (
      <p role="status" className="rounded-card border border-dashed border-border p-4 text-muted">
        {pipeline.features.length === 0 ? "Select at least one feature." : "Choose a scaling method to see its effect."}
      </p>
    );
  }
  if (preview.isError) return <ErrorNotice error={preview.error} />;
  if (!preview.data) return <Loading label="Previewing…" />;
  const { report, summaries } = preview.data.data;
  const chosen = summaries.find((s) => s.feature === feature) ?? summaries[0]!;

  return (
    <div className={preview.isPlaceholderData ? "space-y-4 opacity-50" : "space-y-4"}>
      <Warnings items={preview.data.warnings} />
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Rows used" value={formatCount(report.rows_out)} note={`of ${formatCount(report.rows_in)}`} />
        <Stat label="Rows dropped" value={formatCount(report.rows_dropped)} />
        <Stat label="Values imputed" value={formatCount(report.cells_imputed)} note={`in ${formatCount(report.rows_affected_by_imputation)} rows`} />
        <Stat label="Features used" value={preview.data.data.features.length} note={report.removed_constant_features.length ? `Removed: ${report.removed_constant_features.join(", ")}` : undefined} />
      </dl>
      {report.changes.length > 0 && (
        <Panel title="Modified features">
          <Table
            caption="Modified features"
            head={["Feature", "Infinite values", "Imputed", "Fill value"]}
            rows={report.changes.map((c) => [c.feature, c.non_finite, c.imputed, formatNumber(c.fill_value)])}
          />
        </Panel>
      )}
      <Panel title="Before and after">
        <div className="mb-3 max-w-xs">
          <Field label="Feature">
            {(props) => (
              <Select {...props} value={chosen.feature} onChange={(e) => setFeature(e.target.value)}>
                {summaries.map((s) => <option key={s.feature}>{s.feature}</option>)}
              </Select>
            )}
          </Field>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <h3 className="text-xs font-medium text-muted">Uploaded values</h3>
            <Histogram label={`${chosen.feature} as uploaded`} summary={chosen.before} />
          </div>
          <div>
            <h3 className="text-xs font-medium text-muted">Values algorithms receive</h3>
            <Histogram label={`${chosen.feature} after preprocessing`} summary={chosen.after} />
          </div>
        </div>
        <div className="mt-3">
          <Table
            caption="Scaling parameters"
            head={["Feature", "Center", "Scale", "New min", "New max"]}
            rows={summaries.map((s) => [s.feature, formatNumber(s.center), formatNumber(s.scale), formatNumber(s.after.minimum), formatNumber(s.after.maximum)])}
          />
        </div>
      </Panel>
      <Button asChild>
        <Link to="/algorithms">Continue to Algorithm Lab</Link>
      </Button>
    </div>
  );
}

export function PreprocessingLab({ dataset, pipeline }: { dataset: DatasetDetail; pipeline: Pipeline }) {
  const setPipeline = useWorkspace((s) => s.setPipeline);
  const update = (patch: Partial<Pipeline>) => setPipeline(dataset.id, { ...pipeline, ...patch });
  const props = { dataset, pipeline, update };
  return (
    <div className="space-y-4">
      <p className="text-muted">The uploaded file is never changed. These settings build a new table for each computation.</p>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Features {...props} />
        <Handling {...props} />
      </div>
      <Scaling {...props} />
      <Effect datasetId={dataset.id} pipeline={pipeline} />
    </div>
  );
}
