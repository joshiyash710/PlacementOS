// T-AUTH-TEST-2 (red): AuthProvider state machine — loading → signed_in when a
// session resolves, → signed_out after signOut, reacts to onAuthStateChange,
// exposes accessToken, and mirrors the token + signOut into the authStore for
// non-React consumers. Driven entirely by a fake Supabase client.

import { act, render, screen, waitFor } from "@testing-library/react";

import { AuthProvider, useAuth } from "../AuthProvider";
import { useAuthStore } from "@/stores/authStore";

jest.mock("@supabase/supabase-js", () => ({ createClient: jest.fn() }));

const USER = { id: "u1", email: "a@b.co" };
const SESSION = { access_token: "jwt-abc", user: USER };

type Cb = (event: string, session: unknown) => void;

function makeFakeClient(initialSession: unknown = null) {
  let cb: Cb | null = null;
  const unsubscribe = jest.fn();
  return {
    trigger: (event: string, session: unknown) => cb?.(event, session),
    unsubscribe,
    auth: {
      getSession: jest.fn(async () => ({ data: { session: initialSession }, error: null })),
      onAuthStateChange: jest.fn((fn: Cb) => {
        cb = fn;
        return { data: { subscription: { unsubscribe } } };
      }),
      signInWithPassword: jest.fn(async () => ({ data: { session: SESSION, user: USER }, error: null })),
      signUp: jest.fn(async () => ({ data: { session: null, user: USER }, error: null })),
      signOut: jest.fn(async () => ({ error: null })),
    },
  };
}

function Probe() {
  const { status, accessToken } = useAuth();
  return (
    <div>
      <span data-testid="status">{status}</span>
      <span data-testid="token">{accessToken ?? "none"}</span>
    </div>
  );
}

beforeEach(() => {
  useAuthStore.getState().setToken(null);
});

describe("AuthProvider (T-AUTH-2)", () => {
  it("starts loading then settles to signed_out with no session", async () => {
    const client = makeFakeClient(null);
    render(
      <AuthProvider client={client as never}>
        <Probe />
      </AuthProvider>,
    );
    // First commit is the loading state.
    expect(screen.getByTestId("status").textContent).toBe("loading");
    await waitFor(() => expect(screen.getByTestId("status").textContent).toBe("signed_out"));
    expect(screen.getByTestId("token").textContent).toBe("none");
  });

  it("restores a persisted session → signed_in and exposes the token", async () => {
    const client = makeFakeClient(SESSION);
    render(
      <AuthProvider client={client as never}>
        <Probe />
      </AuthProvider>,
    );
    await waitFor(() => expect(screen.getByTestId("status").textContent).toBe("signed_in"));
    expect(screen.getByTestId("token").textContent).toBe("jwt-abc");
  });

  it("mirrors the access token into the authStore for non-React code", async () => {
    const client = makeFakeClient(SESSION);
    render(
      <AuthProvider client={client as never}>
        <Probe />
      </AuthProvider>,
    );
    await waitFor(() => expect(useAuthStore.getState().token).toBe("jwt-abc"));
  });

  it("reacts to onAuthStateChange: signing out clears status + store token", async () => {
    const client = makeFakeClient(SESSION);
    render(
      <AuthProvider client={client as never}>
        <Probe />
      </AuthProvider>,
    );
    await waitFor(() => expect(screen.getByTestId("status").textContent).toBe("signed_in"));

    await act(async () => {
      client.trigger("SIGNED_OUT", null);
    });

    await waitFor(() => expect(screen.getByTestId("status").textContent).toBe("signed_out"));
    expect(screen.getByTestId("token").textContent).toBe("none");
    expect(useAuthStore.getState().token).toBeNull();
  });

  it("exposes a store signOut that invokes the client sign-out", async () => {
    const client = makeFakeClient(SESSION);
    render(
      <AuthProvider client={client as never}>
        <Probe />
      </AuthProvider>,
    );
    await waitFor(() => expect(screen.getByTestId("status").textContent).toBe("signed_in"));

    await act(async () => {
      useAuthStore.getState().signOut();
    });

    expect(client.auth.signOut).toHaveBeenCalled();
  });

  it("unsubscribes from auth changes on unmount", async () => {
    const client = makeFakeClient(null);
    const { unmount } = render(
      <AuthProvider client={client as never}>
        <Probe />
      </AuthProvider>,
    );
    await waitFor(() => expect(screen.getByTestId("status").textContent).toBe("signed_out"));
    unmount();
    expect(client.unsubscribe).toHaveBeenCalled();
  });
});
