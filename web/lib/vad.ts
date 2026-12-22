// Pure hysteresis voice-activity detection (T-FE-5, FR-C1/C2, spec §8.2).
// No Web Audio dependency — it consumes RMS energy samples and emits
// speech-start / speech-end events, so it is fully unit-testable. MicController
// feeds it samples from an AnalyserNode.

export interface VadConfig {
  /** RMS energy to START a speech segment. */
  startThreshold: number;
  /** Lower RMS to CONTINUE a segment (hysteresis: continue < start). */
  continueThreshold: number;
  /** Silence this long (ms) ends the segment (pause tolerance). */
  pauseToleranceMs: number;
  /** A segment shorter than this (ms) is not real speech (never uploaded). */
  minSpeechMs: number;
}

export const DEFAULT_VAD: VadConfig = {
  startThreshold: 0.04,
  continueThreshold: 0.02,
  pauseToleranceMs: 1800, // ~1.8s pause tolerance
  minSpeechMs: 600, // ≥600ms real-speech gate
};

export type VadEvent =
  | { type: "speech-start"; at: number }
  | { type: "speech-end"; at: number; speechMs: number; realSpeech: boolean };

export interface Vad {
  /** Feed one energy sample; returns an event when state changes, else null. */
  push: (rms: number, nowMs: number) => VadEvent | null;
  reset: () => void;
  isSpeaking: () => boolean;
}

/** RMS (root-mean-square) energy of a normalized (-1..1) PCM frame. */
export function rmsOf(samples: Float32Array | number[]): number {
  if (samples.length === 0) return 0;
  let sum = 0;
  for (let i = 0; i < samples.length; i += 1) sum += samples[i] * samples[i];
  return Math.sqrt(sum / samples.length);
}

export function createVad(config: VadConfig = DEFAULT_VAD): Vad {
  let speaking = false;
  let startedAt = 0;
  let lastAboveAt = 0; // last sample time at/above the continue threshold

  function reset() {
    speaking = false;
    startedAt = 0;
    lastAboveAt = 0;
  }

  function push(rms: number, nowMs: number): VadEvent | null {
    if (!speaking) {
      if (rms >= config.startThreshold) {
        speaking = true;
        startedAt = nowMs;
        lastAboveAt = nowMs;
        return { type: "speech-start", at: nowMs };
      }
      return null;
    }

    // Already in a segment.
    if (rms >= config.continueThreshold) {
      lastAboveAt = nowMs; // still talking (hysteresis keeps us in)
      return null;
    }

    // Below the continue threshold → accumulating silence.
    if (nowMs - lastAboveAt >= config.pauseToleranceMs) {
      const speechMs = lastAboveAt - startedAt;
      speaking = false;
      return {
        type: "speech-end",
        at: nowMs,
        speechMs,
        realSpeech: speechMs >= config.minSpeechMs,
      };
    }
    return null;
  }

  return { push, reset, isSpeaking: () => speaking };
}
