import Link from "next/link";
import type { ComponentPropsWithoutRef, ReactNode } from "react";

/**
 * Button — the single, tokenized action primitive (spec §4.1). Renders either a
 * <button> or, when `href` is given, a Next <Link> styled identically.
 *
 * Variants (exact): `primary-gold` (gold bg / navy text — THE one hero CTA per
 * band, Constitution §8), `primary` (cobalt / white), `outline` (transparent /
 * cobalt border+text), `ghost-on-brand` (white bg / cobalt text, for the dark
 * cobalt/navy bands e.g. top-nav "Get started"), `link` (underlined; cobalt on
 * light, white on brand).
 *
 * Radius 8px, label weight 600 (spec §3/§4.1). Gold is reserved — never use
 * `primary-gold` for more than one action in a band.
 */
export type ButtonVariant =
  | "primary-gold"
  | "primary"
  | "outline"
  | "ghost-on-brand"
  | "link";

export type ButtonSize = "sm" | "md" | "lg";

const BASE =
  "inline-flex items-center justify-center gap-2 rounded-sm font-text font-semibold transition-[color,background-color,box-shadow,transform] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-cobalt disabled:cursor-not-allowed disabled:opacity-60";

// Subtle hover lift for the solid/outline buttons (not the inline `link`).
// `motion-safe:` keeps reduced-motion users perfectly still.
const LIFT =
  "motion-safe:hover:-translate-y-0.5 hover:shadow-[0_6px_16px_rgba(10,26,102,0.18)]";

const VARIANT: Record<ButtonVariant, string> = {
  "primary-gold":
    "bg-gold text-on-accent hover:brightness-95 focus-visible:ring-gold",
  primary: "bg-cobalt text-on-brand hover:bg-cobalt-700",
  outline:
    "border border-cobalt bg-transparent text-cobalt hover:bg-cobalt/5",
  "ghost-on-brand":
    "bg-white text-cobalt hover:bg-white/90 focus-visible:ring-white focus-visible:ring-offset-0",
  link: "font-semibold underline underline-offset-4 hover:no-underline p-0",
};

const SIZE: Record<ButtonSize, string> = {
  sm: "text-sm px-3 py-1.5",
  md: "text-sm px-5 py-2.5",
  lg: "text-[15px] px-6 py-3",
};

interface CommonProps {
  variant?: ButtonVariant;
  size?: ButtonSize;
  className?: string;
  children: ReactNode;
}

type ButtonAsButton = CommonProps &
  Omit<ComponentPropsWithoutRef<"button">, "className" | "children"> & {
    href?: undefined;
  };

type ButtonAsLink = CommonProps &
  Omit<ComponentPropsWithoutRef<typeof Link>, "className" | "children" | "href"> & {
    href: string;
  };

export type ButtonProps = ButtonAsButton | ButtonAsLink;

function classes(variant: ButtonVariant, size: ButtonSize, className?: string) {
  // `link` carries no padding from SIZE (it is inline text) and no lift.
  const sizing = variant === "link" ? "" : SIZE[size];
  const lift = variant === "link" ? "" : LIFT;
  return `${BASE} ${VARIANT[variant]} ${sizing} ${lift} ${className ?? ""}`.trim();
}

export function Button(props: ButtonProps) {
  const { variant = "primary", size = "md", className, children } = props;
  const cls = classes(variant, size, className);

  if (props.href !== undefined) {
    const { href, variant: _v, size: _s, className: _c, children: _ch, ...rest } =
      props as ButtonAsLink;
    void _v;
    void _s;
    void _c;
    void _ch;
    return (
      <Link href={href} className={cls} {...rest}>
        {children}
      </Link>
    );
  }

  const { variant: _v, size: _s, className: _c, children: _ch, type, ...rest } =
    props as ButtonAsButton;
  void _v;
  void _s;
  void _c;
  void _ch;
  return (
    <button type={type ?? "button"} className={cls} {...rest}>
      {children}
    </button>
  );
}
