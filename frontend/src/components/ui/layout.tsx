import { useId, type ReactNode } from "react";
import { cn } from "@/lib/utils";

interface PanelProps {
  title: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Panel({ title, actions, children, className }: PanelProps) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={cn("min-w-0 rounded-card border border-border bg-surface neon:border-violet/25 neon:shadow-[0_0_28px_-14px_var(--color-violet)]", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2.5">
        <h2 id={id} className="font-semibold">
          {title}
        </h2>
        {actions}
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight neon:[text-shadow:0_0_22px_color-mix(in_oklab,var(--color-violet)_55%,transparent)]">{title}</h1>
      {children && <p className="mt-1 text-muted">{children}</p>}
    </div>
  );
}

export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div className="rounded-card border border-border bg-surface p-3 neon:border-cyan/25 neon:shadow-[0_0_20px_-12px_var(--color-cyan)]">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-1 text-xl font-semibold">{value}</dd>
      {note && <dd className="mt-1 text-xs text-muted">{note}</dd>}
    </div>
  );
}

interface TableProps {
  caption: string;
  head: ReactNode[];
  rows: ReactNode[][];
}

export function Table({ caption, head, rows }: TableProps) {
  return (
    <div className="max-h-96 overflow-auto" tabIndex={0} role="group" aria-label={caption}>
      <table className="w-full border-collapse text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-surface">
          <tr>
            {head.map((cell, i) => (
              <th key={i} scope="col" className="whitespace-nowrap border-b border-border px-3 py-2 text-left font-medium text-muted">
                {cell}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="even:bg-elevated/40">
              {row.map((cell, j) => (
                <td key={j} className="whitespace-nowrap px-3 py-1.5 font-mono tabular-nums">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
