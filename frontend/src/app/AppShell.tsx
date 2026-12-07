import { Orbit } from "lucide-react";
import { NavLink, Outlet } from "react-router";
import { cn } from "@/lib/utils";
import { ConnectionStatus } from "./ConnectionStatus";
import { ThemeSwitch } from "./ThemeSwitch";
import { PipelineStatus } from "./PipelineStatus";
import { SECTIONS } from "./navigation";

export function AppShell() {
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:bg-elevated focus:p-2">
        Skip to content
      </a>
      <aside className="shrink-0 border-border bg-surface max-md:border-b md:sticky md:top-0 md:h-screen md:w-60 md:self-start md:flex md:flex-col md:overflow-y-auto md:border-r">
        <div className="flex items-center gap-2 px-5 py-4">
          <Orbit aria-hidden className="size-6 text-violet" />
          <span className="text-base font-semibold tracking-tight">ClusterVerse</span>
        </div>
        <nav aria-label="Primary" className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-1 md:flex-col">
          {SECTIONS.map(({ path, label, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              end={path === "/"}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 whitespace-nowrap rounded-control px-3 py-2 transition-colors",
                  isActive ? "bg-elevated text-text neon:shadow-[inset_2px_0_0_var(--color-cyan),0_0_16px_-6px_var(--color-cyan)]" : "text-muted hover:text-text",
                )
              }
            >
              <Icon aria-hidden className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <ThemeSwitch />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-3">
          <PipelineStatus />
          <ConnectionStatus />
        </header>
        <main id="main" className="mx-auto w-full min-w-0 max-w-7xl flex-1 px-4 py-6 md:px-6 md:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
