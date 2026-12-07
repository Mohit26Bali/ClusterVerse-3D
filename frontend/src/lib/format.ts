import type { Metric } from "./api/types";

export function formatNumber(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined) return "n/a";
  if (value === 0) return "0";
  const magnitude = Math.abs(value);
  if (magnitude >= 1e6 || magnitude < 1e-3) return value.toExponential(2);
  return value.toLocaleString("en", { maximumSignificantDigits: digits });
}

export const formatCount = (value: number) => value.toLocaleString("en");

export function formatDuration(ms: number): string {
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export const UNAVAILABLE_REASONS: Record<string, string> = {
  single_cluster: "Needs at least two clusters.",
  all_noise: "Every point is noise.",
  too_few_points: "Too few points.",
  all_singletons: "Every cluster has a single point.",
  coincident_centroids: "Two clusters share a centroid.",
  zero_within_dispersion: "No spread inside any cluster, so the ratio is undefined.",
  degenerate_data: "All evaluated points are identical.",
  exceeds_limit: "The random sample used for estimation held too few clusters.",
};

export function metricText(metric: Metric): { value: string; note: string | null } {
  if (metric.status === "unavailable") {
    return { value: "n/a", note: UNAVAILABLE_REASONS[metric.reason ?? ""] ?? "Unavailable." };
  }
  const notes = [];
  if (metric.estimated) notes.push(`Estimate from ${formatCount(metric.sample_size ?? 0)} sampled points.`);
  if (metric.n_excluded > 0) {
    const share = (100 * metric.n_excluded) / (metric.n_used + metric.n_excluded);
    notes.push(`${share.toFixed(1)}% of rows (noise) excluded.`);
  }
  return { value: formatNumber(metric.value), note: notes.join(" ") || null };
}
