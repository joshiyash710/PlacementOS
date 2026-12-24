// Login route (/login, T-AUTH-4, auth & app-shell spec §8). Hosts the
// LoginForm and, on a successful sign-in, sends the user back to the path they
// were trying to reach (the `redirect` query param set by RequireAuth), or to
// the app home otherwise. Static export has no server session, so the redirect
// target is a client-side query param.

"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { LoginForm } from "@/components/auth/LoginForm";

/** Only allow same-origin relative paths as redirect targets (no open-redirect). */
function safeRedirect(raw: string | null): string {
  if (raw && raw.startsWith("/") && !raw.startsWith("//")) return raw;
  return "/";
}

function LoginInner() {
  const router = useRouter();
  const redirectTo = safeRedirect(useSearchParams().get("redirect"));

  return (
    <main className="flex min-h-[80vh] items-center justify-center bg-surface-muted px-4 py-12">
      <div className="w-full max-w-sm rounded-[var(--radius)] border border-line bg-surface p-8 shadow-sm">
        <div className="flex flex-col gap-1">
          <h1 className="font-display text-xl font-bold text-ink-strong">Sign in to PlacementOS</h1>
          <p className="text-sm text-ink-muted">Prove what you can really do.</p>
        </div>
        <div className="mt-6">
          <LoginForm onSignedIn={() => router.replace(redirectTo)} />
        </div>
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}
