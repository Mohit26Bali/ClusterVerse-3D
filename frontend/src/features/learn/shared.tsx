import type { Data, Layout, PlotMouseEvent } from "plotly.js";
import { useState, type ReactNode } from "react";
import { Chart } from "@/components/charts/Chart";
import { ErrorNotice, Loading } from "@/components/feedback/messages";
import { Checkbox, Field, Input } from "@/components/ui/fields";
import { useComputed } from "@/lib/api/jobs";
import { useSession } from "@/lib/api/session";
import { formatCount } from "@/lib/format";
import type { dataRequest } from "@/lib/pipeline";

export type DataFields = NonNullable<ReturnType<typeof dataRequest>>;

export interface SimulatorProps {
  data: DataFields;
  rows: number;
}

/** Simulators have small row limits. Sampling for them is explicit, and starts on only when needed. */
export function useSimulatorData(data: DataFields, rows: number, limitKey: string, preferred: number) {
  const limit = useSession().data?.data.limits[limitKey] ?? preferred;
  const usable = data.sampling?.size ?? rows;
  const [chosen, setChosen] = useState<{ on: boolean; size: number } | null>(null);
  const on = chosen?.on ?? usable > preferred;
  const size = chosen?.size ?? Math.min(preferred, limit);
  const sampling = on ? { size: Math.min(size, limit), seed: data.sampling?.seed ?? 0 } : data.sampling;
  const control: ReactNode = (
    <div className="space-y-2">
      <Checkbox
        label="Simulate on a random sample"
        checked={on}
        onChange={(e) => setChosen({ on: e.target.checked, size })}
      />
      {on && (
        <div className="max-w-xs">
          <Field label="Rows to simulate" hint={`The simulator accepts up to ${formatCount(limit)}.`}>
            {(props) => (
              <Input
                {...props}
                type="number"
                min={2}
                max={limit}
                value={size}
                onChange={(e) => setChosen({ on, size: Math.max(2, Math.floor(Number(e.target.value)) || 2) })}
              />
            )}
          </Field>
        </div>
      )}
    </div>
  );
  return { request: { ...data, sampling }, control };
}

interface NumberFieldProps {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min: number;
  max?: number;
  step?: number | "any";
  hint?: string;
}

export function NumberField({ label, value, onChange, min, max, step = 1, hint }: NumberFieldProps) {
  return (
    <Field label={label} hint={hint}>
      {(props) => (
        <Input
          {...props}
          type="number"
          min={min}
          max={max}
          step={step}
          value={Number.isNaN(value) ? "" : value}
          onChange={(e) => onChange(e.target.valueAsNumber)}
        />
      )}
    </Field>
  );
}

/** The data fields of a recorded request. */
export function dataOf(body: string) {
  const { dataset_id, preprocessing, sampling } = JSON.parse(body) as Record<string, unknown>;
  return { dataset_id, preprocessing, sampling };
}

/** 2D positions for a trace: the features themselves, or a PCA view when there are more than two. */
export function useTracePositions(request: object, points: (number | null)[][] | undefined) {
  const features = points?.[0]?.length ?? 0;
  const projected = useComputed(
    "/api/visualization/points",
    features > 2 ? { ...request, view: { type: "pca", n_components: 2 } } : null,
    "points",
  );
  if (!points) return { coordinates: null, note: "", exact: false, status: null };
  if (features <= 2) {
    return {
      coordinates: points.map((p) => [p[0] ?? 0, p[1] ?? 0]),
      note: features === 1 ? "One feature: points lie on a line." : "The plot shows both preprocessed features.",
      exact: features === 2,
      status: null,
    };
  }
  const status = projected.isError ? (
    <ErrorNotice error={projected.error} />
  ) : projected.data ? null : (
    <Loading label="Preparing positions…" />
  );
  return {
    coordinates: projected.data?.coordinates.map((p) => [p[0] ?? 0, p[1] ?? 0]) ?? null,
    note: `A PCA view of ${features} features. Distances and neighbourhoods are computed in all ${features}, not in this picture.`,
    exact: false,
    status,
  };
}

interface SimChartProps {
  label: string;
  traces: Data[];
  layout?: Partial<Layout>;
  onSelect?: (row: number) => void;
  equal?: boolean;
}

export function SimChart({ label, traces, layout, onSelect, equal }: SimChartProps) {
  return (
    <Chart
      label={label}
      height={420}
      data={traces}
      layout={{ showlegend: false, uirevision: label, yaxis: equal ? { scaleanchor: "x" } : {}, ...layout }}
      onClick={(event: Readonly<PlotMouseEvent>) => {
        const row = event.points[0]?.customdata;
        if (typeof row === "number") onSelect?.(row);
      }}
    />
  );
}
