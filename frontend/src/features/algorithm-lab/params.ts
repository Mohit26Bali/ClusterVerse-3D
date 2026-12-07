/** Form rules. They mirror the server, which validates again and has the final word. */
import { z } from "zod";

export type Algorithm = "kmeans" | "dbscan" | "hierarchical";

export const ALGORITHMS: { value: Algorithm; label: string }[] = [
  { value: "kmeans", label: "K-Means" },
  { value: "dbscan", label: "DBSCAN" },
  { value: "hierarchical", label: "Hierarchical" },
];

const whole = (min: number, max: number) =>
  z
    .number({ error: "Enter a number." })
    .int("Use a whole number.")
    .min(min, `At least ${min}.`)
    .max(max, `At most ${max.toLocaleString("en")}.`);

const metric = z.enum(["euclidean", "manhattan", "cosine"]);

export const kmeansSchema = z.object({
  k: whole(1, 100_000),
  init: z.enum(["k-means++", "random"]),
  n_init: whole(1, 100),
  max_iter: whole(1, 1000),
  tol: z.number({ error: "Enter a number." }).min(0, "Cannot be negative."),
  random_state: whole(0, 4_294_967_295),
});

export const dbscanSchema = z.object({
  eps: z.number({ error: "Enter a number." }).positive("Must be above zero."),
  min_samples: whole(1, 100_000),
  metric,
});

export const hierarchicalSchema = z
  .object({
    n_clusters: whole(1, 100_000),
    linkage: z.enum(["ward", "complete", "average", "single"]),
    metric,
  })
  .refine((p) => p.linkage !== "ward" || p.metric === "euclidean", {
    path: ["metric"],
    message: "Ward linkage requires the Euclidean metric.",
  });

export type KMeansParams = z.infer<typeof kmeansSchema>;
export type DBSCANParams = z.infer<typeof dbscanSchema>;
export type HierarchicalParams = z.infer<typeof hierarchicalSchema>;
export type AnyParams = KMeansParams | DBSCANParams | HierarchicalParams;

export const SCHEMAS = { kmeans: kmeansSchema, dbscan: dbscanSchema, hierarchical: hierarchicalSchema };

export const DEFAULTS = {
  kmeans: { k: 3, init: "k-means++", n_init: 10, max_iter: 300, tol: 0.0001, random_state: 42 } as KMeansParams,
  dbscan: { eps: 0.5, min_samples: 5, metric: "euclidean" } as DBSCANParams,
  hierarchical: { n_clusters: 3, linkage: "ward", metric: "euclidean" } as HierarchicalParams,
};

export const ABOUT: Record<Algorithm, { formula: string; text: string }> = {
  kmeans: {
    formula: "J = Σᵢ Σ_{x ∈ Cᵢ} ‖x − μᵢ‖²",
    text: "Alternates between assigning points to the nearest centroid and moving each centroid to the mean of its points. It finds a local minimum of J and favours compact, round groups.",
  },
  dbscan: {
    formula: "core(x) ⇔ |{ y : d(x, y) ≤ ε }| ≥ min_samples",
    text: "Core points have a dense neighbourhood (the point itself counts). Clusters grow through core points; border points sit within ε of one; the rest is noise. ε depends on the scaling and the metric.",
  },
  hierarchical: {
    formula: "repeat: merge the pair of clusters with the smallest linkage distance",
    text: "Builds a tree of merges from single points upward, then cuts it to the requested number of clusters. Ward merges the pair that least increases within-cluster variance.",
  },
};
