/** Check that the Plotly bundle renders. Present in development and end-to-end builds only. */
import type { Data } from "plotly.js";
import { lazy, Suspense, useState } from "react";

const Plot = lazy(() => import("@/components/charts/Plot"));

const t = Array.from({ length: 200 }, (_, i) => i / 10);
const x = t.map(Math.cos);
const y = t.map(Math.sin);

const CASES: { name: string; data: Data[] }[] = [
  { name: "scatter3d", data: [{ type: "scatter3d", mode: "markers", x, y, z: t, marker: { size: 3, color: "#22d3ee" } }] },
  { name: "scattergl", data: [{ type: "scattergl", mode: "text+markers", x: [0, 1], y: [0, 1], text: ["a", "b"], marker: { color: "#8b5cf6" } }] },
  { name: "heatmap", data: [{ type: "heatmap", z: [[1, 0], [0, 1]] }] },
];

function Check({ name, data }: { name: string; data: Data[] }) {
  const [rendered, setRendered] = useState(false);

  return (
    <section data-testid={name} data-state={rendered ? "rendered" : "loading"}>
      <h2 className="font-mono">{name}</h2>
      <Suspense fallback={null}>
        <Plot
          data={data}
          layout={{ height: 300, paper_bgcolor: "transparent", font: { color: "#e6eaf5" }, margin: { l: 30, r: 10, t: 10, b: 30 } }}
          onInitialized={() => setRendered(true)}
        />
      </Suspense>
    </section>
  );
}

export default function RenderingCheckPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Rendering check</h1>
      <p className="text-warning">Synthetic shapes for testing the chart library. Not experiment results.</p>
      {CASES.map((item) => (
        <Check key={item.name} {...item} />
      ))}
    </div>
  );
}
