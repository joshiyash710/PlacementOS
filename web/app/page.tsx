"use client";

import { Dashboard } from "@/components/dashboard/Dashboard";
import { MarketingLanding } from "@/components/marketing/MarketingLanding";
import { useAuth } from "@/context/AuthProvider";

/**
 * Home (`/`, public). The PDF's signed-in Home is the "Today" dashboard, while
 * the marketing landing is the signed-out `/` — so `/` is auth-aware:
 *
 *  - signed_in  → <Dashboard/>        (PDF p5 — renders inside the AppShell sidebar)
 *  - signed_out → <MarketingLanding/> (PDF p1–4)
 *  - loading    → <MarketingLanding/> (avoid a flash of neutral/empty chrome)
 *
 * The route stays public (no RequireAuth): AppShell already swaps between the
 * cobalt sidebar (signed-in) and the marketing top-nav (signed-out) around it.
 */
export default function HomePage() {
  const { status } = useAuth();

  if (status === "signed_in") {
    return <Dashboard />;
  }

  // signed_out and loading both render the marketing landing (no flash).
  return <MarketingLanding />;
}
