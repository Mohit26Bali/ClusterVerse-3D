import type { components } from "./schema";

type ErrorResponse = components["schemas"]["ErrorResponse"];
export type ApiWarning = components["schemas"]["ApiWarning"];

export interface Envelope<T> {
  data: T;
  warnings: ApiWarning[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number | null,
    readonly requestId: string | null,
    readonly field: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function isErrorResponse(body: unknown): body is ErrorResponse {
  return typeof body === "object" && body !== null && "error" in body && "request_id" in body;
}

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  json?: unknown;
  form?: FormData;
  signal?: AbortSignal;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", json, form, signal } = options;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (json !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(new URL(path, window.location.origin), {
      method,
      signal,
      headers,
      body: form ?? (json === undefined ? undefined : JSON.stringify(json)),
    });
  } catch (cause) {
    if (signal?.aborted) throw cause;
    throw new ApiError("The server could not be reached.", "NETWORK_ERROR", null, null);
  }

  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (isErrorResponse(body)) {
      const detail = body.error.details?.[0];
      // Request validation errors carry the useful text in their details.
      const message =
        body.error.code === "VALIDATION_ERROR" && detail?.message
          ? `${body.error.message} ${detail.field ?? ""}: ${detail.message}`
          : body.error.message;
      throw new ApiError(message, body.error.code, response.status, body.request_id, detail?.field ?? null);
    }
    throw new ApiError(
      `The server returned status ${response.status}.`,
      "HTTP_ERROR",
      response.status,
      response.headers.get("X-Request-ID"),
    );
  }
  if (body === null) {
    throw new ApiError("The server sent an unreadable response.", "BAD_RESPONSE", response.status, null);
  }
  return body as T;
}

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return apiRequest<T>(path, { signal });
}
