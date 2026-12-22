import {
  MAX_CLIP_BYTES,
  downmixToMono,
  encodeClipToWav,
  floatToWav,
  resampleTo,
  type DecodedAudio,
} from "../clipEncode";

/** Build a fake decoded AudioBuffer (no Web Audio needed). */
function fakeAudio(channels: Float32Array[], sampleRate: number): DecodedAudio {
  return {
    sampleRate,
    numberOfChannels: channels.length,
    length: channels[0].length,
    getChannelData: (c: number) => channels[c],
  };
}

function readHeader(buffer: ArrayBuffer) {
  const view = new DataView(buffer);
  const str = (off: number, len: number) =>
    String.fromCharCode(...new Uint8Array(buffer, off, len));
  return {
    riff: str(0, 4),
    wave: str(8, 4),
    fmt: str(12, 4),
    audioFormat: view.getUint16(20, true),
    channels: view.getUint16(22, true),
    sampleRate: view.getUint32(24, true),
    bitsPerSample: view.getUint16(34, true),
    dataTag: str(36, 4),
  };
}

describe("floatToWav (T-FE-12)", () => {
  it("writes a valid 16kHz mono 16-bit RIFF/WAVE header (iOS-playable)", () => {
    const wav = floatToWav(new Float32Array([0, 0.5, -0.5, 1, -1]), 16000);
    const h = readHeader(wav);
    expect(h.riff).toBe("RIFF");
    expect(h.wave).toBe("WAVE");
    expect(h.fmt).toBe("fmt ");
    expect(h.dataTag).toBe("data");
    expect(h.audioFormat).toBe(1); // PCM
    expect(h.channels).toBe(1); // mono
    expect(h.sampleRate).toBe(16000);
    expect(h.bitsPerSample).toBe(16);
    expect(wav.byteLength).toBe(44 + 5 * 2);
  });
});

describe("resampleTo (T-FE-12)", () => {
  it("is identity when rates match", () => {
    const s = new Float32Array([1, 2, 3]);
    expect(resampleTo(s, 16000, 16000)).toBe(s);
  });
  it("downsamples 48k → 16k to about a third of the samples", () => {
    const s = new Float32Array(4800); // 0.1s at 48k
    const out = resampleTo(s, 48000, 16000);
    expect(out.length).toBe(1600); // 0.1s at 16k
  });
});

describe("downmixToMono (T-FE-12)", () => {
  it("averages stereo channels", () => {
    const mono = downmixToMono(
      fakeAudio([new Float32Array([1, 1]), new Float32Array([0, -1])], 48000),
    );
    expect(Array.from(mono)).toEqual([0.5, 0]);
  });
});

describe("encodeClipToWav (T-FE-12, FR-F6 / AC-6)", () => {
  it("re-encodes a webm/opus clip to a 16kHz mono WAV blob", async () => {
    const decode = jest.fn(async () =>
      fakeAudio([new Float32Array(4800), new Float32Array(4800)], 48000),
    );
    const out = await encodeClipToWav(new Blob(["fake-webm"], { type: "audio/webm" }), {
      decode,
    });
    expect(decode).toHaveBeenCalledTimes(1);
    expect(out.type).toBe("audio/wav");
    // 4800 stereo @48k → 1600 mono @16k → WAV = 44-byte header + 1600*2 bytes.
    // The exact size proves the downmix-to-mono + resample-to-16k happened.
    expect(out.size).toBe(44 + 1600 * 2);
  });

  it("keeps a 120s clip well under the 50MB cap", async () => {
    const samples = new Float32Array(48000 * 120); // 120s at 48k
    const decode = jest.fn(async () => fakeAudio([samples], 48000));
    const out = await encodeClipToWav(new Blob(["x"]), { decode });
    expect(out.size).toBeLessThanOrEqual(MAX_CLIP_BYTES);
    expect(out.size).toBeLessThan(5 * 1024 * 1024); // ~3.84MB at 16k mono 16-bit
  });
});
