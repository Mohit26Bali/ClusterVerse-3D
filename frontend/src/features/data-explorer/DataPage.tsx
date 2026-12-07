import { useState } from "react";
import { useSearchParams } from "react-router";
import { SessionGate } from "@/app/SessionGate";
import { useActiveDataset } from "@/app/useActiveDataset";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/fields";
import { PageHeader } from "@/components/ui/layout";
import { formatCount } from "@/lib/format";
import { PreprocessingLab } from "@/features/preprocessing/PreprocessingLab";
import { DatasetSource } from "./DatasetSource";
import { ColumnsTab, CorrelationTab, DistributionsTab, OutliersTab, PreviewTab } from "./tabs";

const TABS = [
  { value: "preview", label: "Preview" },
  { value: "columns", label: "Columns" },
  { value: "distributions", label: "Distributions" },
  { value: "correlation", label: "Correlation" },
  { value: "outliers", label: "Outliers" },
  { value: "preprocessing", label: "Preprocessing" },
] as const;

type Tab = (typeof TABS)[number]["value"];

function Explorer() {
  const { datasetId, dataset, pipeline, warnings, query } = useActiveDataset();
  const [params, setParams] = useSearchParams();
  const [choosing, setChoosing] = useState(false);
  const tab = (TABS.find((t) => t.value === params.get("tab"))?.value ?? "preview") as Tab;

  if (!datasetId) return <DatasetSource />;
  if (query.isError) return <ErrorNotice error={query.error} />;
  if (!dataset || !pipeline) return <Loading label="Loading dataset…" />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p>
          <span className="font-semibold">{dataset.name}</span>{" "}
          <span className="text-muted">
            {formatCount(dataset.n_rows)} rows × {dataset.n_columns} columns ·{" "}
            {dataset.sheet
              ? `Excel sheet “${dataset.sheet}”`
              : `${dataset.encoding} · delimiter “${dataset.delimiter === "\t" ? "tab" : dataset.delimiter}” · decimal “${dataset.decimal}”`}
          </span>
        </p>
        <Button variant="secondary" size="sm" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
          {choosing ? "Close" : "Change dataset"}
        </Button>
      </div>
      {choosing && <DatasetSource onDone={() => setChoosing(false)} />}
      <Warnings items={warnings} />
      <Segmented label="Data views" value={tab} options={[...TABS]} onChange={(value) => setParams({ tab: value }, { replace: true })} />
      <div key={dataset.id}>
        {tab === "preview" && <PreviewTab datasetId={dataset.id} />}
        {tab === "columns" && <ColumnsTab datasetId={dataset.id} rows={dataset.n_rows} />}
        {tab === "distributions" && <DistributionsTab datasetId={dataset.id} />}
        {tab === "correlation" && <CorrelationTab datasetId={dataset.id} />}
        {tab === "outliers" && <OutliersTab datasetId={dataset.id} />}
        {tab === "preprocessing" && <PreprocessingLab dataset={dataset} pipeline={pipeline} />}
      </div>
    </div>
  );
}

export function DataPage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Data Explorer">Inspect your data, then decide exactly how it is prepared.</PageHeader>
      <SessionGate>
        <Explorer />
      </SessionGate>
    </div>
  );
}
