import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  children: ReactNode;
}

export function EmptyState({ icon: Icon, title, children }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-card border border-dashed border-border px-6 py-16 text-center">
      <Icon aria-hidden className="size-8 text-violet" />
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="max-w-md text-muted">{children}</p>
    </div>
  );
}
