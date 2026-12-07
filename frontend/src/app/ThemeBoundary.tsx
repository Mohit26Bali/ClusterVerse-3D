import { Fragment, type ReactNode } from "react";
import { useTheme } from "@/lib/theme";

/**
 * Charts read their colours when they are built, so a theme change rebuilds the page. Choices
 * and results live in the store and the query cache, so nothing is lost but typed-in field text.
 */
export function ThemeBoundary({ children }: { children: ReactNode }) {
  const theme = useTheme((s) => s.theme);
  return <Fragment key={theme}>{children}</Fragment>;
}
