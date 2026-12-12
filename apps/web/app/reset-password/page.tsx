"use client";

import { useSyncExternalStore } from "react";

import { AuthFrame, ResetPasswordForm } from "@/components/PasswordReset";
import { tr } from "@/lib/i18n";

// The token is the URL fragment (#token=...), which browsers never send to a server or put in a
// Referer. It is read once, then dropped from the address bar and history.
let captured: string | null | undefined;
function tokenFromFragment(): string | null {
  if (captured === undefined) {
    const raw = new URLSearchParams(window.location.hash.slice(1)).get("token");
    captured = raw || null;
    if (window.location.hash) window.history.replaceState(null, "", window.location.pathname);
  }
  return captured;
}
const noSubscribe = () => () => {};

/** Public: set a new password with an e-mailed one-time link (REM-014). */
export default function ResetPasswordPage() {
  const token = useSyncExternalStore(noSubscribe, tokenFromFragment, () => undefined);
  return (
    <AuthFrame title={tr("تعیین رمز تازه", "Choose a new password")} intro={tr("رمز تازه‌ای انتخاب کنید که پیش‌تر در این سامانه به کار نبرده‌اید.", "Choose a password you have not used here before.")}>
      {token === undefined ? null : <ResetPasswordForm token={token} />}
    </AuthFrame>
  );
}
