import type { Config, Data, Layout, PlotMouseEvent } from "plotly.js";
import { lazy, Suspense, useState } from "react";
import { Loading } from "@/components/feedback/messages";
import { palette } from "@/lib/theme";

const Plot = lazy(() => import("./Plot"));

const axisFor = (grid: string) => ({ gridcolor: grid, zerolinecolor: grid, linecolor: grid, automargin: true });

export const baseLayout = (): Partial<Layout> => {
  const colors = palette();
  return {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: "Inter Variable, system-ui, sans-serif", size: 12, color: colors.muted },
    margin: { l: 48, r: 16, t: 8, b: 40 },
    hoverlabel: { bgcolor: colors.hoverBackground, bordercolor: colors.grid, font: { color: colors.ink } },
  };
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
            ...baseLayout(),
            height,
            autosize: true,
            ...layout,
            xaxis: { ...axisFor(palette().grid), ...layout?.xaxis },
            yaxis: { ...axisFor(palette().grid), ...layout?.yaxis },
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
