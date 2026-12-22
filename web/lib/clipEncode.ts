// Client-side clip encode (T-FE-12, spec §9.5, FR-F6). Browsers record
// webm/opus, which iOS Safari cannot play, so a kept/published clip is
// re-encoded to 16kHz mono 16-bit WAV before upload, kept under the 50MB
// Supabase per-file cap. The DSP (downmix / resample / WAV) is pure so it is
// unit-testable; only the initial decode needs Web Audio and is injectable.

export const CLIP_SAMPLE_RATE = 16000; // 16kHz (spec §9.5)
export const MAX_CLIP_BYTES = 50 * 1024 * 1024; // Supabase 50MB/file cap

/** Minimal shape of a decoded AudioBuffer (what the browser / a fake provides). */
export interface DecodedAudio {
  sampleRate: number;
  numberOfChannels: number;
  length: number;
  getChannelData: (channel: number) => Float32Array;
}

export type AudioDecoder = (input: Blob) => Promise<DecodedAudio>;

/** Average all channels down to a single mono track. */
export function downmixToMono(audio: DecodedAudio): Float32Array {
  if (audio.numberOfChannels <= 1) return audio.getChannelData(0);
  const out = new Float32Array(audio.length);
  for (let c = 0; c < audio.numberOfChannels; c += 1) {
    const channel = audio.getChannelData(c);
    for (let i = 0; i < audio.length; i += 1) out[i] += channel[i] / audio.numberOfChannels;
  }
  return out;
}

/** Linear-interpolation resample from srcRate to dstRate. */
export function resampleTo(samples: Float32Array, srcRate: number, dstRate: number): Float32Array {
  if (srcRate === dstRate) return samples;
  const ratio = srcRate / dstRate;
  const outLength = Math.max(1, Math.round(samples.length / ratio));
  const out = new Float32Array(outLength);
  for (let i = 0; i < outLength; i += 1) {
    const srcPos = i * ratio;
    const i0 = Math.floor(srcPos);
    const i1 = Math.min(i0 + 1, samples.length - 1);
    out[i] = samples[i0] * (1 - (srcPos - i0)) + samples[i1] * (srcPos - i0);
  }
  return out;
}

/** Encode mono Float32 samples as a 16-bit PCM WAV (RIFF) container. */
export function floatToWav(samples: Float32Array, sampleRate: number): ArrayBuffer {
  const dataBytes = samples.length * 2;
  const buffer = new ArrayBuffer(44 + dataBytes);
  const view = new DataView(buffer);
  const writeString = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i));
  };

  writeString(0, "RIFF");
  view.setUint32(4, 36 + dataBytes, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true); // fmt chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate (sampleRate * blockAlign)
  view.setUint16(32, 2, true); // block align (mono * 16-bit)
  view.setUint16(34, 16, true); // bits per sample
  writeString(36, "data");
  view.setUint32(40, dataBytes, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }
  return buffer;
}

async function defaultDecode(input: Blob): Promise<DecodedAudio> {
  const Ctx =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const ctx = new Ctx();
  try {
    return (await ctx.decodeAudioData(await input.arrayBuffer())) as unknown as DecodedAudio;
  } finally {
    void ctx.close();
  }
}

export interface EncodeClipOptions {
  decode?: AudioDecoder;
  targetRate?: number;
}

/**
 * Re-encode a recorded clip (webm/opus Blob) to a 16kHz mono WAV Blob that iOS
 * Safari can play. Rejects if the result would exceed the 50MB cap.
 */
export async function encodeClipToWav(
  input: Blob,
  { decode = defaultDecode, targetRate = CLIP_SAMPLE_RATE }: EncodeClipOptions = {},
): Promise<Blob> {
  const decoded = await decode(input);
  const mono = downmixToMono(decoded);
  const resampled = resampleTo(mono, decoded.sampleRate, targetRate);
  const wav = floatToWav(resampled, targetRate);
  if (wav.byteLength > MAX_CLIP_BYTES) {
    throw new Error(`Clip is too large after encoding (> ${MAX_CLIP_BYTES} bytes).`);
  }
  return new Blob([wav], { type: "audio/wav" });
}
