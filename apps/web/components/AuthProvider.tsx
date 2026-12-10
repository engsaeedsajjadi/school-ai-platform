"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { login as apiLogin, logout as apiLogout, onSessionExpired, refreshSession, type User } from "@/lib/api";

type AuthState =
  | { status: "loading"; user: null }
  | { status: "anonymous"; user: null }
  | { status: "authenticated"; user: User };

type AuthContextValue = AuthState & {
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading", user: null });

  useEffect(() => {
    let cancelled = false;
    // Restore the session from the HttpOnly refresh cookie, if there is one.
    refreshSession()
      .catch(() => null)
      .then((data) => {
        if (cancelled) return;
        setState(data ? { status: "authenticated", user: data.user } : { status: "anonymous", user: null });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // A session revoked or expired while the app is open sends the user back to login.
  useEffect(() => onSessionExpired(() => setState({ status: "anonymous", user: null })), []);

  const signIn = useCallback(async (email: string, password: string) => {
    const data = await apiLogin(email, password);
    setState({ status: "authenticated", user: data.user });
  }, []);

  const signOut = useCallback(async () => {
    try {
      await apiLogout();
    } finally {
      setState({ status: "anonymous", user: null });
    }
  }, []);

  const value = useMemo(() => ({ ...state, signIn, signOut }), [state, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
