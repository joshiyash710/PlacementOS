// Upload answer audio for transcription (T-FE-5). POST /api/interviews/{id}/stt
// is multipart: an `audio` file part + optional comma-separated `vocab`
// (api/routes/interviews.py). Audio travels here, NOT over the WebSocket.

import { apiUrl } from "./config";
import { ApiError } from "./interview";

export interface SttResult {
  text: string;
  low_confidence: boolean;
}

export interface UploadAnswerOptions {
  vocab?: string[];
  authToken?: string | null;
  /** Filename hint for the multipart part (extension signals the MIME). */
  filename?: string;
  fetchImpl?: typeof fetch;
}

export async function uploadAnswerAudio(
  sessionId: string,
  audio: Blob,
  {
    vocab = [],
    authToken = null,
    filename = "answer.webm",
    fetchImpl = fetch,
  }: UploadAnswerOptions = {},
): Promise<SttResult> {
  const form = new FormData();
  form.append("audio", audio, filename);
  if (vocab.length > 0) form.append("vocab", vocab.join(","));

  const headers: Record<string, string> = {};
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  const res = await fetchImpl(apiUrl(`/api/interviews/${sessionId}/stt`), {
    method: "POST",
    headers, // NB: do not set Content-Type — the browser sets the multipart boundary.
    body: form,
  });

  if (!res.ok) {
    let code = "unknown";
    let message = `Transcription failed (HTTP ${res.status})`;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
      }
    } catch {
      // keep generic message
    }
    throw new ApiError(code, res.status, message);
  }

  return (await res.json()) as SttResult;
}
