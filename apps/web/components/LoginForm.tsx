"use client";

import { useState, type FormEvent } from "react";

import { ApiError } from "@/lib/api";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Field } from "./ui";

type Errors = { email?: string; password?: string; form?: string; correlationId?: string | null };

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateLogin(email: string, password: string): Errors {
  const errors: Errors = {};
  if (!email.trim()) errors.email = "ایمیل را وارد کنید.";
  else if (!EMAIL_RE.test(email.trim())) errors.email = "قالب ایمیل درست نیست.";
  if (!password) errors.password = "رمز عبور را وارد کنید.";
  return errors;
}

export function LoginForm({ onSubmit }: { onSubmit: (email: string, password: string) => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validateLogin(email, password);
    setErrors(v);
    if (v.email || v.password) return;
    setBusy(true);
    try {
      await onSubmit(email.trim(), password);
    } catch (err) {
      const code = err instanceof ApiError ? err.code : "internal_error";
      setErrors({ form: messageFor(code), correlationId: err instanceof ApiError ? err.correlationId : null });
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4" aria-label="ورود">
      {errors.form ? (
        <Alert>
          {errors.form}
          {errors.correlationId ? (
            <span className="mt-1 block text-xs opacity-80" dir="ltr">
              ref: {errors.correlationId}
            </span>
          ) : null}
        </Alert>
      ) : null}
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
