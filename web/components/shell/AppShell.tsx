// App shell top bar (T-AUTH-5, auth & app-shell spec §8/FR-8). A compact header
// shown on every page. Signed in: primary nav (GitHub Check, Interview), the
// user's email, and Sign out. Signed out: a Sign in link. While the session is
// loading only the brand shows (no flash of either state). Everything is a real
// link/button so the nav stays keyboard-reachable at 390px.

"use client";

import Link from "next/link";

import { useAuth } from "@/context/AuthProvider";

export function AppShell() {
  const { status, user, signOut } = useAuth();

  return (
    <header className="border-b border-text-muted bg-bg-panel">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-2">
        <Link href="/" className="font-semibold text-pale-blue">
          PlacementOS
        </Link>

        <nav aria-label="Primary" className="flex flex-wrap items-center gap-3 text-sm">
          {status === "signed_in" ? (
            <>
              <Link href="/github-check" className="text-pale-blue">
                GitHub Check
              </Link>
              <Link href="/interview" className="text-pale-blue">
                Interview
              </Link>
              {user?.email ? (
                <span className="text-text-muted">{user.email}</span>
              ) : null}
              <button
                type="button"
                onClick={() => void signOut()}
                className="rounded border border-text-muted px-2 py-1 text-pale-blue"
              >
                Sign out
              </button>
            </>
          ) : status === "signed_out" ? (
            <Link href="/login" className="text-pale-blue">
              Sign in
            </Link>
          ) : null}
        </nav>
      </div>
    </header>
  );
}
