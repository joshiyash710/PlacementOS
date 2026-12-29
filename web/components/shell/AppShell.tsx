// App shell (design-system alignment, locked "command center" design).
// Signed in: a Cobalt left sidebar on desktop + a bottom tab bar on mobile,
// wrapping a white content area. Signed out / loading: a slim light top bar
// (marketing style). Public routes (/, /proof, /login) render signed-out.

"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { useAuth } from "@/context/AuthProvider";

interface NavItem {
  href: string;
  label: string;
  icon: ReactNode;
}

function Icon({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true" className="h-5 w-5">
      <path d={d} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const NAV: NavItem[] = [
  { href: "/", label: "Home", icon: <Icon d="M3 11l9-8 9 8M5 10v10h14V10" /> },
  {
    href: "/opportunities",
    label: "Opportunities",
    // Briefcase (PDF p7 sidebar).
    icon: <Icon d="M4 8h16v11H4V8zM9 8V6a2 2 0 012-2h2a2 2 0 012 2v2M4 13h16" />,
  },
  {
    href: "/career-gps",
    label: "Career GPS",
    // Compass (PDF p6 sidebar "Career GPS" under Prepare).
    icon: <Icon d="M12 2a10 10 0 100 20 10 10 0 000-20zM15.5 8.5l-1.6 5.4-5.4 1.6 1.6-5.4 5.4-1.6z" />,
  },
  { href: "/interview", label: "Interview", icon: <Icon d="M4 5h16v10H9l-4 4V5z" /> },
  { href: "/github-check", label: "GitHub Check", icon: <Icon d="M12 2a10 10 0 00-3 19.5c.5.1.7-.2.7-.5v-2c-2.8.6-3.4-1.2-3.4-1.2-.5-1.1-1.1-1.4-1.1-1.4-.9-.6 0-.6 0-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.3 1 2.9.8.1-.6.3-1 .6-1.3-2.2-.2-4.6-1.1-4.6-5a4 4 0 011-2.7c-.1-.3-.4-1.3.1-2.6 0 0 .8-.3 2.7 1a9 9 0 015 0c1.9-1.3 2.7-1 2.7-1 .5 1.3.2 2.3.1 2.6a4 4 0 011 2.7c0 3.9-2.4 4.8-4.6 5 .3.3.7.9.7 1.9v2.8c0 .3.2.6.7.5A10 10 0 0012 2z" /> },
];

function isActive(pathname: string | null, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || (pathname?.startsWith(href + "/") ?? false);
}

/**
 * Marketing top-nav links (PDF page 1). Each points to a real on-page section
 * of the landing (honest nav — no invented routes), so they scroll into view
 * and also work from other signed-out pages via the leading `/`.
 */
const MARKETING_LINKS = [
  { href: "/#how-it-works", label: "Job scan" },
  { href: "/#career-gps", label: "Career GPS" },
  { href: "/#interviews", label: "Interviews" },
  { href: "/#pricing", label: "Pricing" },
] as const;

/** Signed-out / public chrome: the cobalt marketing top-nav (spec §4.8). */
function TopBar({ signedOut }: { signedOut: boolean }) {
  return (
    <header className="bg-surface-brand text-on-brand">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-4">
        <Link href="/" className="font-display text-lg font-bold text-white">
          PlacementOS
        </Link>
        {signedOut ? (
          <>
            <nav
              aria-label="Primary"
              className="hidden items-center gap-7 text-sm md:flex"
            >
              {MARKETING_LINKS.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  className="font-medium text-on-brand-muted hover:text-white"
                >
                  {link.label}
                </Link>
              ))}
            </nav>
            <nav aria-label="Account" className="flex items-center gap-4 text-sm">
              <Link href="/login" className="font-medium text-white">
                Sign in
              </Link>
              <Button href="/login" variant="ghost-on-brand" size="sm">
                Get started
              </Button>
            </nav>
          </>
        ) : null}
      </div>
    </header>
  );
}

/** Signed-in desktop sidebar. */
function Sidebar({
  pathname,
  email,
  onSignOut,
}: {
  pathname: string | null;
  email?: string | null;
  onSignOut: () => void;
}) {
  return (
    <aside className="hidden w-60 shrink-0 flex-col bg-surface-brand text-on-brand md:flex">
      <div className="px-5 py-5">
        <Link href="/" className="font-display text-lg font-bold text-white">
          PlacementOS
        </Link>
      </div>
      <nav aria-label="Primary" className="flex flex-1 flex-col gap-1 px-3">
        {NAV.map((item) => {
          const active = isActive(pathname, item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={`flex items-center gap-3 rounded-[var(--radius-sm)] px-3 py-2 text-sm font-medium ${
                active ? "bg-white text-cobalt" : "text-white/85 hover:bg-white/10"
              }`}
            >
              {item.icon}
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="mt-auto flex flex-col gap-2 border-t border-white/15 px-5 py-4 text-sm">
        {email ? <span className="truncate text-white/80">{email}</span> : null}
        <button
          type="button"
          onClick={onSignOut}
          className="self-start rounded-[var(--radius-sm)] border border-white/40 px-3 py-1 text-white"
        >
          Sign out
        </button>
      </div>
    </aside>
  );
}

/** Signed-in mobile bottom tab bar. */
function BottomTabs({ pathname }: { pathname: string | null }) {
  return (
    <nav
      aria-label="Primary (mobile)"
      className="fixed inset-x-0 bottom-0 z-10 flex border-t border-line bg-surface md:hidden"
    >
      {NAV.map((item) => {
        const active = isActive(pathname, item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={`flex flex-1 flex-col items-center gap-0.5 py-2 text-xs ${
              active ? "text-cobalt" : "text-ink-muted"
            }`}
          >
            {item.icon}
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { status, user, signOut } = useAuth();
  const pathname = usePathname();

  if (status === "signed_in") {
    return (
      <div className="flex min-h-screen">
        <Sidebar pathname={pathname} email={user?.email} onSignOut={() => void signOut()} />
        <div className="flex min-h-screen flex-1 flex-col">
          <main className="flex-1 pb-20 md:pb-0">{children}</main>
          <BottomTabs pathname={pathname} />
        </div>
      </div>
    );
  }

  // Signed out or loading → marketing-style light top bar.
  return (
    <div className="flex min-h-screen flex-col">
      <TopBar signedOut={status === "signed_out"} />
      <main className="flex-1">{children}</main>
    </div>
  );
}
