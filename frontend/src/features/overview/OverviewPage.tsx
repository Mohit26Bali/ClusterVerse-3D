import { ArrowRight, RefreshCw } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { SessionGate } from "@/app/SessionGate";
import { useActiveDataset } from "@/app/useActiveDataset";
import { Button } from "@/components/ui/button";
import { PageHeader, Panel } from "@/components/ui/layout";
import { SampleList } from "@/features/data-explorer/DatasetSource";
import { ApiError } from "@/lib/api/client";
import { useHealth } from "@/lib/api/health";
import { formatCount } from "@/lib/format";
import { describePipeline } from "@/lib/pipeline";

function Start() {
  const navigate = useNavigate();
  const { dataset, pipeline } = useActiveDataset();
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Panel title={dataset ? "Continue your work" : "Start with your data"}>
        {dataset ? (
          <div className="space-y-3">
            <p>
              <span className="font-semibold">{dataset.name}</span>{" "}
              <span className="text-muted">{formatCount(dataset.n_rows)} rows × {dataset.n_columns} columns</span>
            </p>
            <p className="text-muted">{describePipeline(pipeline)}</p>
            <div className="flex flex-wrap gap-2">
              <Button asChild><Link to="/data">Explore data</Link></Button>
              <Button asChild variant="secondary"><Link to="/algorithms">Run algorithms</Link></Button>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-muted">
              Upload a CSV file, inspect it, choose how to prepare it, then compare what different algorithms find.
            </p>
            <Button asChild>
              <Link to="/data">Upload a file <ArrowRight aria-hidden className="size-4" /></Link>
            </Button>
          </div>
        )}
      </Panel>
      <Panel title="Sample datasets">
        <SampleList onDone={() => navigate("/data")} />
      </Panel>
    </div>
  );
}

function Engine() {
  const { data, error, isPending, isFetching, refetch } = useHealth();
  return (
    <Panel
      title="Computation engine"
      actions={
        <Button variant="secondary" size="sm" onClick={() => void refetch()} disabled={isFetching}>
          <RefreshCw aria-hidden className={isFetching ? "size-3 animate-spin" : "size-3"} />
          Check again
        </Button>
      }
    >
      {isPending && <p className="text-muted">Contacting the server…</p>}
      {error && (
        <div role="alert" className="space-y-1">
          <p className="text-error">{error.message}</p>
          <p className="text-muted">Start the backend on port 8000, then check again.</p>
          {error instanceof ApiError && error.requestId && (
            <p className="font-mono text-xs text-muted">Request {error.requestId}</p>
          )}
        </div>
      )}
      {data && !error && (
        <dl className="grid grid-cols-2 gap-x-8 gap-y-3 sm:grid-cols-4">
          {[
            ["ClusterVerse", data.data.app_version],
            ["Python", data.data.python_version],
            ...Object.entries(data.meta.versions),
          ].map(([name, value]) => (
            <div key={name}>
              <dt className="text-xs text-muted">{name}</dt>
              <dd className="font-mono tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </Panel>
  );
}

export function OverviewPage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Overview">Explore the hidden structure of your data.</PageHeader>
      <SessionGate>
        <Start />
      </SessionGate>
      <Engine />
    </div>
  );
}
