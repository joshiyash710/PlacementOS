// Mock the SDK so tests never load the real package or open a connection.
jest.mock("@supabase/supabase-js", () => ({
  createClient: jest.fn((url: string, key: string) => ({ __fakeClient: { url, key } })),
}));

import { createClient } from "@supabase/supabase-js";
import { getSupabaseClient, resetSupabaseClientForTests } from "../supabaseClient";

describe("getSupabaseClient (T-AUTH-1)", () => {
  beforeEach(() => {
    resetSupabaseClientForTests();
    (createClient as jest.Mock).mockClear();
  });

  it("throws a clear, actionable error when the env is missing", () => {
    expect(() => getSupabaseClient(undefined, undefined)).toThrow(
      /NEXT_PUBLIC_SUPABASE_URL/,
    );
    // Never silently build a broken client.
    expect(createClient).not.toHaveBeenCalled();
  });

  it("builds a client from the url + anon key", () => {
    const client = getSupabaseClient("https://proj.supabase.co", "anon-key");
    expect(client).toBeDefined();
    expect(createClient).toHaveBeenCalledTimes(1);
    expect(createClient).toHaveBeenCalledWith("https://proj.supabase.co", "anon-key");
  });

  it("is a singleton — subsequent calls return the same instance without rebuilding", () => {
    const a = getSupabaseClient("https://proj.supabase.co", "anon-key");
    const b = getSupabaseClient("https://proj.supabase.co", "anon-key");
    expect(a).toBe(b);
    expect(createClient).toHaveBeenCalledTimes(1);
  });
});
