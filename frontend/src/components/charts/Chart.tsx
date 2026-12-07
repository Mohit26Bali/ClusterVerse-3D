import type { Config, Data, Layout, PlotMouseEvent } from "plotly.js";
import { lazy, Suspense, useState } from "react";
import { Loading } from "@/components/feedback/messages";

const Plot = lazy(() => import("./Plot"));

const GRID = "#232e47";
const axis = { gridcolor: GRID, zerolinecolor: GRID, linecolor: GRID, automargin: true };

export const BASE_LAYOUT: Partial<Layout> = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { family: "Inter Variable, system-ui, sans-serif", size: 12, color: "#9aa5bf" },
  margin: { l: 48, r: 16, t: 8, b: 40 },
  hoverlabel: { bgcolor: "#151e30", bordercolor: GRID, font: { color: "#e6eaf5" } },
};

const CONFIG: Partial<Config> = {
  displaylogo: false,
  responsive: true,
  modeBarButtonsToRemove: ["lasso2d", "select2d"],
};

interface ChartProps {
  label: string;
  data: Data[];
  layout?: Partial<Layout>;
  height?: number;
  onClick?: (event: Readonly<PlotMouseEvent>) => void;
}

export function Chart({ label, data, layout, height = 280, onClick }: ChartProps) {
  const [rendered, setRendered] = useState(false);
  return (
    <figure aria-label={label} data-state={rendered ? "rendered" : "loading"} className="m-0 min-w-0 overflow-hidden">
      <Suspense fallback={<div style={{ height }}><Loading label="Loading chart…" /></div>}>
        <Plot
          data={data}
          layout={{
            ...BASE_LAYOUT,
            height,
            autosize: true,
            ...layout,
            xaxis: { ...axis, ...layout?.xaxis },
            yaxis: { ...axis, ...layout?.yaxis },
          }}
          config={CONFIG}
          useResizeHandler
          style={{ width: "100%" }}
          onInitialized={() => setRendered(true)}
          onClick={onClick}
        />
      </Suspense>
    </figure>
  );
}
