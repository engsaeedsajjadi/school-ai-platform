"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import {
  api,
  ApiError,
  type TenantBootstrapInput,
  type TenantPage,
} from "@/lib/api";
import { formatJalaliDate, toPersianDigits } from "@/lib/date";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Card, Field } from "./ui";

const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$/;
const EMPTY: TenantBootstrapInput = {
  organization_name: "",
  tenant_name: "",
  tenant_slug: "",
  owner_email: "",
  owner_display_name: "",
  owner_initial_password: "",
};

type FieldErrors = Partial<Record<keyof TenantBootstrapInput, string>>;

export function validateBootstrap(v: TenantBootstrapInput): FieldErrors {
  const e: FieldErrors = {};
  if (v.organization_name.trim().length < 2)
    e.organization_name = "نام سازمان حداقل ۲ نویسه باشد.";
  if (v.tenant_name.trim().length < 2)
    e.tenant_name = "نام مدرسه/مستأجر حداقل ۲ نویسه باشد.";
  if (!SLUG_RE.test(v.tenant_slug))
    e.tenant_slug = "فقط حروف کوچک لاتین، عدد و خط تیره؛ ۳ تا ۶۳ نویسه.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.owner_email.trim()))
    e.owner_email = "قالب ایمیل درست نیست.";
  if (v.owner_display_name.trim().length < 2)
    e.owner_display_name = "نام مالک را وارد کنید.";
  const pw = v.owner_initial_password ?? "";
  if (pw && pw.length < 12)
    e.owner_initial_password = "رمز اولیه حداقل ۱۲ نویسه باشد.";
  return e;
}

export function TenantAdmin() {
  const [page, setPage] = useState<
    | { kind: "loading" }
    | { kind: "error"; msg: string }
    | { kind: "ok"; data: TenantPage }
  >({
    kind: "loading",
  });
  const [form, setForm] = useState<TenantBootstrapInput>(EMPTY);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [result, setResult] = useState<{
    tone: "danger" | "success";
    text: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () =>
      api.listTenants().then(
        (data) => setPage({ kind: "ok", data }),
        (err: unknown) =>
          setPage({
            kind: "error",
            msg: messageFor(
              err instanceof ApiError ? err.code : "internal_error",
            ),
          }),
      ),
    [],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const set =
    (key: keyof TenantBootstrapInput) =>
    (e: React.ChangeEvent<HTMLInputElement>) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validateBootstrap(form);
    setErrors(v);
    setResult(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const res = await api.bootstrapTenant({
        ...form,
        owner_initial_password: form.owner_initial_password || null,
      });
      setResult({
        tone: "success",
        text: res.owner_created
          ? `«${res.tenant.name}» ساخته شد و حساب مالک ایجاد شد.`
          : `«${res.tenant.name}» ساخته شد و به حساب موجود مالک متصل شد.`,
      });
      setForm(EMPTY);
      await load();
    } catch (err) {
      const code = err instanceof ApiError ? err.code : "internal_error";
      setResult({ tone: "danger", text: messageFor(code) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Card title="ایجاد مستأجر (مدرسه یا سازمان) جدید">
        <form
          onSubmit={submit}
          noValidate
          className="grid gap-4 sm:grid-cols-2"
          aria-label="ایجاد مستأجر"
        >
          {result ? (
            <div className="sm:col-span-2">
              <Alert tone={result.tone}>{result.text}</Alert>
            </div>
          ) : null}
          <Field
            id="organization_name"
            label="نام سازمان"
            value={form.organization_name}
            onChange={set("organization_name")}
            error={errors.organization_name}
          />
          <Field
            id="tenant_name"
            label="نام مدرسه / مستأجر"
            value={form.tenant_name}
            onChange={set("tenant_name")}
            error={errors.tenant_name}
          />
          <Field
            id="tenant_slug"
            label="شناسه یکتا (لاتین)"
            dir="ltr"
            value={form.tenant_slug}
            onChange={set("tenant_slug")}
            error={errors.tenant_slug}
            hint="مثال: alborz-high-school"
          />
          <Field
            id="owner_display_name"
            label="نام مالک"
            value={form.owner_display_name}
            onChange={set("owner_display_name")}
            error={errors.owner_display_name}
          />
          <Field
            id="owner_email"
            label="ایمیل مالک"
            type="email"
            dir="ltr"
            value={form.owner_email}
            onChange={set("owner_email")}
            error={errors.owner_email}
          />
          <Field
            id="owner_initial_password"
            label="رمز اولیه مالک"
            type="password"
            dir="ltr"
            autoComplete="new-password"
            value={form.owner_initial_password ?? ""}
            onChange={set("owner_initial_password")}
            error={errors.owner_initial_password}
            hint="فقط برای کاربر جدید لازم است؛ رمز کاربر موجود تغییر نمی‌کند."
          />
          <div className="sm:col-span-2">
            <Button type="submit" busy={busy}>
              ایجاد مستأجر
            </Button>
          </div>
        </form>
      </Card>

      <Card title="مستأجرها">
        {page.kind === "loading" ? (
          <p className="text-sm text-text-muted">در حال بارگذاری…</p>
        ) : null}
        {page.kind === "error" ? <Alert>{page.msg}</Alert> : null}
        {page.kind === "ok" && page.data.items.length === 0 ? (
          <p className="text-sm text-text-muted">
            هنوز مستأجری ساخته نشده است. اولین مدرسه را با فرم بالا بسازید.
          </p>
        ) : null}
        {page.kind === "ok" && page.data.items.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-start text-sm">
              <caption className="sr-only">فهرست مستأجرها</caption>
              <thead className="text-text-muted">
                <tr>
                  <th scope="col" className="px-2 py-2 text-start font-medium">
                    نام
                  </th>
                  <th scope="col" className="px-2 py-2 text-start font-medium">
                    شناسه
                  </th>
                  <th scope="col" className="px-2 py-2 text-start font-medium">
                    وضعیت
                  </th>
                  <th scope="col" className="px-2 py-2 text-start font-medium">
                    تاریخ ایجاد
                  </th>
                </tr>
              </thead>
              <tbody>
                {page.data.items.map((t) => (
                  <tr key={t.id} className="border-t border-border">
                    <td className="px-2 py-2">{t.name}</td>
                    <td className="px-2 py-2" dir="ltr">
                      {t.slug}
                    </td>
                    <td className="px-2 py-2">
                      {t.status === "active" ? "فعال" : "تعلیق"}
                    </td>
                    <td className="px-2 py-2">
                      {formatJalaliDate(t.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-text-muted">
              {toPersianDigits(page.data.items.length)} از{" "}
              {toPersianDigits(page.data.total)} مورد
            </p>
          </div>
        ) : null}
      </Card>
    </>
  );
}
