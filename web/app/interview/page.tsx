"use client";

import { useRouter } from "next/navigation";
import { EquipmentCheck } from "@/components/interview/EquipmentCheck";
import { SetupForm } from "@/components/interview/SetupForm";

/**
 * Interview setup screen (`/interview`, spec §8.1). Shows the brief + equipment
 * check + setup form. On a prepared plan it enters the room (T-FE-4) via a
 * query param — static export has no dynamic routes (strategy §2).
 */
export default function InterviewSetupPage() {
  const router = useRouter();

  return (
    <main className="mx-auto flex max-w-xl flex-col gap-6 px-4 py-8">
      <header className="flex flex-col gap-1">
        <h1 className="font-display text-xl text-pale-blue">
          Your project interview
        </h1>
        <p className="text-sm text-text-muted">
          A short, spoken interview about your own work. Every question comes
          from the project you share — you stay in control of your mic and data.
        </p>
      </header>

      <EquipmentCheck />

      <SetupForm
        onReady={(sessionId) =>
          router.push(`/interview/session?id=${encodeURIComponent(sessionId)}`)
        }
      />
    </main>
  );
}
