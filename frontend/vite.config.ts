import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The end-to-end tests use their own ports, so they never collide with a running app.
const apiUrl = process.env.CLUSTERVERSE_API_URL ?? "http://127.0.0.1:8000";
const previewPort = Number(process.env.CLUSTERVERSE_PREVIEW_PORT ?? 5173);

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  // Some plotly.js modules still reference the Node `global` object.
  define: { global: "globalThis" },
  server: {
    port: 5173,
    strictPort: true,
    // Same origin in development, so the API needs no CORS allowance.
    proxy: { "/api": apiUrl },
  },
  preview: { port: previewPort, strictPort: true },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/setup.ts"],
  },
});
