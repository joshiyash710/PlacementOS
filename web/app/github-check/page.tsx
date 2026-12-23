"use client";

import { GitHubCheck } from "@/components/github/GitHubCheck";

/**
 * GitHub Check screen (`/github-check`, GitHub Check spec §8). Lets a student
 * scan their public GitHub into Demonstrated (unverified) skills. Auth/app-shell
 * wiring (the real JWT + nav entry) lands with the auth slice (ASM-1).
 */
export default function GitHubCheckPage() {
  return (
    <main className="mx-auto flex max-w-xl flex-col gap-6 px-4 py-8">
      <GitHubCheck />
    </main>
  );
}
