import { useNavigate } from "react-router";
import { ErrorNotice, Loading } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Panel, Table } from "@/components/ui/layout";
import { Results } from "@/features/algorithm-lab/Results";
import { ComparisonView } from "@/features/comparison/ComparisonView";
import { PCADetails, TSNEDetails } from "@/features/visual-lab/details";
import { ProjectionPlot } from "@/features/visual-lab/ProjectionPlot";
import { submitJob } from "@/lib/api/jobs";
import { useExperiment } from "@/lib/api/experiments";
import type { ExperimentDetail } from "@/lib/api/types";
import { describePipeline, type Pipeline } from "@/lib/pipeline";
import { useWorkspace } from "@/stores/workspace";
import { useMutation } from "@tanstack/react-query";

interface SavedRequest {
  preprocessing: Omit<Pipeline, "sampleSize" | "sampleSeed">;
  sampling: { size: number; seed: number } | null;
  algorithm?: { name: string; params: object };
  algorithms?: { name: string; params: object }[];
  space?: { type: string };
}

const pipelineOf = (request: SavedRequest): Pipeline => ({
  ...request.preprocessing,
  sampleSize: request.sampling?.size ?? null,
  sampleSeed: request.sampling?.seed ?? 0,
});

function Rerun({ detail }: { detail: ExperimentDetail }) {
  const navigate = useNavigate();
  const { selectDataset, setPipeline, setJob } = useWorkspace();
  const request = detail.experiment.request as unknown as SavedRequest;
  const isRun = detail.experiment.kind === "cluster_run";
  const rerun = useMutation({
    mutationFn: async () => {
      const body = { ...request, dataset_id: detail.dataset_id! };
      const path = isRun ? "/api/clustering/run" : "/api/clustering/compare";
      return { body, jobId: await submitJob(path, body) };
    },
    onSuccess: ({ body, jobId }) => {
      const id = detail.dataset_id!;
      selectDataset(id);
      setPipeline(id, pipelineOf(request));
      const slot = isRun ? `run:${id}:${request.algorithm!.name}` : `compare:${id}`;
      setJob(slot, { jobId, body: JSON.stringify(body) });
      navigate(isRun ? `/algorithms?algorithm=${request.algorithm!.name}` : "/compare");
    },
  });
  if (!detail.dataset_id) {
    return (
      <p className="text-warning">
        The raw data is no longer in this session. Upload the same file again to redraw plots or rerun; stored results remain below.
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <Button onClick={() => rerun.mutate()} disabled={rerun.isPending}>Run again with these settings</Button>
      {rerun.error && <ErrorNotice error={rerun.error} />}
    </div>
  );
}

export function ExperimentView({ id }: { id: string }) {
  const query = useExperiment(id);
  if (query.isError) return <ErrorNotice error={query.error} />;
  if (!query.data) return <Loading label="Opening experiment…" />;
  const detail = query.data.data;
  const { experiment } = detail;
  const request = experiment.request as unknown as SavedRequest;
  const { result, embedding } = experiment;
  const data = detail.dataset_id
    ? { dataset_id: detail.dataset_id, preprocessing: request.preprocessing, sampling: request.sampling }
    : null;
  const algorithms = request.algorithm ? [request.algorithm] : (request.algorithms ?? []);

  return (
    <div className="space-y-4">
      <Panel title={experiment.name}>
        <p className="text-muted">
          {experiment.dataset_name} · saved {new Date(experiment.created_at).toLocaleString()} · {describePipeline(pipelineOf(request))}
          {result.context.space === "reduced" && " · clustered in a projection"}
        </p>
        <div className="my-3">
          <Table
            caption="Saved settings"
            head={["Algorithm", "Parameters"]}
            rows={algorithms.map((a) => [a.name, Object.entries(a.params).map(([k, v]) => `${k}=${String(v)}`).join(", ")])}
          />
        </div>
        <p className="mb-3 break-all font-mono text-xs text-muted">
          {Object.entries(result.context.versions).map(([k, v]) => `${k} ${v}`).join(" · ")} · {result.context.threads} thread(s)
          <br />
          {result.context.fingerprint}
        </p>
        <Rerun key={experiment.id} detail={detail} />
      </Panel>
      {result.kind === "cluster_run" ? (
        <Results result={result} data={result.context.space === "reduced" ? null : data} />
      ) : (
        <ComparisonView result={result} data={result.context.space === "reduced" ? null : data} />
      )}
      {embedding && (
        <>
          <Panel title="Saved projection">
            <p className="mb-2 text-muted">{embedding.caveat}</p>
            <ProjectionPlot
              label="Saved projection"
              coordinates={embedding.coordinates}
              rowIndices={embedding.context.row_indices}
              axisLabels={embedding.coordinates[0]!.map((_, i) => `${embedding.method} ${i + 1}`)}
              colouring={result.kind === "cluster_run" ? { type: "clusters", labels: result.run.labels, centroids: null, highlight: null } : { type: "none" }}
              equal
            />
          </Panel>
          {embedding.pca && <PCADetails result={embedding} />}
          {embedding.tsne && <TSNEDetails result={embedding} />}
        </>
      )}
    </div>
  );
}
