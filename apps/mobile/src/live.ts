/** Topic of the API's data messages; every other topic (and every peer) is ignored. Same contract as apps/web/lib/live.ts. */
export const SIGNAL_TOPIC = "school.v1";
export type SignalKind = "session" | "participants" | "chat" | "polls" | "hands" | "whiteboard" | "rooms" | "recording";
const KINDS = new Set<string>(["session", "participants", "chat", "polls", "hands", "whiteboard", "rooms", "recording"]);

/** Only {t, s} with a known kind for this session counts, so a peer can at most make the app re-read state it may read anyway. */
export function parseSignal(payload: Uint8Array, sessionId: string): SignalKind | null {
  try {
    const v = JSON.parse(new TextDecoder().decode(payload)) as { t?: unknown; s?: unknown };
    if (typeof v.t !== "string" || v.s !== sessionId || !KINDS.has(v.t)) return null;
    return v.t as SignalKind;
  } catch {
    return null;
  }
}

const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-";

/** A random id for idempotent chat posts (the API accepts 8-64 of [A-Za-z0-9_-]). */
export function clientMsgId(random: (n: number) => Uint8Array): string {
  return Array.from(random(16), (b) => ALPHABET[b % 64]).join("");
}

/** Wait before the next rejoin: 1s, 2s, 4s … capped at 30s. */
export function rejoinDelay(attempt: number): number {
  return Math.min(30_000, 1000 * 2 ** Math.max(0, attempt));
}
