// T-AUTH-GUARD-1 (§15/AC-6): the CI assertion. Runs the auth-security scanners
// over the real web/ tree and asserts it is clean, then plants violations to
// prove the guard goes red when a service-role key or an AI import appears in
// web auth code. (The `web/security/` dir is excluded from the tree scan — the
// scanner module and this test legitimately contain the forbidden patterns.)

import { readFileSync, readdirSync, statSync } from "fs";
import { join } from "path";

import { AUTH_FILES, findAiImports, hasServiceRoleRef } from "../authGuard";

const WEB_ROOT = join(__dirname, "..", "..");
const SKIP_DIRS = new Set(["node_modules", ".next", "out", "security"]);

function walk(dir: string, acc: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    if (SKIP_DIRS.has(name)) continue;
    const full = join(dir, name);
    if (statSync(full).isDirectory()) walk(full, acc);
    else if (/\.(ts|tsx)$/.test(name)) acc.push(full);
  }
  return acc;
}

describe("auth security guard (T-AUTH-GUARD-1, §15/AC-6)", () => {
  it("finds no service-role key reference anywhere in web source", () => {
    const offenders = walk(WEB_ROOT).filter((f) => hasServiceRoleRef(readFileSync(f, "utf8")));
    expect(offenders).toEqual([]);
  });

  it("finds no AI/LLM import in the auth source files", () => {
    const offenders = AUTH_FILES.filter(
      (rel) => findAiImports(readFileSync(join(WEB_ROOT, rel), "utf8")).length > 0,
    );
    expect(offenders).toEqual([]);
  });

  // Positive controls — the guard is real, not inert.
  it("goes red when a service-role key is planted (and allows the safety comment)", () => {
    expect(hasServiceRoleRef("const k = process.env.SUPABASE_SERVICE_ROLE_KEY;")).toBe(true);
    expect(hasServiceRoleRef('createClient(url, "ey..service_role..token")')).toBe(true);
    expect(hasServiceRoleRef('const serviceRoleKey = "secret";')).toBe(true);
    // The intentional hyphenated prose warning must NOT trip the guard.
    expect(hasServiceRoleRef("// the service-role key must never reach the client")).toBe(false);
  });

  it("goes red when an AI/LLM import is planted (and allows prose)", () => {
    expect(findAiImports('import OpenAI from "openai";').length).toBeGreaterThan(0);
    expect(findAiImports('import { ChatAnthropic } from "@langchain/anthropic";').length).toBeGreaterThan(0);
    expect(findAiImports('const Groq = require("groq-sdk");').length).toBeGreaterThan(0);
    // Prose mentioning a provider outside an import is allowed.
    expect(findAiImports("// Your voice goes to Groq Whisper for transcription").length).toBe(0);
  });
});
