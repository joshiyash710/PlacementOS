"use client";

import { RequireAuth } from "@/components/auth/RequireAuth";
import { JobScan } from "@/components/opportunity/JobScan";

/**
 * Opportunities / Job scan screen (`/opportunities`, command-center spec §5.3,
 * PDF p7). The signed-in job-scan detail — a cobalt job card with highlighted
 * requirements + a gold "Prepare first" card and an evidence list.
 *
 * Static export keeps this a single sample `/opportunities` page (no dynamic
 * `[id]` route). Protected by RequireAuth — it is a signed-in app screen that
 * renders inside the AppShell cobalt sidebar.
 */
export default function OpportunitiesPage() {
  return (
    <RequireAuth>
      <JobScan />
    </RequireAuth>
  );
}
