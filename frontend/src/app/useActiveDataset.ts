import { useEffect } from "react";
import { ApiError } from "@/lib/api/client";
import { useDataset } from "@/lib/api/datasets";
import { initialPipeline } from "@/lib/pipeline";
import { useWorkspace } from "@/stores/workspace";

/** The selected dataset and its pipeline. A dataset the server no longer has is forgotten. */
export function useActiveDataset() {
  const datasetId = useWorkspace((s) => s.datasetId);
  const pipeline = useWorkspace((s) => (s.datasetId ? s.pipelines[s.datasetId] : undefined));
  const setPipeline = useWorkspace((s) => s.setPipeline);
  const forget = useWorkspace((s) => s.forgetDataset);
  const query = useDataset(datasetId);
  const dataset = query.data?.data;

  const gone = query.error instanceof ApiError && query.error.status === 404;
  useEffect(() => {
    if (gone && datasetId) forget(datasetId);
  }, [gone, datasetId, forget]);

  useEffect(() => {
    if (dataset && !pipeline) setPipeline(dataset.id, initialPipeline(dataset));
  }, [dataset, pipeline, setPipeline]);

  return { datasetId, dataset, pipeline, warnings: query.data?.warnings ?? [], query };
}
