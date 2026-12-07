import { Sparkles } from "lucide-react";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

export function ThemeSwitch() {
  const { theme, setTheme } = useTheme();
  const neon = theme === "neon";
  return (
    <div className="hidden px-3 pb-4 md:block">
      <button
        type="button"
        aria-pressed={neon}
        onClick={() => setTheme(neon ? "standard" : "neon")}
        className={cn(
          "flex w-full items-center gap-3 rounded-control border border-border px-3 py-2 text-left transition-colors hover:border-violet/60",
          neon ? "text-text neon:border-cyan/50 neon:shadow-[0_0_14px_-4px_var(--color-cyan)]" : "text-muted hover:text-text",
        )}
      >
        <Sparkles aria-hidden className="size-4" />
        Neon theme: {neon ? "on" : "off"}
      </button>
    </div>
  );
}
