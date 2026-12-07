import { Link } from "react-router";
import { describePipeline } from "@/lib/pipeline";
import { useActiveDataset } from "./useActiveDataset";

/** Always visible, so that no transformation is hidden. */
export function PipelineStatus() {
  const { dataset, pipeline } = useActiveDataset();
  if (!dataset) return <p className="text-xs text-muted">No dataset loaded · No preprocessing applied</p>;
  return (
    <p className="min-w-0 text-xs text-muted">
      <Link to="/data" className="font-medium text-text underline-offset-2 hover:underline">
        {dataset.name}
      </Link>{" "}
      · {dataset.n_rows.toLocaleString("en")} rows ·{" "}
      <Link to="/data?tab=preprocessing" className="text-cyan underline-offset-2 hover:underline">
        {describePipeline(pipeline)}
      </Link>
    </p>
  );
}
