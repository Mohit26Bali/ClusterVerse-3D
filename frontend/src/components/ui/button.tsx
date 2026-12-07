import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-control font-medium transition-colors disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        // Hover lightens: darkening would drop the label below the contrast minimum.
        primary: "bg-violet text-bg hover:bg-violet-hover neon:shadow-[0_0_18px_-2px_var(--color-violet)]",
        secondary: "border border-border bg-elevated text-text hover:border-violet/60 neon:border-violet/40 neon:hover:shadow-[0_0_14px_-4px_var(--color-violet)]",
      },
      size: { sm: "h-8 px-3 text-xs", md: "h-9 px-4 text-sm" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

type ButtonProps = ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean };

export function Button({ className, variant, size, asChild, ...props }: ButtonProps) {
  const Component = asChild ? Slot : "button";
  return <Component className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}
