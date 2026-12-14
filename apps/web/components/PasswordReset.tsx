"use client";

import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";

import { api, ApiError } from "@/lib/api";
import { toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Field } from "./ui";
import { PreferencesMenu } from "./PreferencesMenu";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const MIN_LENGTH = 12;

const failure = (err: unknown) => messageFor(err instanceof ApiError ? err.code : "internal_error");

/** The frame of the sign-in pages: title, short text and a card. */
export function AuthFrame({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-4 py-10">
      <div className="flex justify-end">
        <PreferencesMenu />
      </div>
      <div>
        <p className="text-sm font-semibold text-primary">{tr("پلتفرم هوشمند مدرسه", "School AI Platform")}</p>
        <h1 className="mt-1 text-2xl font-extrabold">{title}</h1>
        <p className="mt-2 text-sm text-text-muted">{intro}</p>
      </div>
      <div className="rounded-[var(--radius-lg)] border border-border bg-surface p-6 shadow-[var(--shadow-card)]">{children}</div>
      <p className="text-sm">
        <Link href="/login" className="font-semibold text-primary underline">
          {tr("بازگشت به صفحه ورود", "Back to sign in")}
        </Link>
      </p>
    </main>
  );
}

/** Ask for a reset link. The answer never says whether the address has an account. */
export function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [notice, setNotice] = useState<{ tone: "danger" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const value = email.trim();
    const v = !value ? tr("ایمیل را وارد کنید.", "Enter your email.") : EMAIL_RE.test(value) ? undefined : tr("قالب ایمیل درست نیست.", "The email format is not valid.");
    setError(v);
    setNotice(null);
    if (v) return;
    setBusy(true);
    try {
      const r = await api.requestPasswordReset(value);
      const minutes = r.expires_in_minutes;
      setNotice({
        tone: "success",
        text: tr(
          `اگر این ایمیل در سامانه ثبت شده باشد، پیوند بازیابی به آن فرستاده شد. پیوند تا ${toPersianDigits(minutes)} دقیقه و فقط یک بار کار می‌کند. پوشه هرزنامه را هم نگاه کنید.`,
          `If this email is registered, a reset link has been sent to it. The link works once, for ${minutes} minutes. Check your spam folder too.`,
        ),
      });
    } catch (err) {
      setNotice({ tone: "danger", text: failure(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={tr("درخواست پیوند بازیابی", "Request a reset link")} className="flex flex-col gap-4">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Field id="forgot-email" label={tr("ایمیل حساب", "Account email")} type="email" autoComplete="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} error={error} />
      <Button type="submit" busy={busy}>
        {tr("فرستادن پیوند بازیابی", "Send the reset link")}
      </Button>
    </form>
  );
}

export function validateNewPassword(next: string, again: string): { next?: string; again?: string } {
  const errors: { next?: string; again?: string } = {};
  if (next.length < MIN_LENGTH) errors.next = tr(`رمز تازه دست‌کم ${toPersianDigits(MIN_LENGTH)} نویسه باشد.`, `The new password needs at least ${MIN_LENGTH} characters.`);
  if (again !== next) errors.again = tr("تکرار رمز با رمز تازه یکی نیست.", "The repeated password does not match.");
  return errors;
}

/** Set a new password with the token from the e-mailed link. */
export function ResetPasswordForm({ token }: { token: string | null }) {
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [errors, setErrors] = useState<{ next?: string; again?: string }>({});
  const [failed, setFailed] = useState<string | null>(null);
  const [done, setDone] = useState<{ mfa: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  if (!token) {
    return (
      <div className="flex flex-col gap-3">
        <Alert>{messageFor("reset_link_invalid")}</Alert>
        <Link href="/forgot-password" className="font-semibold text-primary underline">
          {tr("درخواست پیوند تازه", "Ask for a new link")}
        </Link>
      </div>
    );
  }
  if (done) {
    return (
      <div className="flex flex-col gap-3">
        <Alert tone="success">
          {done.mfa
            ? tr("رمز تازه ثبت شد و همه نشست‌های قبلی بسته شد. هنگام ورود، کد برنامه احراز هویت هم لازم است.", "Your new password is set and every earlier session was signed out. Signing in still asks for your authenticator code.")
            : tr("رمز تازه ثبت شد و همه نشست‌های قبلی بسته شد. اکنون با رمز تازه وارد شوید.", "Your new password is set and every earlier session was signed out. Sign in with it now.")}
        </Alert>
        <Link href="/login" className="font-semibold text-primary underline">
          {tr("ورود با رمز تازه", "Sign in with the new password")}
        </Link>
      </div>
    );
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validateNewPassword(next, again);
    setErrors(v);
    setFailed(null);
    if (Object.keys(v).length || !token) return;
    setBusy(true);
    try {
      const r = await api.confirmPasswordReset(token, next);
      setDone({ mfa: r.mfa_required });
    } catch (err) {
      setFailed(failure(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={tr("فرم بازنشانی", "Reset form")} className="flex flex-col gap-4">
      {failed ? <Alert>{failed}</Alert> : null}
      <Field
        id="reset-new"
        label={tr("رمز تازه", "New password")}
        type="password"
        autoComplete="new-password"
        value={next}
        onChange={(e) => setNext(e.target.value)}
        error={errors.next}
        hint={tr(`دست‌کم ${toPersianDigits(MIN_LENGTH)} نویسه`, `At least ${MIN_LENGTH} characters`)}
      />
      <Field id="reset-again" label={tr("تکرار رمز", "Repeat it")} type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} error={errors.again} />
      <Button type="submit" busy={busy}>
        {tr("ثبت رمز تازه", "Save the new password")}
      </Button>
      {failed === messageFor("reset_link_invalid") ? (
        <Link href="/forgot-password" className="font-semibold text-primary underline">
          {tr("درخواست پیوند تازه", "Ask for a new link")}
        </Link>
      ) : null}
    </form>
  );
}
