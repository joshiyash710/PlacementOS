"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { InterviewRoom } from "@/components/interview/InterviewRoom";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { useAuth } from "@/context/AuthProvider";
import { ErrorCard } from "@/components/ui";

/**
 * Interview room page (`/interview/session?id=…`, spec §8.2). Static export has
 * no dynamic routes, so the session id arrives as a query param (strategy §2).
 * Protected by RequireAuth; the context JWT is passed to InterviewRoom (its REST
 * calls + the live WebSocket `?token=` both need the token string, FR-9).
 */
function SessionInner() {
  const router = useRouter();
  const { accessToken } = useAuth();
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
      authToken={accessToken}
      onEnd={() => router.push(`/report?id=${encodeURIComponent(sessionId)}`)}
    />
  );
}

export default function InterviewSessionPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<main className="px-4 py-8 text-ink-strong">Loading…</main>}>
        <SessionInner />
      </Suspense>
    </RequireAuth>
  );
}
