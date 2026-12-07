/** Test fixtures only: values are arbitrary and never shown in the application. */
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { HealthResponse } from "@/lib/api/health";

export const url = (path: string) => `${window.location.origin}${path}`;

export const healthy: HealthResponse = {
  data: { status: "ok", app_version: "0.0.0-test", python_version: "0.0-test" },
  warnings: [],
  meta: { request_id: "test", versions: { numpy: "0.0-test" } },
};

export const baseHandlers = [
  http.get(url("/api/health"), () => HttpResponse.json(healthy)),
  http.post(url("/api/session"), () =>
    HttpResponse.json({ data: { created: true, dataset_ttl_hours: 24, limits: { max_upload_bytes: 1000 } }, warnings: [] }),
  ),
  http.get(url("/api/datasets/samples"), () => HttpResponse.json({ data: { items: [] }, warnings: [] })),
  http.get(url("/api/datasets"), () => HttpResponse.json({ data: { items: [] }, warnings: [] })),
];

export const server = setupServer(...baseHandlers);
