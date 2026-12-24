"use client";

import { RequireAuth } from "@/components/auth/RequireAuth";
import { GitHubCheck } from "@/components/github/GitHubCheck";

/**
 * GitHub Check screen (`/github-check`, GitHub Check spec §8). Lets a student
 * scan their public GitHub into Demonstrated (unverified) skills. Protected by
 * RequireAuth; authenticated via `authedFetch` inside GitHubCheck (FR-9/AC-3).
 */
export default function GitHubCheckPage() {
  return (
    <RequireAuth>
      <main className="mx-auto flex max-w-xl flex-col gap-6 px-4 py-8">
        <GitHubCheck />
      </main>
    </RequireAuth>
  );
}
