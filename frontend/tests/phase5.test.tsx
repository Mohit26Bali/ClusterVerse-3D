import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { insights, runNames } from "@/features/comparison/insights";
import { dbscanState, describeDbscanEvent, type DBSCANEvent } from "@/features/learn/replay";
import { usePlayback } from "@/features/learn/usePlayback";
import { coordinatesCsv, DEFAULT_SETTINGS, reductionSpec } from "@/features/visual-lab/reductions";
import type { ComparisonResult } from "@/lib/api/types";

const event = (patch: Partial<DBSCANEvent>): DBSCANEvent => ({
  type: "expand", row: 0, cluster: 0, neighbours: [0, 1], added_core: [], added_border: [], ...patch,
});

describe("DBSCAN replay", () => {
  const events = [
    event({ type: "not_core", row: 3, cluster: null }),
    event({ type: "start_cluster", row: 0 }),
    event({ row: 0, added_core: [1], added_border: [3] }),
  ];

  it("rebuilds the state after any number of recorded events", () => {
    expect(dbscanState(events, 4, 0)).toEqual([-1, -1, -1, -1]);
    expect(dbscanState(events, 4, 1)).toEqual([-1, -1, -1, -1]);
    expect(dbscanState(events, 4, 2)).toEqual([0, -1, -1, -1]);
    expect(dbscanState(events, 4, 3)).toEqual([0, 0, -1, 0]);
  });

  it("explains each event with its real counts", () => {
    const name = (i: number) => `row ${i + 1}`;

    expect(describeDbscanEvent(events[0]!, name, 5)).toContain("fewer than 5");
    expect(describeDbscanEvent(events[2]!, name, 5)).toContain("2 new member(s)");
  });
});

describe("playback", () => {
  it("steps through states, stops at the end and restarts from the beginning", () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => usePlayback(3, 100));

    act(() => result.current.play());
    act(() => vi.advanceTimersByTime(100));
    act(() => vi.advanceTimersByTime(100));
    expect([result.current.step, result.current.playing]).toEqual([2, false]);

    act(() => result.current.play());
    expect(result.current.step).toBe(0);
    act(() => result.current.seek(99));
    expect(result.current.step).toBe(2);
    vi.useRealTimers();
  });
});

describe("projection requests", () => {
  it("only sends parameters belonging to the method", () => {
    expect(reductionSpec("pca", DEFAULT_SETTINGS)).toEqual({ name: "pca", params: { n_components: 2 } });
    expect(Object.keys(reductionSpec("umap", DEFAULT_SETTINGS)!.params)).not.toContain("perplexity");
  });

  it.each([
    ["tsne", { maxIter: 250 }],
    ["tsne", { perplexity: 0 }],
    ["umap", { neighbors: 1 }],
    ["umap", { minDist: Number.NaN }],
  ] as const)("blocks invalid %s settings %o", (method, patch) => {
    expect(reductionSpec(method, { ...DEFAULT_SETTINGS, ...patch })).toBeNull();
  });

  it("exports coordinates against original row positions", () => {
    expect(coordinatesCsv([0, 4], [[1, -2], [3, null]], "pca")).toBe("row_index,pca_1,pca_2\n0,1,-2\n4,3,\n");
  });
});

describe("comparison notes", () => {
  const run = (name: string, sizes: Record<string, number>, noise = 0, params: object = {}) => ({
    algorithm: { name, params },
    summary: { n_clusters: Object.keys(sizes).length, noise_count: noise, noise_percent: noise, sizes },
  });
  const result = {
    runs: [
      run("kmeans", { "0": 50, "1": 50 }),
      run("dbscan", { "0": 40, "1": 30, "2": 20 }, 10),
      run("hierarchical", { "0": 99, "1": 1 }, 0, { linkage: "single" }),
    ],
    pairs: [
      { first: 0, second: 1, agreement: { ari: 0.99, nmi: 1, n_used: 90, n_excluded: 10 } },
      { first: 0, second: 2, agreement: { ari: 0.01, nmi: 0, n_used: 100, n_excluded: 0 } },
    ],
  } as unknown as ComparisonResult;

  it("cites observed facts and never names a winner", () => {
    const text = insights(result).join(" ");

    expect(text).toContain("DBSCAN set aside 10.0%");
    expect(text).toContain("Single linkage can chain");
    expect(text).toContain("almost identically (ARI 0.99)");
    expect(text).toContain("very differently (ARI 0.01)");
    expect(text).not.toMatch(/best|winner|superior/i);
  });

  it("numbers repeated algorithms", () => {
    const twice = { runs: [run("kmeans", {}), run("kmeans", {})], pairs: [] } as unknown as ComparisonResult;

    expect(runNames(twice)).toEqual(["K-Means #1", "K-Means #2"]);
  });
});
