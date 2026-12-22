"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { InterviewRoom } from "@/components/interview/InterviewRoom";
import { ErrorCard } from "@/components/ui";

/**
 * Interview room page (`/interview/session?id=…`, spec §8.2). Static export has
 * no dynamic routes, so the session id arrives as a query param (strategy §2).
 */
function SessionInner() {
  const router = useRouter();
  const sessionId = useSearchParams().get("id");

  if (!sessionId) {
    return (
      <main className="mx-auto max-w-xl px-4 py-8">
        <ErrorCard
          title="Missing interview"
          message="This link is missing a session id. Start again from the setup screen."
          onRetry={() => router.push("/interview")}
          retryLabel="Back to setup"
        />
      </main>
    );
  }

  return (
    <InterviewRoom
      sessionId={sessionId}
      onEnd={() => router.push(`/report?id=${encodeURIComponent(sessionId)}`)}
    />
  );
}

export default function InterviewSessionPage() {
  return (
    <Suspense fallback={<main className="px-4 py-8 text-pale-blue">Loading…</main>}>
      <SessionInner />
    </Suspense>
  );
}
