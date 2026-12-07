import { useQuery } from "@tanstack/react-query";
import { apiGet } from "./client";
import type { components } from "./schema";

export type HealthResponse = components["schemas"]["ApiResponse_HealthData_"];

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => apiGet<HealthResponse>("/api/health", signal),
    refetchInterval: 15_000,
  });
}
