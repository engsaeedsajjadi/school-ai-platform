"use client";

import { useState, type FormEvent } from "react";

import { ApiError, type MfaChallenge } from "@/lib/api";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Field } from "./ui";

type Errors = {
  email?: string;
  password?: string;
  code?: string;
  form?: string;
  correlationId?: string | null;
};

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
const ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩";

export function validateLogin(email: string, password: string): Errors {
  const errors: Errors = {};
  if (!email.trim()) errors.email = "ایمیل را وارد کنید.";
  else if (!EMAIL_RE.test(email.trim())) errors.email = "قالب ایمیل درست نیست.";
  if (!password) errors.password = "رمز عبور را وارد کنید.";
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
  return /^[0-9]{6}$/.test(normalizeCode(raw))
    ? undefined
    : "کد ۶ رقمی برنامه احراز هویت را وارد کنید.";
}

function errorState(err: unknown): Errors {
  const code = err instanceof ApiError ? err.code : "internal_error";
  return {
    form: messageFor(code),
    correlationId: err instanceof ApiError ? err.correlationId : null,
  };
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
        state.form = "مهلت مرحله دوم تمام شد. دوباره وارد شوید.";
      }
      setErrors(state);
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  if (challenge) {
    return (
      <form
        onSubmit={handleCode}
        noValidate
        className="flex flex-col gap-4"
        aria-label="تأیید دومرحله‌ای"
      >
        <p className="text-sm text-text-muted">
          کد ۶ رقمی را از برنامه احراز هویت (مثل Google Authenticator یا Aegis)
          وارد کنید.
        </p>
        <FormAlert errors={errors} />
        <Field
          id="otp"
          label="کد تأیید"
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
          {busy ? "در حال بررسی…" : "تأیید و ورود"}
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
          بازگشت
        </Button>
      </form>
    );
  }

  return (
    <form
      onSubmit={handlePassword}
      noValidate
      className="flex flex-col gap-4"
      aria-label="ورود"
    >
      <FormAlert errors={errors} />
      <Field
        id="email"
        label="ایمیل"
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
        label="رمز عبور"
        type="password"
        dir="ltr"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        error={errors.password}
        required
      />
      <Button type="submit" busy={busy}>
        {busy ? "در حال ورود…" : "ورود"}
      </Button>
    </form>
  );
}
