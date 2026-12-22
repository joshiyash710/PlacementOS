// Browser mic engine (T-FE-5): getUserMedia + MediaRecorder for the audio blob,
// plus an AnalyserNode loop that reports RMS energy to the VAD. This is the
// production seam behind MicController's `createEngine` prop; tests inject a
// fake instead (jsdom has no AudioContext/MediaRecorder). Nothing here runs
// until start() is called, so importing the module is safe anywhere.

export interface MicEngine {
  /** Begin capture; rejects if the mic is blocked/unavailable. */
  start: (onSample: (rms: number, atMs: number) => void) => Promise<void>;
  /** Stop capture and resolve the recorded audio blob. */
  stop: () => Promise<Blob>;
  /** Release the stream/analyser without producing a blob. */
  dispose: () => void;
}

export function createBrowserMicEngine(): MicEngine {
  let stream: MediaStream | null = null;
  let recorder: MediaRecorder | null = null;
  let audioCtx: AudioContext | null = null;
  let raf = 0;
  const chunks: BlobPart[] = [];

  async function start(onSample: (rms: number, atMs: number) => void) {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });

    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data);
    };
    recorder.start();

    const Ctx =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext: typeof AudioContext })
        .webkitAudioContext;
    audioCtx = new Ctx();
    const source = audioCtx.createMediaStreamSource(stream);
    const analyser = audioCtx.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);
    const buffer = new Float32Array(analyser.fftSize);

    const tick = () => {
      analyser.getFloatTimeDomainData(buffer);
      let sum = 0;
      for (let i = 0; i < buffer.length; i += 1) sum += buffer[i] * buffer[i];
      onSample(Math.sqrt(sum / buffer.length), performance.now());
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
  }

  function stopTracks() {
    cancelAnimationFrame(raf);
    stream?.getTracks().forEach((t) => t.stop());
    void audioCtx?.close();
    stream = null;
    audioCtx = null;
  }

  function stop(): Promise<Blob> {
    return new Promise((resolve) => {
      if (!recorder) {
        resolve(new Blob([], { type: "audio/webm" }));
        return;
      }
      recorder.onstop = () => {
        resolve(new Blob(chunks, { type: recorder?.mimeType || "audio/webm" }));
        stopTracks();
      };
      recorder.stop();
    });
  }

  function dispose() {
    try {
      if (recorder && recorder.state !== "inactive") recorder.stop();
    } catch {
      // ignore
    }
    stopTracks();
  }

  return { start, stop, dispose };
}
