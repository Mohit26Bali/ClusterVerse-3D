import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";
import { useWorkspace } from "@/stores/workspace";
import { server } from "./server";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => {
  cleanup();
  server.resetHandlers();
  useWorkspace.setState({ datasetId: null, pipelines: {}, jobs: {} });
  localStorage.clear();
});
afterAll(() => server.close());
