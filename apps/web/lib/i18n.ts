/**
 * Interface language and theme (ADR-0013, D-13, D-14).
 *
 * Two locales, so strings live next to their use as `tr("فارسی", "English")` pairs and label
 * maps as `localized(fa, en)`; both read the active locale at render time. The provider
 * re-mounts the page when the locale changes, so every string is read again.
 */

export type Locale = "fa" | "en";
export type Theme = "system" | "light" | "dark";
export type Prefs = { locale: Locale; theme: Theme };

export const DEFAULT_PREFS: Prefs = { locale: "fa", theme: "system" };
export const PREFS_KEY = "school.prefs";

let active: Locale = "fa";

export function activeLocale(): Locale {
  return active;
}

export function setActiveLocale(locale: Locale): void {
  active = locale;
}

export function tr(fa: string, en: string): string {
  return active === "en" ? en : fa;
}

/** A label map that answers in the active locale; the English map must have every key. */
export function localized<K extends string, V = string>(fa: Record<K, V>, en: Record<K, V>): Record<string, V> {
  return new Proxy(fa as Record<string, V>, {
    get(target, key, receiver) {
      const source = active === "en" ? en : target;
      return Reflect.get(source, key, receiver === target ? source : receiver);
    },
    ownKeys: () => Reflect.ownKeys(active === "en" ? en : fa),
    getOwnPropertyDescriptor: (_t, key) => Reflect.getOwnPropertyDescriptor(active === "en" ? en : fa, key),
    has: (_t, key) => key in (active === "en" ? en : fa),
  });
}

export function isLocale(v: unknown): v is Locale {
  return v === "fa" || v === "en";
}

export function isTheme(v: unknown): v is Theme {
  return v === "system" || v === "light" || v === "dark";
}

export function readStoredPrefs(): Prefs {
  try {
    const raw = JSON.parse(window.localStorage.getItem(PREFS_KEY) ?? "{}") as Partial<Prefs>;
    return {
      locale: isLocale(raw.locale) ? raw.locale : DEFAULT_PREFS.locale,
      theme: isTheme(raw.theme) ? raw.theme : DEFAULT_PREFS.theme,
    };
  } catch {
    return DEFAULT_PREFS;
  }
}

/** Apply to <html> (language, direction, theme) and remember on this device. */
export function applyPrefs(prefs: Prefs): void {
  const root = document.documentElement;
  root.lang = prefs.locale;
  root.dir = prefs.locale === "fa" ? "rtl" : "ltr";
  if (prefs.theme === "system") delete root.dataset.theme;
  else root.dataset.theme = prefs.theme;
  try {
    window.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
  } catch {
    // Private mode or storage disabled: the choice still applies to this page.
  }
}

/**
 * Runs before the first paint (inline in <head>) so a stored dark theme or LTR layout does not
 * flash. Kept tiny and free of user input.
 */
export const bootScript = `(function(){try{var p=JSON.parse(localStorage.getItem(${JSON.stringify(PREFS_KEY)})||"{}");var r=document.documentElement;if(p.locale==="en"){r.lang="en";r.dir="ltr"}if(p.theme==="light"||p.theme==="dark")r.dataset.theme=p.theme}catch(e){}})();`;

// --- Store: one source of truth for the page, read with useSyncExternalStore -----------------

let current: Prefs | null = null;
const listeners = new Set<() => void>();

export function subscribePrefs(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getPrefs(): Prefs {
  if (current === null) {
    current = readStoredPrefs();
    setActiveLocale(current.locale);
  }
  return current;
}

/** The server renders Persian with the system theme; the client then applies the stored choice. */
export function getServerPrefs(): Prefs {
  return DEFAULT_PREFS;
}

export function setPrefs(next: Prefs): void {
  const prev = getPrefs();
  if (prev.locale === next.locale && prev.theme === next.theme) return;
  current = next;
  setActiveLocale(next.locale);
  applyPrefs(next);
  for (const l of listeners) l();
}
