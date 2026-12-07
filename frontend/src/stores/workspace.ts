/** Client-side choices. Results stay in the server and the query cache, never in storage. */
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { Pipeline } from "@/lib/pipeline";

export interface SubmittedJob {
  jobId: string;
  /** The exact request, so results from earlier settings can be recognised. */
  body: string;
}

interface Workspace {
  datasetId: string | null;
  pipelines: Record<string, Pipeline>;
  jobs: Record<string, SubmittedJob>;
  selectDataset: (id: string | null) => void;
  setPipeline: (datasetId: string, pipeline: Pipeline) => void;
  setJob: (slot: string, job: SubmittedJob) => void;
  clearJob: (slot: string) => void;
  forgetDataset: (id: string) => void;
}

export const useWorkspace = create<Workspace>()(
  persist(
    (set) => ({
      datasetId: null,
      pipelines: {},
      jobs: {},
      selectDataset: (id) => set({ datasetId: id }),
      setPipeline: (datasetId, pipeline) =>
        set((s) => ({ pipelines: { ...s.pipelines, [datasetId]: pipeline } })),
      setJob: (slot, job) => set((s) => ({ jobs: { ...s.jobs, [slot]: job } })),
      clearJob: (slot) =>
        set((s) => ({ jobs: Object.fromEntries(Object.entries(s.jobs).filter(([k]) => k !== slot)) })),
      forgetDataset: (id) =>
        set((s) => ({
          datasetId: s.datasetId === id ? null : s.datasetId,
          pipelines: Object.fromEntries(Object.entries(s.pipelines).filter(([k]) => k !== id)),
          jobs: {},
        })),
    }),
    {
      name: "clusterverse-workspace",
      storage: createJSONStorage(() => localStorage),
      partialize: ({ datasetId, pipelines }) => ({ datasetId, pipelines }),
    },
  ),
);
