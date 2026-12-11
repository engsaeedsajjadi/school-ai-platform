"use client";

import { useState, type FormEvent } from "react";

import { api, ApiError, type User } from "@/lib/api";
import { toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Card, Field } from "./ui";

const MIN_LENGTH = 12;

type Form = { current: string; next: string; confirm: string };

export function validatePasswordChange(f: Form): Partial<Record<keyof Form, string>> {
  const errors: Partial<Record<keyof Form, string>> = {};
  if (!f.current) errors.current = tr("رمز فعلی را وارد کنید.", "Enter your current password.");
  if (f.next.length < MIN_LENGTH) errors.next = tr(`رمز جدید دست‌کم ${toPersianDigits(MIN_LENGTH)} نویسه باشد.`, `The new password needs at least ${MIN_LENGTH} characters.`);
  else if (f.next === f.current) errors.next = tr("رمز جدید باید با رمز فعلی فرق داشته باشد.", "The new password must differ from the current one.");
  if (f.confirm !== f.next) errors.confirm = tr("تکرار رمز با رمز جدید یکی نیست.", "The repeated password does not match the new one.");
  return errors;
}

/** Change the password; with `required`, explains that a temporary password must go first. */
export function PasswordCard({ onUserChange, required = false }: { onUserChange: (u: User) => void; required?: boolean }) {
  const empty: Form = { current: "", next: "", confirm: "" };
  const [form, setForm] = useState<Form>(empty);
  const [errors, setErrors] = useState<Partial<Record<keyof Form, string>>>({});
  const [message, setMessage] = useState<{ tone: "danger" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validatePasswordChange(form);
    setErrors(v);
    setMessage(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const user = await api.changePassword(form.current, form.next);
      setForm(empty);
      setMessage({ tone: "success", text: tr("رمز عبور عوض شد. نشست‌های دیگر شما بسته شد.", "Password changed. Your other sessions were signed out.") });
      onUserChange(user);
    } catch (err) {
      setMessage({ tone: "danger", text: messageFor(err instanceof ApiError ? err.code : "internal_error") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={required ? tr("تعیین رمز عبور جدید", "Set a new password") : tr("تغییر رمز عبور", "Change password")}>
      {required ? (
        <p className="mb-4 text-sm text-text-muted">
          {tr("حساب شما با رمز موقت ساخته شده است. پیش از ادامه، یک رمز عبور جدید و شخصی تعیین کنید.", "Your account was created with a temporary password. Before you continue, set a new personal password.")}
        </p>
      ) : null}
      <form onSubmit={submit} noValidate aria-label={tr("تغییر رمز عبور", "Change password")} className="flex flex-col gap-4">
        {message ? <Alert tone={message.tone}>{message.text}</Alert> : null}
        <Field
          id="pw-current"
          label={required ? tr("رمز موقت", "Temporary password") : tr("رمز عبور فعلی", "Current password")}
          type="password"
          autoComplete="current-password"
          value={form.current}
          onChange={(e) => setForm({ ...form, current: e.target.value })}
          error={errors.current}
        />
        <Field
          id="pw-new"
          label={tr("رمز عبور جدید", "New password")}
          type="password"
          autoComplete="new-password"
          value={form.next}
          onChange={(e) => setForm({ ...form, next: e.target.value })}
          error={errors.next}
          hint={tr(`دست‌کم ${toPersianDigits(MIN_LENGTH)} نویسه`, `At least ${MIN_LENGTH} characters`)}
        />
        <Field
          id="pw-confirm"
          label={tr("تکرار رمز عبور جدید", "Repeat new password")}
          type="password"
          autoComplete="new-password"
          value={form.confirm}
          onChange={(e) => setForm({ ...form, confirm: e.target.value })}
          error={errors.confirm}
        />
        <div>
          <Button type="submit" busy={busy}>
            {tr("ذخیره رمز جدید", "Save new password")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
