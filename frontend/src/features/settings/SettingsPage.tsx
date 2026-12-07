import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { SessionGate } from "@/app/SessionGate";
import { ErrorNotice } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/fields";
import { PageHeader, Panel, Table } from "@/components/ui/layout";
import { apiRequest } from "@/lib/api/client";
import { SESSION_KEY, useSession } from "@/lib/api/session";
import { formatCount } from "@/lib/format";
import { useTheme } from "@/lib/theme";
import { useWorkspace } from "@/stores/workspace";

const LIMIT_LABELS: Record<string, string> = {
  max_upload_bytes: "Upload size (MB)",
  max_excel_unpacked_bytes: "Excel size once unpacked (MB)",
  max_excel_cells: "Excel cells",
  max_rows: "Rows per upload",
  max_columns: "Columns per upload",
  max_rows_kmeans: "K-Means rows",
  max_rows_dbscan: "DBSCAN rows",
  max_neighbor_pairs: "DBSCAN neighbour pairs",
  max_rows_hierarchical: "Hierarchical rows",
  max_rows_tsne: "t-SNE rows",
  max_rows_umap: "UMAP rows",
  max_rows_exact_silhouette: "Exact silhouette up to (rows)",
  max_points_3d: "Points drawn in 3D",
  max_rows_kmeans_simulator: "K-Means simulator rows",
  max_rows_dbscan_simulator: "DBSCAN simulator rows",
  max_rows_hierarchical_simulator: "Hierarchical simulator rows",
};

function DeleteData() {
  const client = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const remove = useMutation({
    mutationFn: () => apiRequest<void>("/api/session", { method: "DELETE" }),
    onSuccess: async () => {
      useWorkspace.setState({ datasetId: null, pipelines: {}, jobs: {} });
      setConfirming(false);
      // Start a fresh session without blanking this page, then drop everything cached from the old one.
      await client.refetchQueries({ queryKey: SESSION_KEY });
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== SESSION_KEY[0] });
    },
  });
  return (
    <Panel title="Your session data">
      <p className="mb-3 text-muted">
        Deleting removes every dataset, saved experiment and running job of this browser session. It cannot be undone.
      </p>
      {confirming ? (
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => remove.mutate()} disabled={remove.isPending}>Yes, delete everything</Button>
          <Button variant="secondary" onClick={() => setConfirming(false)}>Cancel</Button>
        </div>
      ) : (
        <Button variant="secondary" onClick={() => { setConfirming(true); remove.reset(); }}>Delete my session data</Button>
      )}
      {remove.error && <ErrorNotice error={remove.error} />}
      {remove.isSuccess && <p role="status" className="mt-2 text-success">Everything was deleted.</p>}
    </Panel>
  );
}

function Content() {
  const session = useSession().data!.data;
  const { theme, setTheme } = useTheme();
  return (
    <div className="space-y-4">
      <Panel title="Privacy and retention">
        <ul className="list-disc space-y-1 pl-5">
          <li>Uploaded files are deleted after {session.dataset_ttl_hours} hours without use, or when you delete them.</li>
          <li>Saved experiments stay until you delete them. They hold settings, labels and metrics, not raw feature values.</li>
          <li>A cookie keeps your data separate from other browsers. It is not a login and offers no password protection.</li>
        </ul>
      </Panel>
      <Panel title="Limits">
        <p className="mb-2 text-xs text-muted">Set on the server. Operations over a limit are refused, never silently shortened.</p>
        <Table
          caption="Server limits"
          head={["Limit", "Value"]}
          rows={Object.entries(session.limits).map(([key, value]) => [
            LIMIT_LABELS[key] ?? key,
            formatCount(key.endsWith("_bytes") ? Math.round(value / 1_048_576) : value),
          ])}
        />
      </Panel>
      <Panel title="Appearance">
        <Segmented
          label="Theme"
          value={theme}
          onChange={setTheme}
          options={[{ value: "standard", label: "Standard" }, { value: "neon", label: "Neon" }]}
        />
        <p className="mt-2 text-xs text-muted">
          Neon brightens the interface and adds glow to panels, buttons and centroid markers. Data points never glow, and both themes use cluster colours that were checked for colour-vision differences and contrast. Switching rebuilds the page, so text typed into a field is lost.
        </p>
      </Panel>
      <Panel title="Motion">
        <p className="text-muted">Animations follow your operating system’s “reduce motion” setting. Simulators move only when you press Play or step.</p>
      </Panel>
      <DeleteData />
    </div>
  );
}

export function SettingsPage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Settings">Limits, retention and your data.</PageHeader>
      <SessionGate>
        <Content />
      </SessionGate>
    </div>
  );
}
