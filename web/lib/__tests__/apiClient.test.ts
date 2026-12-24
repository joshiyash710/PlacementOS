// T-AUTH-TEST-2 (red): authedFetch attaches the Bearer token from the store and
// handles a 401 centrally (signOut + redirect once, no retry). Uses an
// injectable factory so no real fetch/window/store is touched.

import { createAuthedFetch } from "../apiClient";

/** A minimal Response-shaped stub (jsdom here has no global Response). */
function fakeRes(status: number): Response {
  return { status, ok: status >= 200 && status < 300 } as Response;
}

describe("authedFetch (T-AUTH-2)", () => {
  it("attaches Authorization: Bearer <token> from the token source", async () => {
    const fetchImpl = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      fakeRes(200),
    );
    const af = createAuthedFetch({
      fetchImpl,
      getToken: () => "jwt-123",
      onUnauthorized: jest.fn(),
    });

    await af("https://api.test/x");

    const init = fetchImpl.mock.calls[0][1] as RequestInit;
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer jwt-123");
  });

  it("omits Authorization when there is no token", async () => {
    const fetchImpl = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      fakeRes(200),
    );
    const af = createAuthedFetch({ fetchImpl, getToken: () => null, onUnauthorized: jest.fn() });

    await af("https://api.test/x");

    const init = fetchImpl.mock.calls[0][1] as RequestInit;
    const headers = new Headers(init?.headers);
    expect(headers.get("Authorization")).toBeNull();
  });

  it("preserves caller method, body, and headers", async () => {
    const fetchImpl = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      fakeRes(200),
    );
    const af = createAuthedFetch({ fetchImpl, getToken: () => "jwt", onUnauthorized: jest.fn() });

    await af("https://api.test/x", {
      method: "POST",
      body: "{}",
      headers: { "Content-Type": "application/json" },
    });

    const init = fetchImpl.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.body).toBe("{}");
    const headers = new Headers(init.headers);
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("Authorization")).toBe("Bearer jwt");
  });

  it("on 401 calls onUnauthorized once and does NOT retry", async () => {
    const fetchImpl = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      fakeRes(401),
    );
    const onUnauthorized = jest.fn();
    const af = createAuthedFetch({ fetchImpl, getToken: () => "jwt", onUnauthorized });

    const res = await af("https://api.test/x");

    expect(res.status).toBe(401);
    expect(fetchImpl).toHaveBeenCalledTimes(1); // no retry loop
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("does not call onUnauthorized on a 2xx/other response", async () => {
    const onUnauthorized = jest.fn();
    const af = createAuthedFetch({
      fetchImpl: async () => fakeRes(403),
      getToken: () => "jwt",
      onUnauthorized,
    });

    await af("https://api.test/x");

    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("default authedFetch reads the token from the auth store", async () => {
    // Drive the module-level default wrapper via a globally-mocked fetch.
    const { useAuthStore } = await import("@/stores/authStore");
    const { authedFetch } = await import("../apiClient");
    const globalFetch = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      fakeRes(200),
    );
    const prev = global.fetch;
    global.fetch = globalFetch as typeof fetch;
    useAuthStore.getState().setToken("store-jwt");

    try {
      await authedFetch("https://api.test/x");
      const init = globalFetch.mock.calls[0][1] as RequestInit;
      expect(new Headers(init.headers).get("Authorization")).toBe("Bearer store-jwt");
    } finally {
      global.fetch = prev;
      useAuthStore.getState().setToken(null);
    }
  });
});
