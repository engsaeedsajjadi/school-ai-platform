/**
 * Loads one screen's data and keeps the last good copy, so a screen still shows something on a
 * train without signal. The copy is shown as saved (with its age), never as fresh, and it is
 * cleared when the person signs out (storage.clearUserData).
 */
import { ApiError, NetworkError, type KeyValueStore } from "@school/api-client";
import { useCallback, useEffect, useRef, useState } from "react";

export type Loaded<T> =
  | { status: "loading" }
  | { status: "ready"; data: T; savedAt: number | null; refreshing: boolean }
  | { status: "error"; error: Error };

type Saved<T> = { at: number; data: T };

export async function loadWithCache<T>(
  store: KeyValueStore,
  key: string | null,
  loader: () => Promise<T>,
  now: () => number = Date.now,
): Promise<{ data: T; savedAt: number | null }> {
  try {
    const data = await loader();
    if (key) await store.setItem(key, JSON.stringify({ at: now(), data } satisfies Saved<T>));
    return { data, savedAt: null };
  } catch (e) {
    // Only a lost connection falls back to the saved copy: a refusal (401/403/404) must not.
    const offline = e instanceof NetworkError || (e instanceof ApiError && e.status >= 500);
    if (offline && key) {
      const raw = await store.getItem(key);
      if (raw) {
        const saved = JSON.parse(raw) as Saved<T>;
        return { data: saved.data, savedAt: saved.at };
      }
    }
    throw e;
  }
}

type Held<T> = { key: string } & Loaded<T>;

/**
 * State is tagged with the key it was loaded for, so a screen that switches key (another child,
 * another page) shows "loading" at once instead of the previous key's data.
 */
export function useResource<T>(store: KeyValueStore, key: string | null, loader: () => Promise<T>, deps: unknown[]) {
  const tag = `${key ?? ""}|${JSON.stringify(deps)}`;
  const [held, setHeld] = useState<Held<T>>({ key: "", status: "loading" });
  const loaderRef = useRef(loader);
  useEffect(() => {
    loaderRef.current = loader;
  });
  const seq = useRef(0);

  const run = useCallback(
    (mine: number) =>
      loadWithCache(store, key, () => loaderRef.current()).then(
        (r) => {
          if (mine === seq.current) setHeld({ key: tag, status: "ready", data: r.data, savedAt: r.savedAt, refreshing: false });
        },
        (e: unknown) => {
          if (mine === seq.current) setHeld({ key: tag, status: "error", error: e as Error });
        },
      ),
    [store, key, tag],
  );

  useEffect(() => {
    void run(++seq.current);
  }, [run]);

  const reload = useCallback(async () => {
    const mine = ++seq.current;
    setHeld((h) => (h.key === tag && h.status === "ready" ? { ...h, refreshing: true } : { key: tag, status: "loading" }));
    await run(mine);
  }, [run, tag]);

  const state: Loaded<T> = held.key === tag ? stripKey(held) : { status: "loading" };
  return { state, reload };
}

function stripKey<T>(h: Held<T>): Loaded<T> {
  if (h.status === "ready") return { status: "ready", data: h.data, savedAt: h.savedAt, refreshing: h.refreshing };
  if (h.status === "error") return { status: "error", error: h.error };
  return { status: "loading" };
}
