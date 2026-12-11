"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore, type ReactNode } from "react";

import { api } from "@/lib/api";
import { getPrefs, getServerPrefs, setPrefs, subscribePrefs, type Prefs } from "@/lib/i18n";

import { useAuth } from "./AuthProvider";

type PreferencesValue = Prefs & { choose: (next: Partial<Prefs>) => void };

const PreferencesContext = createContext<PreferencesValue | null>(null);

/**
 * Language and theme. A signed-in account's choice wins over the device's, and a change made
 * while signed in is saved to the account so other devices follow it.
 */
export function PreferencesProvider({ children }: { children: ReactNode }) {
  const prefs = useSyncExternalStore(subscribePrefs, getPrefs, getServerPrefs);
  const { status, user, updateUser } = useAuth();
  const accountLocale = status === "authenticated" ? user.locale : null;
  const accountTheme = status === "authenticated" ? user.theme : null;

  useEffect(() => {
    if (accountLocale && accountTheme) setPrefs({ locale: accountLocale, theme: accountTheme });
  }, [accountLocale, accountTheme]);

  const choose = useCallback(
    (next: Partial<Prefs>) => {
      setPrefs({ ...getPrefs(), ...next });
      // The API refuses everything but the password change while a temporary password is in use.
      if (status !== "authenticated" || user.must_change_password) return;
      api.updateMe(next).then(updateUser, () => {
        // Not saved to the account (offline, for example): it still applies on this device.
      });
    },
    [status, user, updateUser],
  );

  const value = useMemo(() => ({ ...prefs, choose }), [prefs, choose]);
  return (
    <PreferencesContext.Provider value={value}>
      {/* Re-mount on a language change so every string is read again in the new language. */}
      <div key={prefs.locale} className="contents">
        {children}
      </div>
    </PreferencesContext.Provider>
  );
}

export function usePreferences(): PreferencesValue {
  const ctx = useContext(PreferencesContext);
  if (!ctx) throw new Error("usePreferences outside PreferencesProvider");
  return ctx;
}
