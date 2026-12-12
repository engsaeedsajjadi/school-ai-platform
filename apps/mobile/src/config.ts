/**
 * The school's server address. Each school runs its own copy, so the user types it once
 * (or the build bakes it in through EXPO_PUBLIC_API_URL). Only https is accepted, except for
 * a development build talking to a server on this machine or the Android emulator's host.
 */
import { toLatinDigits } from "./i18n";

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "10.0.2.2", "[::1]"]);

export class ServerAddressError extends Error {
  constructor(readonly reason: "invalid" | "insecure") {
    super(reason);
  }
}

export function normalizeServer(input: string, dev = false): string {
  let text = toLatinDigits(input.trim());
  if (!text) throw new ServerAddressError("invalid");
  if (!/^[a-z]+:\/\//i.test(text)) text = `https://${text}`;
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    throw new ServerAddressError("invalid");
  }
  if (url.username || url.password || url.search || url.hash) throw new ServerAddressError("invalid");
  if (url.protocol === "http:") {
    if (!(dev && LOCAL_HOSTS.has(url.hostname))) throw new ServerAddressError("insecure");
  } else if (url.protocol !== "https:") {
    throw new ServerAddressError("invalid");
  }
  const path = url.pathname.replace(/\/+$/, "").replace(/\/api\/v1$/, "");
  return `${url.protocol}//${url.host}${path}`;
}
