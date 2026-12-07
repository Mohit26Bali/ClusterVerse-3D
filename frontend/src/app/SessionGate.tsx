import type { ReactNode } from "react";
import { ErrorNotice, Loading } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { useSession } from "@/lib/api/session";

export function SessionGate({ children }: { children: ReactNode }) {
  const session = useSession();
  if (session.isPending) return <Loading label="Starting a session…" />;
  if (session.isError) {
    return (
      <ErrorNotice error={session.error}>
        <Button variant="secondary" size="sm" onClick={() => void session.refetch()}>
          Try again
        </Button>
      </ErrorNotice>
    );
  }
  return children;
}
