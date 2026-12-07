import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { Providers } from "@/app/providers";
import { ThemeBoundary } from "@/app/ThemeBoundary";
import { routes } from "@/app/routes";
import "@/styles/index.css";

const root = document.getElementById("root");
if (!root) throw new Error("Missing #root element");

createRoot(root).render(
  <StrictMode>
    <Providers>
      <ThemeBoundary>
        <RouterProvider router={createBrowserRouter(routes)} />
      </ThemeBoundary>
    </Providers>
  </StrictMode>,
);
