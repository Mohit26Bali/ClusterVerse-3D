import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { clusterTraces, displayIndices } from "@/components/charts/clusters";
import { ParamForm } from "@/features/algorithm-lab/ParamForm";
import { DEFAULTS, SCHEMAS } from "@/features/algorithm-lab/params";
import { MetricStat } from "@/features/algorithm-lab/Results";
import { pollDelay } from "@/lib/api/jobs";
import type { DatasetDetail, Metric } from "@/lib/api/types";
import { clusterStyle, CLUSTER_COLORS, NOISE_COLOR, OTHER_COLOR } from "@/lib/colors";
import { formatNumber, metricText } from "@/lib/format";
import { dataRequest, describePipeline, initialPipeline } from "@/lib/pipeline";

const metric = (patch: Partial<Metric>): Metric => ({
  value: 0.5, status: "ok", reason: null, n_used: 90, n_excluded: 0, distance: "euclidean",
  estimated: false, sample_size: null, sample_seed: null, ...patch,
});

describe("metrics", () => {
  it("never shows an unavailable metric as a number", () => {
    render(
      <dl>
        <MetricStat label="Davies-Bouldin" direction="lower is better" metric={metric({ value: null, status: "unavailable", reason: "coincident_centroids" })} />
      </dl>,
    );

    expect(screen.getByText("n/a")).toBeInTheDocument();
    expect(screen.getByText("Two clusters share a centroid.")).toBeInTheDocument();
    expect(screen.queryByText("0")).not.toBeInTheDocument();
  });

  it("states excluded noise and estimates next to the value", () => {
    const { note } = metricText(metric({ n_excluded: 10, estimated: true, sample_size: 50 }));

    expect(note).toContain("10.0% of rows (noise) excluded");
    expect(note).toContain("Estimate from 50 sampled points");
  });

  it("formats missing and extreme numbers", () => {
    expect([formatNumber(null), formatNumber(0), formatNumber(0.123456), formatNumber(1234567)]).toEqual(["n/a", "0", "0.1235", "1.23e+6"]);
  });
});

describe("pipeline", () => {
  const dataset = {
    id: "ds_1",
    columns: [{ name: "a", kind: "numeric" }, { name: "t", kind: "text" }],
  } as unknown as DatasetDetail;

  it("selects only numeric features and never picks scaling or gap handling", () => {
    const pipeline = initialPipeline(dataset);

    expect(pipeline).toMatchObject({ features: ["a"], scaler: null, missing: "reject", non_finite: "reject" });
    expect(dataRequest("ds_1", pipeline)).toBeNull();
    expect(describePipeline(pipeline)).toContain("scaling not chosen");
  });

  it("states every transformation", () => {
    const pipeline = { ...initialPipeline(dataset), scaler: "robust" as const, missing: "drop_rows" as const, sampleSize: 100 };

    expect(describePipeline(pipeline)).toBe("1 feature · missing: drop rows · scaling: Robust · sample of 100");
    expect(dataRequest("ds_1", pipeline)?.sampling).toEqual({ size: 100, seed: 0 });
  });
});

describe("parameter forms", () => {
  it.each([
    ["kmeans", { k: 0 }],
    ["kmeans", { k: 2.5 }],
    ["kmeans", { tol: -1 }],
    ["dbscan", { eps: 0 }],
    ["dbscan", { min_samples: Number.NaN }],
    ["hierarchical", { linkage: "ward", metric: "cosine" }],
  ] as const)("rejects invalid %s settings %o", (algorithm, patch) => {
    expect(SCHEMAS[algorithm].safeParse({ ...DEFAULTS[algorithm], ...patch }).success).toBe(false);
  });

  it("accepts the defaults", () => {
    for (const name of ["kmeans", "dbscan", "hierarchical"] as const) {
      expect(SCHEMAS[name].safeParse(DEFAULTS[name]).success).toBe(true);
    }
  });

  it("blocks submission and explains the problem", async () => {
    const run = vi.fn();
    const user = userEvent.setup();
    render(<ParamForm algorithm="dbscan" initial={DEFAULTS.dbscan} disabled={false} onChange={() => undefined} onRun={run} />);

    await user.clear(screen.getByLabelText("Epsilon (ε)"));
    await user.type(screen.getByLabelText("Epsilon (ε)"), "0");
    await user.click(screen.getByRole("button", { name: "Run clustering" }));

    expect(await screen.findByText("Must be above zero.")).toBeInTheDocument();
    expect(run).not.toHaveBeenCalled();
  });
});

describe("cluster drawing", () => {
  const input = {
    coordinates: [[0, 0], [1, 1], [5, 5], [9, 9]],
    labels: [0, 0, 1, -1],
    rowIndices: [0, 1, 3, 4],
    axisLabels: ["x", "y"],
    centroids: null,
    highlight: null,
  };

  it("gives each cluster its own colour, shape and number, and noise its own mark", () => {
    const { traces } = clusterTraces(input);
    const markers = traces.map((t) => t as { name?: string; text?: string[]; marker?: { color: string } });

    expect(markers.map((t) => t.name).slice(0, 3)).toEqual(["Noise (1)", "Cluster 0 (2)", "Cluster 1 (1)"]);
    expect(markers[0]!.marker!.color).toBe(NOISE_COLOR);
    expect(markers[2]!.text![0]).toBe("Row 4 · Cluster 1");
    expect(markers[3]!.text).toEqual(["0", "1"]);
  });

  it("draws numbers last and beside centroid markers", () => {
    const { traces } = clusterTraces({ ...input, centroids: [[0.5, 0.5], [5, 5]] });

    expect(traces.at(-1)).toMatchObject({ mode: "text", textposition: "top right" });
    expect(traces.at(-2)).toMatchObject({ name: "Centroids" });
  });

  it("keeps a cluster's style stable and never cycles hues", () => {
    expect(clusterStyle(2).color).toBe(CLUSTER_COLORS[2]);
    expect(clusterStyle(8).color).toBe(OTHER_COLOR);
    expect(new Set(CLUSTER_COLORS.map((_, i) => clusterStyle(i).symbol3d)).size).toBe(8);
  });

  it("thins points for display only, evenly", () => {
    expect(displayIndices(10, 5)).toEqual([0, 2, 4, 6, 8]);
    expect(displayIndices(3, 5)).toEqual([0, 1, 2]);
  });

  it("backs off while polling, up to a ceiling", () => {
    expect(pollDelay(0)).toBeLessThan(pollDelay(5));
    expect(pollDelay(100)).toBe(1500);
  });
});
