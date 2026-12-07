import { useQuery } from "@tanstack/react-query";
import { apiRequest, type Envelope } from "./client";
import type { SessionData } from "./types";

export const SESSION_KEY = ["session"] as const;

/** Creates the anonymous session cookie on first use. */
export function useSession() {
  return useQuery({
    queryKey: SESSION_KEY,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<SessionData>>("/api/session", { method: "POST", signal }),
    staleTime: Infinity,
    gcTime: Infinity,
  });
}
