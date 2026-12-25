"use client";

import { useState } from "react";
import { checkMicrophone, isOnline, type MicStatus } from "@/lib/equipment";
import { Banner } from "@/components/ui";

/**
 * T-FE-3 — mic + network pre-flight (spec §8.1). Informational: a blocked mic
 * is not an error — the student can answer by typing (handled in the room,
 * T-FE-6). `checkMic` is injectable for tests.
 */
export interface EquipmentCheckProps {
  checkMic?: () => Promise<MicStatus>;
  online?: boolean;
  className?: string;
}

const MIC_LABEL: Record<MicStatus, string> = {
  unknown: "Not checked yet",
  checking: "Checking…",
  ok: "Microphone ready",
  blocked: "Microphone unavailable — you can answer by typing instead",
};

export function EquipmentCheck({
  checkMic = checkMicrophone,
  online = isOnline(),
  className,
}: EquipmentCheckProps) {
  const [mic, setMic] = useState<MicStatus>("unknown");

  async function runCheck() {
    setMic("checking");
    setMic(await checkMic());
  }

  return (
    <section
      aria-labelledby="equipment-heading"
      className={`flex flex-col gap-2 ${className ?? ""}`}
    >
      <h2 id="equipment-heading" className="font-display text-sm text-ink-strong">
        Equipment check
      </h2>

      <div className="flex items-center justify-between gap-3 rounded bg-surface-subtle px-3 py-2">
        <span
          className={`text-sm ${mic === "blocked" ? "text-ink-muted" : "text-ink-strong"}`}
        >
          {MIC_LABEL[mic]}
        </span>
        <button
          type="button"
          onClick={runCheck}
          disabled={mic === "checking"}
          className="shrink-0 rounded bg-cobalt px-3 py-1.5 text-sm text-white disabled:opacity-45"
        >
          {mic === "unknown" ? "Check microphone" : "Re-check"}
        </button>
      </div>

      {!online ? (
        <Banner variant="warning">
          You appear to be offline. Reconnect before starting so the interview
          can stream.
        </Banner>
      ) : null}
    </section>
  );
}
