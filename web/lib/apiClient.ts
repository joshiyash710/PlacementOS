// Auth-aware fetch wrapper (T-AUTH-2, auth & app-shell spec §9/FR-5/FR-10).
// This is the ONE place the access token is attached to PlacementOS API calls
// and the ONE place a 401 is handled. It is supplied to the existing libs via
// their built-in `fetchImpl` param, so no call site threads a token or forgets
// the 401 handling.
//
// `authedFetch` is a plain function (not a hook/component), so it reads the
// token from the module-level `authStore` and redirects via `window.location`
// — both safe outside React. A `useAuthedFetch()` hook returns the same wrapper
// for component convenience.

import { useAuthStore } from "@/stores/authStore";

interface AuthedFetchDeps {
  /** Underlying fetch (default: global fetch). */
  fetchImpl?: typeof fetch;
  /** Current token source (default: the auth store). */
  getToken?: () => string | null;
  /** Called once when a response is a 401 (default: store signOut + redirect). */
  onUnauthorized?: () => void;
}

let redirecting = false;

/** Default 401 handler: clear the session and route to /login exactly once. */
function defaultOnUnauthorized(): void {
  void useAuthStore.getState().signOut();
  if (redirecting) return;
  redirecting = true;
  if (typeof window !== "undefined") {
    window.location.assign("/login");
  }
}

/**
 * Build an auth-aware fetch. Pure over its injected deps so tests drive fakes;
 * the exported `authedFetch` wires the real store + window.
 */
export function createAuthedFetch(deps: AuthedFetchDeps = {}): typeof fetch {
  const {
    getToken = () => useAuthStore.getState().token,
    onUnauthorized = defaultOnUnauthorized,
  } = deps;
  // Resolve fetch lazily at call time: the default export is built at module
  // load, where a bare `fetch` default would throw in non-browser/test envs.
  const doFetch: typeof fetch = (input, init) => (deps.fetchImpl ?? fetch)(input, init);

  return async (input, init) => {
    const headers = new Headers(init?.headers);
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);

    const res = await doFetch(input, { ...init, headers });

    // Central 401 handling: sign out + redirect once. The failed request is NOT
    // retried — we return the 401 so the caller's error path still runs.
    if (res.status === 401) onUnauthorized();

    return res;
  };
}

/** Process-wide authed fetch — attach the store token, central 401 handling. */
export const authedFetch: typeof fetch = createAuthedFetch();

/** Component convenience: returns the shared `authedFetch` wrapper. */
export function useAuthedFetch(): typeof fetch {
  return authedFetch;
}

/** Test-only: reset the one-shot redirect guard between cases. */
export function resetRedirectGuardForTests(): void {
  redirecting = false;
}
