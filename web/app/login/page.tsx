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
    <main className="mx-auto flex min-h-[70vh] w-full max-w-sm flex-col justify-center gap-6 px-4">
      <div className="flex flex-col gap-1">
        <h1 className="text-lg font-semibold text-pale-blue">Sign in to PlacementOS</h1>
        <p className="text-sm text-text-muted">Prove what you can really do.</p>
      </div>
      <LoginForm onSignedIn={() => router.replace(redirectTo)} />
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
