import { lazy, Suspense } from "react";
import { Link, type RouteObject } from "react-router";
import { AlgorithmPage } from "@/features/algorithm-lab/AlgorithmPage";
import { ComparePage } from "@/features/comparison/ComparePage";
import { DataPage } from "@/features/data-explorer/DataPage";
import { HistoryPage } from "@/features/history/HistoryPage";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { VisualPage } from "@/features/visual-lab/VisualPage";
import { AppShell } from "./AppShell";

const devRoutes: RouteObject[] = [];
if (import.meta.env.DEV || import.meta.env.VITE_RENDERING_CHECK === "1") {
  const RenderingCheckPage = lazy(() => import("@/features/dev/RenderingCheckPage"));
  devRoutes.push({
    path: "/dev/rendering",
    element: (
      <Suspense fallback={<p className="text-muted">Loading…</p>}>
        <RenderingCheckPage />
      </Suspense>
    ),
  });
}

function NotFound() {
  return (
    <p>
      This page does not exist. <Link className="text-cyan underline" to="/">Go to Overview</Link>
    </p>
  );
}

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { path: "/", element: <OverviewPage /> },
      { path: "/data", element: <DataPage /> },
      { path: "/algorithms", element: <AlgorithmPage /> },
      { path: "/visual", element: <VisualPage /> },
      { path: "/compare", element: <ComparePage /> },
      { path: "/history", element: <HistoryPage /> },
      { path: "/settings", element: <SettingsPage /> },
      ...devRoutes,
      { path: "*", element: <NotFound /> },
    ],
  },
];
