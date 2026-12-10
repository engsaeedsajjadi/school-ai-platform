"use client";

import { useState, type FormEvent } from "react";

import { api, ApiError, type User } from "@/lib/api";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Card, Field } from "./ui";

const MIN_LENGTH = 12;

type Form = { current: string; next: string; confirm: string };

export function validatePasswordChange(f: Form): Partial<Record<keyof Form, string>> {
  const errors: Partial<Record<keyof Form, string>> = {};
  if (!f.current) errors.current = "رمز فعلی را وارد کنید.";
  if (f.next.length < MIN_LENGTH) errors.next = `رمز جدید دست‌کم ${MIN_LENGTH.toLocaleString("fa-IR")} نویسه باشد.`;
  else if (f.next === f.current) errors.next = "رمز جدید باید با رمز فعلی فرق داشته باشد.";
  if (f.confirm !== f.next) errors.confirm = "تکرار رمز با رمز جدید یکی نیست.";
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
      setMessage({ tone: "success", text: "رمز عبور عوض شد. نشست‌های دیگر شما بسته شد." });
      onUserChange(user);
    } catch (err) {
      setMessage({ tone: "danger", text: messageFor(err instanceof ApiError ? err.code : "internal_error") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={required ? "تعیین رمز عبور جدید" : "تغییر رمز عبور"}>
      {required ? (
        <p className="mb-4 text-sm text-text-muted">
          حساب شما با رمز موقت ساخته شده است. پیش از ادامه، یک رمز عبور جدید و شخصی تعیین کنید.
        </p>
      ) : null}
      <form onSubmit={submit} noValidate aria-label="تغییر رمز عبور" className="flex flex-col gap-4">
        {message ? <Alert tone={message.tone}>{message.text}</Alert> : null}
        <Field
          id="pw-current"
          label={required ? "رمز موقت" : "رمز عبور فعلی"}
          type="password"
          autoComplete="current-password"
          value={form.current}
          onChange={(e) => setForm({ ...form, current: e.target.value })}
          error={errors.current}
        />
        <Field
          id="pw-new"
          label="رمز عبور جدید"
          type="password"
          autoComplete="new-password"
          value={form.next}
          onChange={(e) => setForm({ ...form, next: e.target.value })}
          error={errors.next}
          hint={`دست‌کم ${MIN_LENGTH.toLocaleString("fa-IR")} نویسه`}
        />
        <Field
          id="pw-confirm"
          label="تکرار رمز عبور جدید"
          type="password"
          autoComplete="new-password"
          value={form.confirm}
          onChange={(e) => setForm({ ...form, confirm: e.target.value })}
          error={errors.confirm}
        />
        <div>
          <Button type="submit" busy={busy}>
            ذخیره رمز جدید
          </Button>
        </div>
      </form>
    </Card>
  );
}
