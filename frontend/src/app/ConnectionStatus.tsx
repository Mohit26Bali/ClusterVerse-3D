import { CircleAlert, CircleCheck, LoaderCircle } from "lucide-react";
import { useHealth } from "@/lib/api/health";

export function ConnectionStatus() {
  const { isPending, isError } = useHealth();
  const [Icon, label, tone] = isPending
    ? [LoaderCircle, "Connecting", "text-muted"]
    : isError
      ? [CircleAlert, "API offline", "text-error"]
      : [CircleCheck, "API connected", "text-success"];

  return (
    <p role="status" className={`flex items-center gap-2 text-xs ${tone}`}>
      <Icon aria-hidden className={isPending ? "size-4 animate-spin" : "size-4"} />
      {label}
    </p>
  );
}
