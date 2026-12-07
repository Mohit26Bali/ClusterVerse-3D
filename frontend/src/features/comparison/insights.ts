/**
 * Plain observations drawn from the server's results, with possible explanations.
 * They never rank the algorithms.
 */
import type { ComparisonResult } from "@/lib/api/types";

export const IMBALANCE = 5;
export const SIMILAR_ARI = 0.95;
export const DIFFERENT_ARI = 0.3;

export function runNames(result: ComparisonResult): string[] {
  const label = { kmeans: "K-Means", dbscan: "DBSCAN", hierarchical: "Hierarchical" } as const;
  const names = result.runs.map((r) => label[r.algorithm.name]);
  return names.map((name, i) => (names.filter((n) => n === name).length > 1 ? `${name} #${i + 1}` : name));
}

export function insights(result: ComparisonResult): string[] {
  const names = runNames(result);
  const notes: string[] = [];
  result.runs.forEach((run, i) => {
    const { summary, algorithm } = run;
    if (summary.noise_count > 0) {
      notes.push(
        `${names[i]} set aside ${summary.noise_percent.toFixed(1)}% of rows as noise. Its own scores cover only the rest, which usually flatters them.`,
      );
    }
    if (summary.n_clusters === 0) notes.push(`${names[i]} found no dense region at these settings.`);
    const sizes = Object.values(summary.sizes);
    if (sizes.length > 1 && Math.max(...sizes) / Math.min(...sizes) >= IMBALANCE) {
      const why =
        algorithm.name === "hierarchical" && algorithm.params.linkage === "single"
          ? " Single linkage can chain many points into one cluster and leave outliers alone."
          : "";
      notes.push(`${names[i]} produced very uneven cluster sizes (largest ${Math.max(...sizes)}, smallest ${Math.min(...sizes)}).${why}`);
    }
  });
  const counts = new Set(result.runs.map((r) => r.summary.n_clusters));
  if (counts.size > 1 && result.runs.some((r) => r.algorithm.name === "dbscan")) {
    notes.push("Cluster counts differ. K-Means and hierarchical clustering produce the number you ask for; DBSCAN derives it from density.");
  }
  for (const pair of result.pairs) {
    const { ari, n_used } = pair.agreement;
    if (ari === null) continue;
    const both = `${names[pair.first]} and ${names[pair.second]}`;
    if (ari >= SIMILAR_ARI) notes.push(`${both} group the ${n_used} shared rows almost identically (ARI ${ari.toFixed(2)}).`);
    else if (ari <= DIFFERENT_ARI) {
      notes.push(`${both} group the ${n_used} shared rows very differently (ARI ${ari.toFixed(2)}). Their assumptions about cluster shape may not both suit this data.`);
    }
  }
  return notes;
}
