"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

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

type AuthState =
  | { status: "loading"; user: null }
  | { status: "anonymous"; user: null }
  | { status: "authenticated"; user: User };

type AuthContextValue = AuthState & {
  /** Returns the MFA challenge when the account needs a second step, otherwise null. */
  signIn: (email: string, password: string) => Promise<MfaChallenge | null>;
  completeMfa: (challenge: MfaChallenge, code: string) => Promise<void>;
  /** Replace the cached user after an action that changed it (for example MFA enrolment). */
  updateUser: (user: User) => void;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({
    status: "loading",
    user: null,
  });

  useEffect(() => {
    let cancelled = false;
    // Restore the session from the HttpOnly refresh cookie, if there is one.
    refreshSession()
      .catch(() => null)
      .then((data) => {
        if (cancelled) return;
        setState(
          data
            ? { status: "authenticated", user: data.user }
            : { status: "anonymous", user: null },
        );
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // A session revoked or expired while the app is open sends the user back to login.
  useEffect(
    () => onSessionExpired(() => setState({ status: "anonymous", user: null })),
    [],
  );

  const signIn = useCallback(async (email: string, password: string) => {
    const data = await apiLogin(email, password);
    if (isMfaChallenge(data)) return data;
    setState({ status: "authenticated", user: data.user });
    return null;
  }, []);

  const completeMfa = useCallback(
    async (challenge: MfaChallenge, code: string) => {
      const data = await verifyMfa(challenge.mfa_token, code);
      setState({ status: "authenticated", user: data.user });
    },
    [],
  );

  const updateUser = useCallback(
    (user: User) => setState({ status: "authenticated", user }),
    [],
  );

  const signOut = useCallback(async () => {
    try {
      await apiLogout();
    } finally {
      setState({ status: "anonymous", user: null });
    }
  }, []);

  const value = useMemo(
    () => ({ ...state, signIn, completeMfa, updateUser, signOut }),
    [state, signIn, completeMfa, updateUser, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
