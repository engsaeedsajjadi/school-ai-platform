"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import {
  isMfaChallenge,
  login as apiLogin,
  logout as apiLogout,
  onSessionExpired,
  refreshSession,
  verifyMfa,
  type MfaChallenge,
  type User,
} from "@/lib/api";
import { wipeOfflineData } from "@/lib/offline/store";

type AuthState =
  | { status: "loading"; user: null }
  | { status: "anonymous"; user: null }
  // The refresh endpoint failed for a transient reason: the session may still be valid.
  | { status: "unavailable"; user: null }
  | { status: "authenticated"; user: User };

type AuthContextValue = AuthState & {
  /** Returns the MFA challenge when the account needs a second step, otherwise null. */
  signIn: (email: string, password: string) => Promise<MfaChallenge | null>;
  completeMfa: (challenge: MfaChallenge, code: string) => Promise<void>;
  /** Replace the cached user after an action that changed it (for example MFA enrolment). */
  updateUser: (user: User) => void;
  signOut: () => Promise<void>;
  /** Try again to restore the session after a transient failure. */
  retry: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading", user: null });

  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    // Restore the session from the HttpOnly refresh cookie, if there is one. Only a refused
    // cookie (null) means anonymous; a server or network error keeps the session possible.
    refreshSession().then(
      (data) => {
        if (cancelled) return;
        setState(data ? { status: "authenticated", user: data.user } : { status: "anonymous", user: null });
      },
      () => {
        if (!cancelled) setState({ status: "unavailable", user: null });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setState({ status: "loading", user: null });
    setAttempt((n) => n + 1);
  }, []);

  // A session revoked or expired while the app is open sends the user back to login.
  useEffect(() => onSessionExpired(() => setState({ status: "anonymous", user: null })), []);

  const signIn = useCallback(async (email: string, password: string) => {
    const data = await apiLogin(email, password);
    if (isMfaChallenge(data)) return data;
    setState({ status: "authenticated", user: data.user });
    return null;
  }, []);

  const completeMfa = useCallback(async (challenge: MfaChallenge, code: string) => {
    const data = await verifyMfa(challenge.mfa_token, code);
    setState({ status: "authenticated", user: data.user });
  }, []);

  const updateUser = useCallback((user: User) => setState({ status: "authenticated", user }), []);

  const signOut = useCallback(async () => {
    try {
      await apiLogout();
    } finally {
      // Signing out removes this device's offline copy (data, key and kept files).
      await wipeOfflineData().catch(() => undefined);
      setState({ status: "anonymous", user: null });
    }
  }, []);

  const value = useMemo(
    () => ({ ...state, signIn, completeMfa, updateUser, signOut, retry }),
    [state, signIn, completeMfa, updateUser, signOut, retry],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
