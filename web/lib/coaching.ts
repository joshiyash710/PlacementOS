// Private coaching sheet (T-FE-10). POST /api/interviews/{id}/coach runs one
// batched call and returns a private sheet (spec §11.9 / §13.5, FR-G1..G4).
// PRIVATE: never shown on a Proof Card / public projection (FR-G3).

import { apiUrl } from "./config";
import { ApiError } from "./interview";

export interface CoachItem {
  question: string;
  model_answer_covers: string[];
  improvements: string[];
  practice: string;
}

export interface CoachingSheet {
  introduction: string;
  coaching: CoachItem[];
}

export interface GenerateCoachingOptions {
  authToken?: string | null;
  fetchImpl?: typeof fetch;
}

export async function generateCoaching(
  sessionId: string,
  { authToken = null, fetchImpl = fetch }: GenerateCoachingOptions = {},
): Promise<CoachingSheet> {
  const headers: Record<string, string> = {};
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  const res = await fetchImpl(apiUrl(`/api/interviews/${sessionId}/coach`), {
    method: "POST",
    headers,
  });

  if (!res.ok) {
    let code = "unknown";
    let message = `Could not generate coaching (HTTP ${res.status})`;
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

  return (await res.json()) as CoachingSheet;
}

/** Render the sheet as a downloadable Markdown prep sheet (FR-G1). */
export function coachingToMarkdown(sheet: CoachingSheet): string {
  const lines: string[] = [
    "# Your interview prep sheet (private)",
    "",
    "_This is for you only. It is never shown on your Proof Card._",
    "",
    "## Suggested introduction",
    sheet.introduction.trim(),
    "",
  ];

  sheet.coaching.forEach((item, index) => {
    lines.push(`## Question ${index + 1}: ${item.question}`, "");
    if (item.model_answer_covers.length > 0) {
      lines.push("**A strong answer covers**");
      item.model_answer_covers.forEach((point) => lines.push(`- ${point}`));
      lines.push("");
    }
    if (item.improvements.length > 0) {
      lines.push("**What to improve**");
      item.improvements.forEach((point) => lines.push(`- ${point}`));
      lines.push("");
    }
    lines.push(`**Practice:** ${item.practice}`, "");
  });

  return lines.join("\n");
}
