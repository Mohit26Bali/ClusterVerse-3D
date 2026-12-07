/** Projection settings and pure helpers. */
export type Method = "pca" | "tsne" | "umap";

export interface Settings {
  dimensions: 2 | 3;
  perplexity: number;
  learningRate: string;
  maxIter: number;
  init: string;
  neighbors: number;
  minDist: number;
  metric: string;
  seed: number;
}

export const DEFAULT_SETTINGS: Settings = {
  dimensions: 2,
  perplexity: 30,
  learningRate: "auto",
  maxIter: 1000,
  init: "pca",
  neighbors: 15,
  minDist: 0.1,
  metric: "euclidean",
  seed: 42,
};

export const METHODS: Record<Method, { label: string; about: string }> = {
  pca: {
    label: "PCA",
    about: "A linear projection onto the directions of greatest variance. It centres the data but does not rescale it, so the preprocessing above matters.",
  },
  tsne: {
    label: "t-SNE",
    about: "Keeps near neighbours near. It is for looking at local structure: gaps, sizes and distances between far-apart groups can mislead.",
  },
  umap: {
    label: "UMAP",
    about: "Builds a neighbour graph and lays it out in few dimensions. Global geometry and densities are not guaranteed. The first run after a restart is slower.",
  },
};

const whole = (value: number, min: number) => Number.isInteger(value) && value >= min;

/** The reduction request for the settings, or null while a value is invalid. */
export function reductionSpec(method: Method, s: Settings) {
  if (method === "pca") return { name: method, params: { n_components: s.dimensions } };
  if (!whole(s.seed, 0)) return null;
  if (method === "tsne") {
    if (!(s.perplexity > 0) || !whole(s.maxIter, 500) || s.maxIter > 5000) return null;
    return {
      name: method,
      params: {
        n_components: s.dimensions,
        perplexity: s.perplexity,
        learning_rate: s.learningRate === "auto" ? "auto" : Number(s.learningRate),
        max_iter: s.maxIter,
        init: s.init,
        metric: s.metric,
        random_state: s.seed,
      },
    };
  }
  if (!whole(s.neighbors, 2) || !(s.minDist >= 0 && s.minDist <= 1)) return null;
  return {
    name: method,
    params: { n_components: s.dimensions, n_neighbors: s.neighbors, min_dist: s.minDist, metric: s.metric, random_state: s.seed },
  };
}

export const sameRows = (a: number[], b: number[]) => a.length === b.length && a.every((v, i) => v === b[i]);

/** Numbers only, so no spreadsheet formula can be smuggled in. */
export function coordinatesCsv(rowIndices: number[], coordinates: (number | null)[][], method: Method): string {
  const header = ["row_index", ...coordinates[0]!.map((_, i) => `${method}_${i + 1}`)];
  const lines = coordinates.map((c, i) => [rowIndices[i], ...c.map((v) => v ?? "")].join(","));
  return [header.join(","), ...lines].join("\n") + "\n";
}
