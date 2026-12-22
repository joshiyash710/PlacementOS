// Mic + network pre-flight for the setup screen (T-FE-3, spec §8.1).
// Pure/injectable so it is testable in jsdom (which has no real mediaDevices).

export type MicStatus = "unknown" | "checking" | "ok" | "blocked";

/**
 * Request mic access once to confirm it works, then immediately release it
 * (we do not record here — recording starts in the room, T-FE-4/5). A blocked
 * or unavailable mic resolves to "blocked" so the UI can surface typed-answer
 * mode rather than throwing.
 */
export async function checkMicrophone(
  mediaDevices: MediaDevices | undefined = typeof navigator !== "undefined"
    ? navigator.mediaDevices
    : undefined,
): Promise<MicStatus> {
  if (!mediaDevices?.getUserMedia) return "blocked";
  try {
    const stream = await mediaDevices.getUserMedia({ audio: true });
    stream.getTracks().forEach((track) => track.stop());
    return "ok";
  } catch {
    return "blocked";
  }
}

/** Best-effort online check; assumes online when the API is unavailable. */
export function isOnline(
  nav: Pick<Navigator, "onLine"> | undefined = typeof navigator !== "undefined"
    ? navigator
    : undefined,
): boolean {
  return nav ? nav.onLine !== false : true;
}
