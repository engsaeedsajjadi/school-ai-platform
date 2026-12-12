/**
 * Where things are kept on the phone.
 *
 * - The refresh token goes to the OS keystore (iOS Keychain / Android Keystore) and is readable
 *   only while the device is unlocked, never synced to another device or a backup.
 * - Everything else (preferences, cached lists, the exam answer queue) goes to AsyncStorage,
 *   which is private to the app; none of it lets anyone sign in.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import type { KeyValueStore, SecretStore } from "@school/api-client";
import * as SecureStore from "expo-secure-store";

const SECURE_OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

/** Keystore entries allow only [A-Za-z0-9._-]; one entry per server so two schools never mix. */
export function secretKey(server: string): string {
  return `refresh.${server.replace(/^https?:\/\//, "").replace(/[^A-Za-z0-9._-]/g, "_")}`.slice(0, 200);
}

export function secureStore(server: string): SecretStore {
  const key = secretKey(server);
  return {
    get: () => SecureStore.getItemAsync(key, SECURE_OPTIONS),
    set: async (value) => {
      if (value === null) await SecureStore.deleteItemAsync(key, SECURE_OPTIONS);
      else await SecureStore.setItemAsync(key, value, SECURE_OPTIONS);
    },
  };
}

export const kv: KeyValueStore = AsyncStorage;

export type Prefs = {
  server: string | null;
  tenantId: string | null;
  theme: "system" | "light" | "dark";
  lang: "fa" | "en";
};

const PREFS = "prefs.v1";
export const defaultPrefs: Prefs = { server: null, tenantId: null, theme: "system", lang: "fa" };

export async function loadPrefs(): Promise<Prefs> {
  try {
    const raw = await AsyncStorage.getItem(PREFS);
    return raw ? { ...defaultPrefs, ...(JSON.parse(raw) as Partial<Prefs>) } : defaultPrefs;
  } catch {
    return defaultPrefs;
  }
}

export async function savePrefs(p: Prefs): Promise<void> {
  await AsyncStorage.setItem(PREFS, JSON.stringify(p));
}

/** Cached screens and queued answers belong to one person: wiped when they sign out. */
export async function clearUserData(): Promise<void> {
  const keys = await AsyncStorage.getAllKeys();
  const mine = keys.filter((k) => k.startsWith("cache:") || k.startsWith("exam-attempt:") || k.startsWith("outbox:"));
  if (mine.length) await AsyncStorage.multiRemove(mine);
}
