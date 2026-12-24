// Route guard (T-AUTH-3, auth & app-shell spec §9/FR-6/FR-7). Wrap protected
// pages: a spinner while the session is loading, a redirect to /login when
// signed out (preserving the intended path so the user lands back there after
// login), and the children only once signed in. Protected content is NEVER
// rendered while loading or signed out — no flash (AC-4).
//
// Public routes (`/`, `/proof`) must NOT be wrapped in this guard.

"use client";

import { useEffect, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";

import { useAuth } from "@/context/AuthProvider";
import { Spinner } from "@/components/ui";

export interface RequireAuthProps {
  children: ReactNode;
}

export function RequireAuth({ children }: RequireAuthProps) {
  const { status } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (status !== "signed_out") return;
    // Preserve where the user was headed, but never a self-referential loop.
    const target =
      pathname && pathname !== "/login"
        ? `/login?redirect=${encodeURIComponent(pathname)}`
        : "/login";
    router.replace(target);
  }, [status, pathname, router]);

  if (status === "signed_in") return <>{children}</>;

  // loading OR signed_out (pre-redirect): show a spinner, never the children.
  return (
    <div className="flex min-h-[40vh] items-center justify-center">
      <Spinner label="Checking your session…" />
    </div>
  );
}
