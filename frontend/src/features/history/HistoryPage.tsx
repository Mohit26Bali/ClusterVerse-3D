import { History } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { SessionGate } from "@/app/SessionGate";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input } from "@/components/ui/fields";
import { PageHeader, Panel, Table } from "@/components/ui/layout";
import { useDeleteExperiment, useExperimentComparison, useExperiments } from "@/lib/api/experiments";
import type { ExperimentSummary } from "@/lib/api/types";
import { formatCount, formatDuration, formatNumber, metricText } from "@/lib/format";
import { ExperimentView } from "./ExperimentView";

const PAGE = 25;
const MAX_COMPARED = 6;

function Comparison({ ids }: { ids: string[] }) {
  const query = useExperimentComparison(ids);
  if (query.isError) return <ErrorNotice error={query.error} />;
  if (!query.data) return <Loading label="Comparing…" />;
  const { runs, comparable, differences, agreements } = query.data.data;
  const name = (i: number) => `${runs[i]!.experiment_name} · ${runs[i]!.run.algorithm}`;
  return (
    <Panel title="Saved experiments side by side">
      {!comparable && (
        <div className="mb-3">
          <Warnings
            items={[{ code: "NOT_COMPARABLE", message: `Metric values are not directly comparable. ${differences.join(" ")}` }]}
          />
        </div>
      )}
      <Table
        caption="Compared experiments"
        head={["Run", "Clusters", "Noise", "Silhouette", "Davies-Bouldin", "Calinski-Harabasz", "Fit time"]}
        rows={runs.map((r, i) => [
          name(i),
          r.run.n_clusters,
          `${r.run.noise_percent.toFixed(1)}%`,
          metricText(r.evaluation.silhouette).value,
          metricText(r.evaluation.davies_bouldin).value,
          metricText(r.evaluation.calinski_harabasz).value,
          formatDuration(r.run.fit_ms),
        ])}
      />
      {agreements.length > 0 && (
        <div className="mt-3">
          <Table
            caption="Agreement between saved runs"
            head={["Pair", "Adjusted Rand index", "Rows compared"]}
            rows={agreements.map((a) => [`${name(a.first)} / ${name(a.second)}`, formatNumber(a.agreement.ari), formatCount(a.agreement.n_used)])}
          />
        </div>
      )}
    </Panel>
  );
}

function Actions({ item, onOpen, onDeleted }: { item: ExperimentSummary; onOpen: () => void; onDeleted: () => void }) {
  const remove = useDeleteExperiment();
  const [confirming, setConfirming] = useState(false);
  const link = "rounded-control border border-border px-2 py-1 font-sans hover:border-violet";
  return (
    <span className="flex items-center gap-2">
      <Button size="sm" variant="secondary" onClick={onOpen} aria-label={`Open ${item.name}`}>Open</Button>
      <a className={link} href={`/api/experiments/${item.id}/export?format=csv`} download aria-label={`Export ${item.name} as CSV`}>CSV</a>
      <a className={link} href={`/api/experiments/${item.id}/export?format=json`} download aria-label={`Export ${item.name} as JSON`}>JSON</a>
      {confirming ? (
        <>
          <Button size="sm" onClick={() => remove.mutate(item.id, { onSuccess: onDeleted })}>Confirm delete</Button>
          <Button size="sm" variant="secondary" onClick={() => setConfirming(false)}>Keep</Button>
        </>
      ) : (
        <Button size="sm" variant="secondary" onClick={() => setConfirming(true)} aria-label={`Delete ${item.name}`}>Delete</Button>
      )}
    </span>
  );
}

function Browser() {
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [compared, setCompared] = useState<string[]>([]);
  const [search, setSearch] = useSearchParams();
  const open = search.get("open");
  const query = useExperiments(offset, PAGE);

  if (query.isError) return <ErrorNotice error={query.error} />;
  if (!query.data) return <Loading />;
  const { items, total } = query.data.data;
  if (total === 0) {
    return (
      <EmptyState icon={History} title="No saved experiments">
        Run an algorithm or a comparison, then save it. It will appear here.
      </EmptyState>
    );
  }
  const needle = filter.trim().toLowerCase();
  const visible = items.filter((i) => !needle || `${i.name} ${i.dataset_name} ${i.runs.map((r) => r.algorithm).join(" ")}`.toLowerCase().includes(needle));
  const forget = (id: string) => {
    setPicked((p) => p.filter((x) => x !== id));
    setCompared([]);
    if (open === id) setSearch({}, { replace: true });
  };

  return (
    <div className="space-y-4">
      <Panel
        title={`${formatCount(total)} saved`}
        actions={
          <Button size="sm" disabled={picked.length < 2 || picked.length > MAX_COMPARED} onClick={() => setCompared(picked)}>
            Compare selected ({picked.length})
          </Button>
        }
      >
        <div className="mb-3 max-w-xs">
          <Field label="Filter this page" hint="Name, dataset or algorithm.">
            {(props) => <Input {...props} value={filter} onChange={(e) => setFilter(e.target.value)} />}
          </Field>
        </div>
        <Table
          caption="Saved experiments"
          head={["Compare", "Name", "Dataset", "Saved", "Runs", "Actions"]}
          rows={visible.map((item) => [
            <Checkbox
              key="pick"
              label={<span className="sr-only">Select {item.name}</span>}
              checked={picked.includes(item.id)}
              onChange={(e) => setPicked((p) => (e.target.checked ? [...p, item.id] : p.filter((x) => x !== item.id)))}
            />,
            item.name,
            item.dataset_name,
            new Date(item.created_at).toLocaleString(),
            item.runs.map((r) => `${r.algorithm} (${r.n_clusters})`).join(", "),
            <Actions key="actions" item={item} onOpen={() => setSearch({ open: item.id })} onDeleted={() => forget(item.id)} />,
          ])}
        />
        {total > PAGE && (
          <div className="mt-3 flex gap-2">
            <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>Newer</Button>
            <Button size="sm" variant="secondary" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>Older</Button>
          </div>
        )}
      </Panel>
      {compared.length >= 2 && <Comparison ids={compared} />}
      {open && <ExperimentView key={open} id={open} />}
    </div>
  );
}

export function HistoryPage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Experiment History">Reopen, compare and export saved runs.</PageHeader>
      <SessionGate>
        <Browser />
      </SessionGate>
    </div>
  );
}
