"use client";

import { useState, type FormEvent } from "react";

import { api, ApiError, type TotpSetup, type User } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

import { normalizeCode, validateCode } from "./LoginForm";
import { Alert, Badge, Button, Card, Field } from "./ui";

/** Group the base32 secret in fours so it can be typed by hand without mistakes. */
export function groupSecret(secret: string): string {
  return secret.replace(/(.{4})(?=.)/g, "$1 ");
}

type Step = { kind: "idle" } | { kind: "setup"; setup: TotpSetup } | { kind: "disable" };

export function MfaCard({ user, onUserChange }: { user: User; onUserChange: (u: User) => void }) {
  const [step, setStep] = useState<Step>({ kind: "idle" });
  const [code, setCode] = useState("");
  const [codeError, setCodeError] = useState<string | undefined>();
  const [password, setPassword] = useState("");
  const [passwordError, setPasswordError] = useState<string | undefined>();
  const [message, setMessage] = useState<{ tone: "danger" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  function fail(err: unknown) {
    setMessage({ tone: "danger", text: messageFor(err instanceof ApiError ? err.code : "internal_error") });
  }

  async function start() {
    setBusy(true);
    setMessage(null);
    try {
      setStep({ kind: "setup", setup: await api.totpSetup() });
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  async function confirm(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validateCode(code);
    const pv = password ? undefined : tr("رمز عبور فعلی را وارد کنید.", "Enter your current password.");
    setCodeError(v);
    setPasswordError(pv);
    if (v || pv) return;
    setBusy(true);
    setMessage(null);
    try {
      const updated =
        step.kind === "disable"
          ? await api.totpDisable(normalizeCode(code), password)
          : await api.totpEnable(normalizeCode(code), password);
      onUserChange(updated);
      setMessage({
        tone: "success",
        text: updated.mfa_enabled ? tr("ورود دومرحله‌ای فعال شد.", "Two-step sign-in is on.") : tr("ورود دومرحله‌ای غیرفعال شد.", "Two-step sign-in is off."),
      });
      setStep({ kind: "idle" });
    } catch (err) {
      fail(err);
    } finally {
      setCode("");
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <Card
      title={tr("ورود دومرحله‌ای", "Two-step sign-in")}
      actions={<Badge tone={user.mfa_enabled ? "success" : "neutral"}>{user.mfa_enabled ? tr("فعال", "On") : tr("غیرفعال", "Off")}</Badge>}
    >
      <div className="flex flex-col gap-4 text-sm">
        {message ? <Alert tone={message.tone}>{message.text}</Alert> : null}
        {step.kind === "idle" && !user.mfa_enabled ? (
          <>
            <p className="text-text-muted">
              {tr(
                "با فعال‌کردن این گزینه، هنگام ورود علاوه بر رمز عبور، کدی از برنامه احراز هویت گوشی هم لازم است. برای مدیران سازمان و مدرسه توصیه می‌شود و ممکن است اجباری باشد.",
                "With this on, signing in needs a code from an authenticator app on your phone as well as your password. Recommended for organization and school admins, and may be required.",
              )}
            </p>
            <div>
              <Button onClick={start} busy={busy}>
                {tr("فعال‌سازی", "Turn on")}
              </Button>
            </div>
          </>
        ) : null}
        {step.kind === "idle" && user.mfa_enabled ? (
          <div>
            <Button variant="ghost" onClick={() => setStep({ kind: "disable" })}>
              {tr("غیرفعال‌سازی", "Turn off")}
            </Button>
          </div>
        ) : null}
        {step.kind !== "idle" ? (
          <form
            onSubmit={confirm}
            noValidate
            className="flex flex-col gap-4"
            aria-label={step.kind === "setup" ? tr("تأیید فعال‌سازی", "Confirm turning on") : tr("تأیید غیرفعال‌سازی", "Confirm turning off")}
          >
            {step.kind === "setup" ? (
              <ol className="flex list-decimal flex-col gap-2 ps-5 text-text-muted">
                <li>
                  {tr("در برنامه احراز هویت، «افزودن حساب با کلید» را بزنید و این کلید را وارد کنید:", "In your authenticator app, choose \"Add account with a key\" and enter this key:")}
                  <code dir="ltr" className="mt-1 block rounded bg-surface-muted px-2 py-1 font-mono text-text select-all">
                    {groupSecret(step.setup.secret)}
                  </code>
                  <a dir="ltr" href={step.setup.otpauth_uri} className="mt-1 inline-block text-accent underline">
                    {tr("باز کردن در برنامه (روی گوشی)", "Open in the app (on your phone)")}
                  </a>
                </li>
                <li>{tr("رمز عبور فعلی و کد ۶ رقمی‌ای که برنامه نشان می‌دهد را وارد کنید.", "Enter your current password and the 6-digit code the app shows.")}</li>
              </ol>
            ) : (
              <p className="text-text-muted">
                {tr("برای غیرفعال‌سازی، رمز عبور و کد فعلی برنامه احراز هویت را وارد کنید.", "To turn it off, enter your password and the current code from your authenticator app.")}
              </p>
            )}
            <Field
              id="mfa-password"
              label={tr("رمز عبور فعلی", "Current password")}
              type="password"
              autoComplete="current-password"
              dir="ltr"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={passwordError}
            />
            <Field
              id="mfa-code"
              label={tr("کد تأیید", "Verification code")}
              inputMode="numeric"
              autoComplete="one-time-code"
              dir="ltr"
              maxLength={8}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              error={codeError}
            />
            <div className="flex gap-2">
              <Button type="submit" busy={busy}>
                {tr("تأیید", "Confirm")}
              </Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setStep({ kind: "idle" });
                  setCode("");
                  setPassword("");
                  setCodeError(undefined);
                  setPasswordError(undefined);
                }}
              >
                {tr("انصراف", "Cancel")}
              </Button>
            </div>
          </form>
        ) : null}
      </div>
    </Card>
  );
}
