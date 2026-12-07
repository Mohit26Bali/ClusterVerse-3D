/**
 * The two themes. Cluster hues in both were checked with the same colour-vision and contrast
 * rules against that theme's plot surface; see docs/04-ui-design-system.md.
 */
import { create } from "zustand";

export type ThemeName = "standard" | "neon";

export const THEME_KEY = "clusterverse-theme";

export interface PlotPalette {
  ink: string;
  muted: string;
  grid: string;
  hoverBackground: string;
  accent: string;
  clusters: readonly string[];
  noise: string;
  other: string;
  merging: string;
  linkFaint: string;
  labelShadow: string;
  sequential: [number, string][];
  diverging: [number, string][];
  distances: [number, string][];
  /** Whether key markers (centroids) get a soft halo. Data points never do. */
  glow: boolean;
}

const STANDARD: PlotPalette = {
  ink: "#e6eaf5",
  muted: "#9aa5bf",
  grid: "#232e47",
  hoverBackground: "#151e30",
  accent: "#22d3ee",
  clusters: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
  noise: "#6b7280",
  other: "#a3acc2",
  merging: "#d28e05",
  linkFaint: "#3a4663",
  labelShadow: "#080b14",
  sequential: [[0, "#0e3d7e"], [0.5, "#338ced"], [1, "#cce3fd"]],
  diverging: [[0, "#eb6263"], [0.5, "#383838"], [1, "#338ced"]],
  distances: [[0, "#cce3fd"], [1, "#0e3d7e"]],
  glow: false,
};

const NEON: PlotPalette = {
  ink: "#f1ecff",
  muted: "#a79bd1",
  grid: "#2a1b55",
  hoverBackground: "#120a26",
  accent: "#00f0ff",
  clusters: ["#2e8bff", "#ff5f12", "#00b89a", "#cc9000", "#ff3d9a", "#0fb82e", "#a07bff", "#ff4d58"],
  noise: "#8c84ad",
  other: "#b7aee0",
  merging: "#cc9000",
  linkFaint: "#3a2a6b",
  labelShadow: "#05020f",
  sequential: [[0, "#12206b"], [0.5, "#2e8bff"], [1, "#b3d7ff"]],
  diverging: [[0, "#ff4d58"], [0.5, "#3b3355"], [1, "#2e8bff"]],
  distances: [[0, "#b3d7ff"], [1, "#12206b"]],
  glow: true,
};

export const PALETTES: Record<ThemeName, PlotPalette> = { standard: STANDARD, neon: NEON };

function stored(): ThemeName {
  try {
    return localStorage.getItem(THEME_KEY) === "neon" ? "neon" : "standard";
  } catch {
    return "standard";
  }
}

let active: ThemeName = stored();

/** The colours the charts use right now. */
export const palette = (): PlotPalette => PALETTES[active];

function apply(name: ThemeName) {
  active = name;
  document.documentElement.dataset.theme = name;
}
apply(active);

interface ThemeStore {
  theme: ThemeName;
  setTheme: (name: ThemeName) => void;
}

export const useTheme = create<ThemeStore>((set) => ({
  theme: active,
  setTheme: (name) => {
    try {
      localStorage.setItem(THEME_KEY, name);
    } catch {
      // The choice then lasts until the page is closed.
    }
    apply(name);
    set({ theme: name });
  },
}));
