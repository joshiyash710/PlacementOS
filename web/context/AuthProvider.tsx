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
  signUp: (email: string, password: string) => Promise<AuthData>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: ReactNode;
  /** Injectable for tests; defaults to the browser singleton. */
  client?: SupabaseClient;
}

export function AuthProvider({ children, client = getSupabaseClient() }: AuthProviderProps) {
  const [session, setSession] = useState<Session | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  const signOut = useCallback(async () => {
    const res = await client.auth.signOut();
    if (res.error) throw res.error;
  }, [client]);

  const signIn = useCallback(
    (email: string, password: string) => libSignIn(email, password, client),
    [client],
  );
  const signUp = useCallback(
    (email: string, password: string) => libSignUp(email, password, client),
    [client],
  );

  // Restore the persisted session, then track every auth change.
  useEffect(() => {
    let active = true;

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
  }, [client]);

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
