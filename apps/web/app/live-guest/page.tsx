"use client";

import { useSyncExternalStore } from "react";

import { GuestRoom } from "@/components/live/GuestRoom";

// The invite token is the URL fragment (#...), which browsers never send to a server. It is read
// once, then dropped from the address bar and history so it does not linger on screen.
let captured: string | null | undefined;
function inviteFromFragment(): string | null {
  if (captured === undefined) {
    const raw = window.location.hash.slice(1);
    captured = raw ? decodeURIComponent(raw) : null;
    if (raw) window.history.replaceState(null, "", window.location.pathname);
  }
  return captured;
}
const noSubscribe = () => () => {};

/** Public guest entry for a live class (REM-008); no sign-in. */
export default function LiveGuestPage() {
  const invite = useSyncExternalStore(noSubscribe, inviteFromFragment, () => undefined);
  if (invite === undefined) return null;
  return <GuestRoom inviteToken={invite} />;
}
