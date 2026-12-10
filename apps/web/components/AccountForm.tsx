"use client";

import { useState, type FormEvent } from "react";

import { api, ApiError, type User } from "@/lib/api";
import { toLatinDigits } from "@/lib/date";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Field } from "./ui";

/** Accepts 09xxxxxxxxx, +98…, 0098… with Persian or Latin digits; the API stores E.164. */
export function looksLikeMobile(value: string): boolean {
  const v = toLatinDigits(value).replace(/[\s\-()]/g, "");
  return /^(09\d{9}|\+[1-9]\d{7,14}|00[1-9]\d{7,14})$/.test(v);
}

export function AccountForm({ user, onUserChange }: { user: User; onUserChange: (u: User) => void }) {
  const [name, setName] = useState(user.display_name);
  const [phone, setPhone] = useState(user.phone ?? "");
  const [errors, setErrors] = useState<{ name?: string; phone?: string }>({});
  const [message, setMessage] = useState<{ tone: "danger" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v: typeof errors = {};
    if (name.trim().length < 2) v.name = "نام دست‌کم دو نویسه باشد.";
    if (phone.trim() && !looksLikeMobile(phone)) v.phone = "شماره موبایل را مثل ۰۹۱۲۱۲۳۴۵۶۷ وارد کنید.";
    setErrors(v);
    setMessage(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const updated = await api.updateMe({ display_name: name.trim(), phone: phone.trim() ? toLatinDigits(phone.trim()) : null });
      onUserChange(updated);
      setPhone(updated.phone ?? "");
      setMessage({ tone: "success", text: "اطلاعات حساب ذخیره شد." });
    } catch (err) {
      const code = err instanceof ApiError ? err.code : "internal_error";
      setMessage({ tone: "danger", text: code === "conflict" ? "این شماره برای حساب دیگری ثبت شده است." : messageFor(code) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label="ویرایش حساب" className="mt-5 grid gap-3 sm:grid-cols-2">
      {message ? (
        <div className="sm:col-span-2">
          <Alert tone={message.tone}>{message.text}</Alert>
        </div>
      ) : null}
      <Field id="acc-name" label="نام نمایشی" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
      <Field
        id="acc-phone"
        label="تلفن همراه"
        inputMode="tel"
        dir="ltr"
        value={phone}
        onChange={(e) => setPhone(e.target.value)}
        error={errors.phone}
        hint="اختیاری؛ برای ورود با پیامک در آینده"
      />
      <div className="sm:col-span-2">
        <Button type="submit" busy={busy}>
          ذخیره اطلاعات حساب
        </Button>
      </div>
    </form>
  );
}
