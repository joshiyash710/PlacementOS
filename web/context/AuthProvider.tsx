// Auth context (T-AUTH-2, auth & app-shell spec §9/FR-4). Owns the live session
// and exposes { session, user, accessToken, status, signIn, signUp, signOut }.
// On mount it restores the persisted session and subscribes to
// onAuthStateChange; it mirrors the current token + a signOut callback into the
// module-level `authStore` so non-React code (authedFetch) can read them.
//
// The Supabase client is injectable so tests drive a fake with no network.

"use client";

import type { Session, SupabaseClient, User } from "@supabase/supabase-js";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { signIn as libSignIn, signUp as libSignUp, type AuthData } from "@/lib/auth";
import { getSupabaseClient } from "@/lib/supabaseClient";
import { useAuthStore } from "@/stores/authStore";

export type AuthStatus = "loading" | "signed_in" | "signed_out";

export interface AuthContextValue {
  session: Session | null;
  user: User | null;
  accessToken: string | null;
  status: AuthStatus;
  signIn: (email: string, password: string) => Promise<AuthData>;
  signUp: (email: string, password: string, fullName?: string) => Promise<AuthData>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: ReactNode;
  /** Injectable for tests; defaults to the browser singleton. */
  client?: SupabaseClient;
}

export function AuthProvider({ children, client: injectedClient }: AuthProviderProps) {
  const [session, setSession] = useState<Session | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  // Resolve the Supabase client LAZILY (browser-only). The static export
  // prerenders this client component at build time where no NEXT_PUBLIC_* env
  // exists; constructing the client at render would throw. Tests pass a client;
  // otherwise it's built the first time it's actually needed (in an effect or a
  // sign-in callback — both browser-only).
  const clientRef = useRef<SupabaseClient | null>(injectedClient ?? null);
  const getClient = useCallback((): SupabaseClient => {
    if (!clientRef.current) clientRef.current = getSupabaseClient();
    return clientRef.current;
  }, []);

  const signOut = useCallback(async () => {
    const res = await getClient().auth.signOut();
    if (res.error) throw res.error;
  }, [getClient]);

  const signIn = useCallback(
    (email: string, password: string) => libSignIn(email, password, getClient()),
    [getClient],
  );
  const signUp = useCallback(
    (email: string, password: string, fullName?: string) =>
      libSignUp(email, password, fullName, getClient()),
    [getClient],
  );

  // Restore the persisted session, then track every auth change.
  useEffect(() => {
    let active = true;
    const client = getClient();

    client.auth.getSession().then(({ data }) => {
      if (!active) return;
      setSession(data.session ?? null);
      setStatus(data.session ? "signed_in" : "signed_out");
    });

    const { data } = client.auth.onAuthStateChange((_event, next) => {
      setSession(next ?? null);
      setStatus(next ? "signed_in" : "signed_out");
    });

    return () => {
      active = false;
      data.subscription.unsubscribe();
    };
  }, [getClient]);

  // Mirror the token + signOut into the module store for non-React consumers.
  const accessToken = session?.access_token ?? null;
  useEffect(() => {
    useAuthStore.getState().setToken(accessToken);
  }, [accessToken]);
  useEffect(() => {
    useAuthStore.getState().setSignOut(signOut);
  }, [signOut]);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      user: session?.user ?? null,
      accessToken,
      status,
      signIn,
      signUp,
      signOut,
    }),
    [session, accessToken, status, signIn, signUp, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** Read the auth context; throws if used outside an AuthProvider. */
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}
