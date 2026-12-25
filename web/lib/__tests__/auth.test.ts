// Mock the SDK so importing auth.ts → supabaseClient.ts never loads the real
// package. auth.ts takes an injected client, so these tests drive fakes.
jest.mock("@supabase/supabase-js", () => ({ createClient: jest.fn() }));

import { AuthError, signIn, signOut, signUp } from "../auth";

type AuthMethods = {
  signInWithPassword?: jest.Mock;
  signUp?: jest.Mock;
  signOut?: jest.Mock;
};

function fakeClient(auth: AuthMethods) {
  return { auth } as never;
}

const SESSION = { access_token: "jwt", user: { id: "u1" } };

describe("signIn (T-AUTH-1)", () => {
  it("returns the session/user on success", async () => {
    const client = fakeClient({
      signInWithPassword: jest.fn(async () => ({
        data: { session: SESSION, user: { id: "u1" } },
        error: null,
      })),
    });
    const data = await signIn("a@b.co", "pw", client);
    expect(data.session).toBe(SESSION);
  });

  it("maps invalid credentials (by code) to a non-leaky message", async () => {
    const client = fakeClient({
      signInWithPassword: jest.fn(async () => ({
        data: { session: null, user: null },
        error: { code: "invalid_credentials", message: "Invalid login credentials" },
      })),
    });
    const err = await signIn("a@b.co", "wrong", client).catch((e) => e);
    expect(err).toBeInstanceOf(AuthError);
    expect(err.code).toBe("invalid_credentials");
    expect(err.message).toBe("Email or password is incorrect.");
  });

  it("maps invalid credentials (by message only, no code) the same way", async () => {
    const client = fakeClient({
      signInWithPassword: jest.fn(async () => ({
        data: {},
        error: { message: "Invalid login credentials" },
      })),
    });
    const err = await signIn("a@b.co", "wrong", client).catch((e) => e);
    expect(err.code).toBe("invalid_credentials");
    // Non-leaky: never distinguishes "no such user" from "wrong password".
    expect(err.message).toBe("Email or password is incorrect.");
  });

  it("maps an unconfirmed email to the confirm-first message", async () => {
    const client = fakeClient({
      signInWithPassword: jest.fn(async () => ({
        data: {},
        error: { code: "email_not_confirmed", message: "Email not confirmed" },
      })),
    });
    const err = await signIn("a@b.co", "pw", client).catch((e) => e);
    expect(err.code).toBe("email_not_confirmed");
    expect(err.message).toMatch(/confirm your email/i);
  });

  it("maps a thrown network/fetch failure to the network message", async () => {
    const client = fakeClient({
      signInWithPassword: jest.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    });
    const err = await signIn("a@b.co", "pw", client).catch((e) => e);
    expect(err.code).toBe("network");
    expect(err.message).toMatch(/couldn't reach the server/i);
  });

  it("falls back to a generic non-leaky message for unknown errors", async () => {
    const client = fakeClient({
      signInWithPassword: jest.fn(async () => ({
        data: {},
        error: { message: "something weird" },
      })),
    });
    const err = await signIn("a@b.co", "pw", client).catch((e) => e);
    expect(err.code).toBe("unknown");
    expect(err.message).toMatch(/something went wrong/i);
  });
});

describe("signUp (T-AUTH-1)", () => {
  it("returns data with a null session when email confirmation is required", async () => {
    const client = fakeClient({
      signUp: jest.fn(async () => ({
        data: { session: null, user: { id: "u1" } },
        error: null,
      })),
    });
    const data = await signUp("a@b.co", "pw", undefined, client);
    // Caller shows the "check your email" state; no session yet, no throw.
    expect(data.session).toBeNull();
    expect(data.user).toEqual({ id: "u1" });
  });

  it("passes the full name as Supabase user metadata (full_name)", async () => {
    const signUpMock = jest.fn(async () => ({
      data: { session: null, user: { id: "u1" } },
      error: null,
    }));
    const client = fakeClient({ signUp: signUpMock });
    await signUp("a@b.co", "pw", "Ada Lovelace", client);
    expect(signUpMock).toHaveBeenCalledWith({
      email: "a@b.co",
      password: "pw",
      options: { data: { full_name: "Ada Lovelace" } },
    });
  });

  it("omits the options block when no full name is given", async () => {
    const signUpMock = jest.fn(async () => ({
      data: { session: null, user: { id: "u1" } },
      error: null,
    }));
    const client = fakeClient({ signUp: signUpMock });
    await signUp("a@b.co", "pw", undefined, client);
    expect(signUpMock).toHaveBeenCalledWith({ email: "a@b.co", password: "pw" });
  });

  it("maps a sign-up error to an AuthError", async () => {
    const client = fakeClient({
      signUp: jest.fn(async () => ({ data: {}, error: { message: "boom" } })),
    });
    await expect(signUp("a@b.co", "pw", undefined, client)).rejects.toBeInstanceOf(AuthError);
  });
});

describe("signOut (T-AUTH-1)", () => {
  it("resolves on success", async () => {
    const client = fakeClient({ signOut: jest.fn(async () => ({ error: null })) });
    await expect(signOut(client)).resolves.toBeUndefined();
  });

  it("maps a sign-out error to an AuthError", async () => {
    const client = fakeClient({
      signOut: jest.fn(async () => ({ error: { message: "nope" } })),
    });
    await expect(signOut(client)).rejects.toBeInstanceOf(AuthError);
  });
});
