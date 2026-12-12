/**
 * The signed-in person, their session and the organisation they are working in.
 *
 * The refresh token never leaves the keystore except to /auth/native/refresh; the access token
 * lives only in memory (ADR-0023). On start the app resumes from the keystore, then reads /auth/me.
 */
import { ApiError, must, Session, type LoginResult, type MfaChallenge, type User } from "@school/api-client";
import * as Application from "expo-application";
import Constants from "expo-constants";
import * as Device from "expo-device";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Platform } from "react-native";

import { normalizeServer } from "./config";
import { clearUserData, defaultPrefs, loadPrefs, savePrefs, secureStore, type Prefs } from "./storage";

export type Membership = User["memberships"][number];

export type AuthState =
  | { status: "starting" }
  | { status: "signed_out"; reason: "none" | "expired" | "logout" }
  | { status: "signed_in"; session: Session; server: string; user: User; membership: Membership | null };

type Auth = {
  state: AuthState;
  prefs: Prefs;
  setPrefs: (p: Partial<Prefs>) => Promise<void>;
  signIn: (server: string, email: string, password: string) => Promise<LoginResult["kind"]>;
  verifyMfa: (code: string) => Promise<void>;
  signOut: () => Promise<void>;
  selectTenant: (tenantId: string) => Promise<void>;
  reloadUser: () => Promise<void>;
};

const AuthContext = createContext<Auth | null>(null);

export const appVersion = (): string => Application.nativeApplicationVersion ?? Constants.expoConfig?.version ?? "0.0.0";

function userAgent(): string {
  const model = Device.modelName ?? Platform.OS;
  return `SchoolAI-Mobile/${appVersion()} (${Platform.OS} ${String(Platform.Version)}; ${model})`;
}

/** The membership to work in: the saved one if it still exists, else the first. */
export function pickMembership(user: User, saved: string | null): Membership | null {
  return user.memberships.find((m) => m.tenant_id === saved) ?? user.memberships[0] ?? null;
}

export function makeSession(server: string, onSignedOut: (reason: "refused" | "logout") => void): Session {
  return new Session({ baseUrl: server, store: secureStore(server), timeoutMs: 20_000, userAgent: userAgent(), onSignedOut });
}

export function AuthProvider({ children, bakedServer }: { children: ReactNode; bakedServer: string | null }) {
  const [state, setState] = useState<AuthState>({ status: "starting" });
  const [prefs, setPrefsState] = useState<Prefs>(defaultPrefs);
  const prefsRef = useRef(prefs);
  const pending = useRef<{ session: Session; server: string; challenge: MfaChallenge } | null>(null);

  const setPrefs = useCallback(async (p: Partial<Prefs>) => {
    const next = { ...prefsRef.current, ...p };
    prefsRef.current = next;
    setPrefsState(next);
    await savePrefs(next);
  }, []);

  const signedOut = useCallback((reason: "refused" | "logout") => {
    void clearUserData();
    setState({ status: "signed_out", reason: reason === "refused" ? "expired" : "logout" });
  }, []);

  const enter = useCallback(async (session: Session, server: string, user: User) => {
    const membership = pickMembership(user, prefsRef.current.tenantId);
    await setPrefs({ server, tenantId: membership?.tenant_id ?? null, lang: user.locale === "en" ? "en" : "fa" });
    setState({ status: "signed_in", session, server, user, membership });
  }, [setPrefs]);

  useEffect(() => {
    void (async () => {
      const p = await loadPrefs();
      prefsRef.current = p;
      setPrefsState(p);
      const server = p.server ?? bakedServer;
      if (!server) return setState({ status: "signed_out", reason: "none" });
      const session = makeSession(server, signedOut);
      try {
        if (!(await session.resume())) return setState({ status: "signed_out", reason: "none" });
        const user = await must(session.api.GET("/api/v1/auth/me"));
        await enter(session, server, user);
      } catch {
        // Offline at start: the refresh token is still in the keystore, so try again from the
        // sign-in screen rather than wiping anything.
        setState({ status: "signed_out", reason: "none" });
      }
    })();
  }, [bakedServer, enter, signedOut]);

  const signIn = useCallback(
    async (serverInput: string, email: string, password: string) => {
      const server = normalizeServer(serverInput, __DEV__);
      const session = makeSession(server, signedOut);
      const result = await session.login(email.trim(), password);
      if (result.kind === "mfa") {
        pending.current = { session, server, challenge: result.challenge };
        return "mfa" as const;
      }
      await enter(session, server, result.user);
      return "signed_in" as const;
    },
    [enter, signedOut],
  );

  const verifyMfa = useCallback(
    async (code: string) => {
      const p = pending.current;
      if (!p) throw new ApiError(400, "no_challenge", "Start again");
      const user = await p.session.verifyMfa(p.challenge, code.replace(/\s+/g, ""));
      pending.current = null;
      await enter(p.session, p.server, user);
    },
    [enter],
  );

  const signOut = useCallback(async () => {
    if (state.status === "signed_in") await state.session.logout();
    else signedOut("logout");
  }, [state, signedOut]);

  const selectTenant = useCallback(
    async (tenantId: string) => {
      if (state.status !== "signed_in") return;
      const membership = state.user.memberships.find((m) => m.tenant_id === tenantId) ?? null;
      await setPrefs({ tenantId });
      setState({ ...state, membership });
    },
    [state, setPrefs],
  );

  const reloadUser = useCallback(async () => {
    if (state.status !== "signed_in") return;
    const user = await must(state.session.api.GET("/api/v1/auth/me"));
    setState({ ...state, user, membership: pickMembership(user, prefsRef.current.tenantId) });
  }, [state]);

  const value = useMemo(
    () => ({ state, prefs, setPrefs, signIn, verifyMfa, signOut, selectTenant, reloadUser }),
    [state, prefs, setPrefs, signIn, verifyMfa, signOut, selectTenant, reloadUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Auth {
  const a = useContext(AuthContext);
  if (!a) throw new Error("useAuth outside AuthProvider");
  return a;
}

/** For screens inside the signed-in area: the session and the organisation in use. */
export function useSignedIn() {
  const { state } = useAuth();
  if (state.status !== "signed_in") throw new Error("useSignedIn while signed out");
  const tenantId = state.membership?.tenant_id ?? "";
  return { ...state, tenantId, role: state.membership?.role ?? null };
}
