import NetInfo from "@react-native-community/netinfo";
import { useEffect, useState } from "react";

/** True while the phone reports a usable connection (unknown counts as online). */
export function useOnline(): boolean {
  const [online, setOnline] = useState(true);
  useEffect(
    () =>
      NetInfo.addEventListener((s) => {
        setOnline(s.isConnected !== false && s.isInternetReachable !== false);
      }),
    [],
  );
  return online;
}

/** Calls `fn` each time the connection comes back. */
export function onReconnect(fn: () => void): () => void {
  let wasOnline = true;
  return NetInfo.addEventListener((s) => {
    const now = s.isConnected !== false && s.isInternetReachable !== false;
    if (now && !wasOnline) fn();
    wasOnline = now;
  });
}
