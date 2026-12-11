"use client";

import { useState, type FormEvent } from "react";

import { ApiError, type MfaChallenge } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Field } from "./ui";

type Errors = { email?: string; password?: string; code?: string; form?: string; correlationId?: string | null };

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
const ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩";

export function validateLogin(email: string, password: string): Errors {
  const errors: Errors = {};
  if (!email.trim()) errors.email = tr("ایمیل را وارد کنید.", "Enter your email.");
  else if (!EMAIL_RE.test(email.trim())) errors.email = tr("قالب ایمیل درست نیست.", "The email format is not valid.");
  if (!password) errors.password = tr("رمز عبور را وارد کنید.", "Enter your password.");
  return errors;
}

/** Authenticator codes are often typed with a Persian keyboard; the API wants ASCII digits. */
export function normalizeCode(raw: string): string {
  return raw
    .replace(/[۰-۹]/g, (d) => String(PERSIAN_DIGITS.indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String(ARABIC_DIGITS.indexOf(d)))
    .replace(/\s+/g, "");
}

export function validateCode(raw: string): string | undefined {
  return /^[0-9]{6}$/.test(normalizeCode(raw)) ? undefined : tr("کد ۶ رقمی برنامه احراز هویت را وارد کنید.", "Enter the 6-digit code from your authenticator app.");
}

function errorState(err: unknown): Errors {
  const code = err instanceof ApiError ? err.code : "internal_error";
  return { form: messageFor(code), correlationId: err instanceof ApiError ? err.correlationId : null };
}

function FormAlert({ errors }: { errors: Errors }) {
  if (!errors.form) return null;
  return (
    <Alert>
      {errors.form}
      {errors.correlationId ? (
        <span className="mt-1 block text-xs opacity-80" dir="ltr">
          ref: {errors.correlationId}
        </span>
      ) : null}
    </Alert>
  );
}

export function LoginForm({
  onSubmit,
  onVerifyCode,
}: {
  onSubmit: (email: string, password: string) => Promise<MfaChallenge | null>;
  onVerifyCode: (challenge: MfaChallenge, code: string) => Promise<void>;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);

  async function handlePassword(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validateLogin(email, password);
    setErrors(v);
    if (v.email || v.password) return;
    setBusy(true);
    try {
      const next = await onSubmit(email.trim(), password);
      setPassword("");
      if (next) setChallenge(next);
    } catch (err) {
      setErrors(errorState(err));
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  async function handleCode(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!challenge) return;
    const codeError = validateCode(code);
    setErrors({ code: codeError });
    if (codeError) return;
    setBusy(true);
    try {
      await onVerifyCode(challenge, normalizeCode(code));
    } catch (err) {
      const state = errorState(err);
      // An expired or unknown challenge cannot be retried; start over from the password.
      if (err instanceof ApiError && err.code === "unauthorized") {
        setChallenge(null);
        state.form = tr("مهلت مرحله دوم تمام شد. دوباره وارد شوید.", "The second step timed out. Sign in again.");
      }
      setErrors(state);
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  if (challenge) {
    return (
      <form onSubmit={handleCode} noValidate className="flex flex-col gap-4" aria-label={tr("تأیید دومرحله‌ای", "Two-step verification")}>
        <p className="text-sm text-text-muted">
          {tr(
            "کد ۶ رقمی را از برنامه احراز هویت (مثل Google Authenticator یا Aegis) وارد کنید.",
            "Enter the 6-digit code from your authenticator app (such as Google Authenticator or Aegis).",
          )}
        </p>
        <FormAlert errors={errors} />
        <Field
          id="otp"
          label={tr("کد تأیید", "Verification code")}
          inputMode="numeric"
          autoComplete="one-time-code"
          dir="ltr"
          maxLength={8}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          error={errors.code}
          required
          autoFocus
        />
        <Button type="submit" busy={busy}>
          {busy ? tr("در حال بررسی…", "Checking…") : tr("تأیید و ورود", "Verify and sign in")}
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setChallenge(null);
            setErrors({});
            setCode("");
          }}
        >
          {tr("بازگشت", "Back")}
        </Button>
      </form>
    );
  }

  return (
    <form onSubmit={handlePassword} noValidate className="flex flex-col gap-4" aria-label={tr("ورود", "Sign in")}>
      <FormAlert errors={errors} />
      <Field
        id="email"
        label={tr("ایمیل", "Email")}
        type="email"
        dir="ltr"
        autoComplete="username"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        error={errors.email}
        required
      />
      <Field
        id="password"
        label={tr("رمز عبور", "Password")}
        type="password"
        dir="ltr"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        error={errors.password}
        required
      />
      <Button type="submit" busy={busy}>
        {busy ? tr("در حال ورود…", "Signing in…") : tr("ورود", "Sign in")}
      </Button>
    </form>
  );
}
