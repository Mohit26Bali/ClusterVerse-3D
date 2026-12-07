import type { components } from "./schema";

type Schemas = components["schemas"];

export type DatasetSummary = Schemas["DatasetSummary"];
export type DatasetDetail = Schemas["DatasetDetail"];
export type DatasetPreview = Schemas["DatasetPreview"];
export type DatasetStatistics = Schemas["DatasetStatistics"];
export type ColumnProfile = Schemas["ColumnProfileOut"];
export type NumericSummary = Schemas["NumericSummaryOut"];
export type PreprocessingPreview = Schemas["PreprocessingPreview"];
export type Sample = Schemas["SampleOut"];
export type SessionData = Schemas["SessionData"];
export type Job = Schemas["JobOut"];
export type JobAccepted = Schemas["JobAccepted"];
export type ClusterRunResult = Schemas["ClusterRunResult"];
export type KSelectionResult = Schemas["KSelectionResult"];
export type KDistanceResult = Schemas["KDistanceResult"];
export type PointsResult = Schemas["PointsResult"];
export type Run = Schemas["RunOut"];
export type Metric = Schemas["MetricOut"];
export type DataContext = Schemas["DataContext"];
export type HierarchicalModel = Schemas["HierarchicalModelOut"];
export type KMeansModel = Schemas["KMeansModelOut"];
export type DBSCANModel = Schemas["DBSCANModelOut"];

export type ResultKind = NonNullable<Job["result"]>["kind"];
export type ResultOf<K extends ResultKind> = Extract<NonNullable<Job["result"]>, { kind: K }>;

export type ComparisonResult = Schemas["ComparisonResult"];
export type ReductionResult = Schemas["ReductionOut"];
export type KMeansTraceResult = Schemas["KMeansTraceResult"];
export type DBSCANTraceResult = Schemas["DBSCANTraceResult"];
export type HierarchicalTraceResult = Schemas["HierarchicalTraceResult"];
export type Evaluation = Schemas["EvaluationOut"];
export type ExperimentSummary = Schemas["ExperimentSummary"];
export type ExperimentList = Schemas["ExperimentList"];
export type ExperimentDetail = Schemas["ExperimentDetail"];
export type ExperimentComparison = Schemas["ExperimentComparison"];
export type RunAgreement = Schemas["RunAgreement"];
