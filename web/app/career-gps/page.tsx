"use client";

import { RequireAuth } from "@/components/auth/RequireAuth";
import { CareerGps } from "@/components/prepare/CareerGps";

/**
 * Career GPS screen (`/career-gps`, command-center spec §5.4, PDF p6). The
 * signed-in route diagram — the reused TransitMap plus a cobalt "Docker" detail
 * card. Protected by RequireAuth — it is a signed-in app screen that renders
 * inside the AppShell cobalt sidebar.
 */
export default function CareerGpsPage() {
  return (
    <RequireAuth>
      <CareerGps />
    </RequireAuth>
  );
}
