import type { ComponentPropsWithoutRef, ReactNode } from "react";

/**
 * Card — the tokenized surface primitive (spec §4.2).
 *
 * Variants: `surface` (white + --line border + subtle shadow), `brand` (cobalt
 * fill, white text), `brand-deep` (navy fill, white text), `accent` (gold fill,
 * navy text — e.g. "Prepare first"), `tint` (lavender).
 *
 * Radius: `card` (14px) by default, `lg` (16px) for large feature cards
 * (next-step, job card) via the `size` prop. Shadow is applied to surface cards
 * only (filled brand/accent cards sit flat, spec §3).
 */
export type CardVariant = "surface" | "brand" | "brand-deep" | "accent" | "tint";
export type CardSize = "default" | "feature";

const VARIANT: Record<CardVariant, string> = {
  surface: "bg-surface text-ink border border-line shadow-card",
  brand: "bg-surface-brand text-on-brand",
  "brand-deep": "bg-surface-brand-deep text-on-brand",
  accent: "bg-surface-accent text-on-accent",
  tint: "bg-surface-muted text-ink",
};

const SIZE: Record<CardSize, string> = {
  default: "rounded-card",
  feature: "rounded-lg",
};

export interface CardProps
  extends Omit<ComponentPropsWithoutRef<"div">, "className"> {
  variant?: CardVariant;
  size?: CardSize;
  /** Opt-in subtle hover lift (for interactive cards, e.g. pricing). */
  hover?: boolean;
  className?: string;
  children: ReactNode;
}

const HOVER =
  "transition-[transform,box-shadow] duration-200 motion-safe:hover:-translate-y-1 hover:shadow-[0_14px_32px_rgba(10,26,102,0.12)]";

export function Card({
  variant = "surface",
  size = "default",
  hover = false,
  className,
  children,
  ...rest
}: CardProps) {
  return (
    <div
      className={`${SIZE[size]} ${VARIANT[variant]} ${hover ? HOVER : ""} ${className ?? ""}`.trim()}
      {...rest}
    >
      {children}
    </div>
  );
}
