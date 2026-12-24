// Module-level auth store (T-AUTH-2, auth & app-shell spec §9/FR-4/FR-5).
// The one place non-React code (notably the `authedFetch` wrapper) can read the
// current access token + trigger a sign-out, WITHOUT a React hook. The
// AuthProvider keeps `token` and `signOut` in sync with the live session.
// Mirrors the repo's `sessionStore` zustand precedent.

import { create } from "zustand";

interface AuthStoreState {
  /** Current access-token JWT, or null when signed out. */
  token: string | null;
  /** Sign the user out — set by the AuthProvider; no-op until then. */
  signOut: () => void | Promise<void>;
  setToken: (token: string | null) => void;
  setSignOut: (fn: () => void | Promise<void>) => void;
}

export const useAuthStore = create<AuthStoreState>((set) => ({
  token: null,
  signOut: () => {},
  setToken: (token) => set({ token }),
  setSignOut: (fn) => set({ signOut: fn }),
}));
