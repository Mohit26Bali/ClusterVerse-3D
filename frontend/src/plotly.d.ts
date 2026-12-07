declare module "plotly.js/lib/*" {
  const module: import("plotly.js").PlotlyModule;
  export default module;
}

declare module "plotly.js/lib/core" {
  const core: typeof import("plotly.js") & { register(modules: unknown[]): void };
  export default core;
}
