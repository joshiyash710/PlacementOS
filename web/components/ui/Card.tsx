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
  className?: string;
  children: ReactNode;
}

export function Card({
  variant = "surface",
  size = "default",
  className,
  children,
  ...rest
}: CardProps) {
  return (
    <div
      className={`${SIZE[size]} ${VARIANT[variant]} ${className ?? ""}`.trim()}
      {...rest}
    >
      {children}
    </div>
  );
}
