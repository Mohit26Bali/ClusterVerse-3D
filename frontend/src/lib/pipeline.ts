/** The preprocessing the user has chosen. Nothing is applied that is not stated here. */
import type { ColumnProfile, DatasetDetail } from "./api/types";

export type Scaler = "none" | "standard" | "minmax" | "robust";
export type NonFinite = "reject" | "as_missing" | "drop_rows";
export type Missing = "reject" | "mean" | "median" | "drop_rows";

export interface Pipeline {
  features: string[];
  /** null until the user chooses: scaling is never picked silently. */
  scaler: Scaler | null;
  non_finite: NonFinite;
  missing: Missing;
  drop_constant: boolean;
  sampleSize: number | null;
  sampleSeed: number;
}

export const SCALERS: Record<Scaler, { label: string; formula: string; note: string }> = {
  standard: {
    label: "Standard",
    formula: "z = (x − μ) / σ",
    note: "Mean 0 and standard deviation 1 (population σ). Sensitive to outliers.",
  },
  minmax: {
    label: "Min–max",
    formula: "x′ = (x − min) / (max − min)",
    note: "Maps each feature to 0…1. A single extreme value compresses the rest.",
  },
  robust: {
    label: "Robust",
    formula: "x′ = (x − median) / IQR",
    note: "Centres on the median and scales by the interquartile range.",
  },
  none: {
    label: "None",
    formula: "x′ = x",
    note: "Raw values. Wide-ranged features will dominate distances.",
  },
};

export const MISSING_LABELS: Record<Missing, string> = {
  reject: "Do not handle (stop if any)",
  mean: "Replace with the feature mean",
  median: "Replace with the feature median",
  drop_rows: "Drop affected rows",
};

export const NON_FINITE_LABELS: Record<NonFinite, string> = {
  reject: "Do not handle (stop if any)",
  as_missing: "Treat as missing",
  drop_rows: "Drop affected rows",
};

export function initialPipeline(dataset: DatasetDetail): Pipeline {
  return {
    features: dataset.columns.filter((c) => c.kind === "numeric").map((c) => c.name),
    scaler: null,
    non_finite: "reject",
    missing: "reject",
    drop_constant: true,
    sampleSize: null,
    sampleSeed: 0,
  };
}

/** The request fields shared by every computation, or null while a choice is outstanding. */
export function dataRequest(datasetId: string | null, pipeline: Pipeline | undefined) {
  if (!datasetId || !pipeline || pipeline.scaler === null || pipeline.features.length === 0) {
    return null;
  }
  return {
    dataset_id: datasetId,
    preprocessing: {
      features: pipeline.features,
      scaler: pipeline.scaler,
      non_finite: pipeline.non_finite,
      missing: pipeline.missing,
      drop_constant: pipeline.drop_constant,
    },
    sampling:
      pipeline.sampleSize === null ? null : { size: pipeline.sampleSize, seed: pipeline.sampleSeed },
  };
}

export function describePipeline(pipeline: Pipeline | undefined): string {
  if (!pipeline) return "No preprocessing chosen";
  const parts = [`${pipeline.features.length} feature${pipeline.features.length === 1 ? "" : "s"}`];
  if (pipeline.non_finite !== "reject") parts.push(`infinite: ${pipeline.non_finite.replace("_", " ")}`);
  if (pipeline.missing !== "reject") parts.push(`missing: ${pipeline.missing.replace("_", " ")}`);
  parts.push(pipeline.scaler === null ? "scaling not chosen" : `scaling: ${SCALERS[pipeline.scaler].label}`);
  if (pipeline.sampleSize !== null) parts.push(`sample of ${pipeline.sampleSize.toLocaleString("en")}`);
  return parts.join(" · ");
}

export const FLAG_LABELS: Record<string, string> = {
  all_missing: "All values missing",
  constant: "Constant",
  high_missing: "Many missing",
  likely_identifier: "Looks like an identifier",
  possible_category_code: "May be a category code",
};

export const flagsFor = (profiles: ColumnProfile[], name: string) =>
  profiles.find((p) => p.info.name === name)?.flags ?? [];
