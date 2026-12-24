"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { fetchReport, type InterviewReport } from "@/lib/report";
import { ReportView } from "@/components/interview/ReportView";
import { CoachingSheet } from "@/components/interview/CoachingSheet";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { useAuth } from "@/context/AuthProvider";
import { ErrorCard, Spinner } from "@/components/ui";

/**
 * Report page (`/report?id=…`, spec §8.4). Polls while the server is still
 * scoring (202) and shows a calm "being prepared" pulse — not a fake progress
 * bar. Static export has no dynamic routes, so the id is a query param.
 * Protected by RequireAuth; the context JWT is passed to the report + coaching
 * lib calls (FR-9).
 */
type Phase = "loading" | "preparing" | "ready" | "error";

function ReportInner() {
  const router = useRouter();
  const { accessToken } = useAuth();
  const sessionId = useSearchParams().get("id");
  const [phase, setPhase] = useState<Phase>("loading");
  const [report, setReport] = useState<InterviewReport | null>(null);

  const load = useCallback(async () => {
    if (!sessionId) return;
    try {
      const result = await fetchReport(sessionId, { authToken: accessToken });
      if (result.status === "ready") {
        setReport(result.report);
        setPhase("ready");
      } else {
        setPhase("preparing");
      }
    } catch {
      setPhase("error");
    }
  }, [sessionId, accessToken]);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll gently while the report is still being prepared.
  useEffect(() => {
    if (phase !== "preparing") return;
    const timer = setTimeout(() => void load(), 2500);
    return () => clearTimeout(timer);
  }, [phase, load]);

  if (!sessionId) {
    return (
      <ErrorCard
        title="Missing report"
        message="This link is missing a session id."
        onRetry={() => router.push("/interview")}
        retryLabel="Back to setup"
      />
    );
  }

  if (phase === "error") {
    return (
      <ErrorCard
        title="Scoring did not complete"
        message="You can still view your transcript. Try scoring again in a moment."
        source="Source: judge model"
        onRetry={() => {
          setPhase("loading");
          void load();
        }}
        retryLabel="Try scoring again"
      />
    );
  }

  if (phase === "ready" && report) {
    return (
      <div className="flex flex-col gap-8">
        <ReportView report={report} />
        <CoachingSheet sessionId={sessionId} authToken={accessToken} />
      </div>
    );
  }

  return <Spinner label="Your report is being prepared…" />;
}

export default function ReportPage() {
  return (
    <RequireAuth>
      <main className="mx-auto max-w-2xl px-4 py-8">
        <Suspense fallback={<Spinner label="Loading…" />}>
          <ReportInner />
        </Suspense>
      </main>
    </RequireAuth>
  );
}
