"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, ApiError, type TenantBootstrapInput, type TenantPage } from "@/lib/api";
import { formatJalaliDate, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

import { ScrollX } from "./tenant/shared";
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
  if (v.organization_name.trim().length < 2) e.organization_name = tr("نام سازمان حداقل ۲ نویسه باشد.", "The organization name needs at least 2 characters.");
  if (v.tenant_name.trim().length < 2) e.tenant_name = tr("نام مدرسه/مستأجر حداقل ۲ نویسه باشد.", "The school/tenant name needs at least 2 characters.");
  if (!SLUG_RE.test(v.tenant_slug)) e.tenant_slug = tr("فقط حروف کوچک لاتین، عدد و خط تیره؛ ۳ تا ۶۳ نویسه.", "Lowercase Latin letters, digits and hyphens only; 3 to 63 characters.");
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.owner_email.trim())) e.owner_email = tr("قالب ایمیل درست نیست.", "The email format is not valid.");
  if (v.owner_display_name.trim().length < 2) e.owner_display_name = tr("نام مالک را وارد کنید.", "Enter the owner's name.");
  const pw = v.owner_initial_password ?? "";
  if (pw && pw.length < 12) e.owner_initial_password = tr("رمز اولیه حداقل ۱۲ نویسه باشد.", "The initial password needs at least 12 characters.");
  return e;
}

const PAGE_SIZE = 20;

export function TenantAdmin() {
  const [page, setPage] = useState<{ kind: "loading" } | { kind: "error"; msg: string } | { kind: "ok"; data: TenantPage }>({
    kind: "loading",
  });
  const [form, setForm] = useState<TenantBootstrapInput>(EMPTY);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [result, setResult] = useState<{ tone: "danger" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [offset, setOffset] = useState(0);

  const load = useCallback(
    () =>
      api.listTenants(PAGE_SIZE, offset).then(
        (data) => setPage({ kind: "ok", data }),
        (err: unknown) =>
          setPage({ kind: "error", msg: messageFor(err instanceof ApiError ? err.code : "internal_error") }),
      ),
    [offset],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const set = (key: keyof TenantBootstrapInput) => (e: React.ChangeEvent<HTMLInputElement>) =>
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
          ? tr(`«${res.tenant.name}» ساخته شد و حساب مالک ایجاد شد.`, `"${res.tenant.name}" was created along with the owner's account.`)
          : tr(`«${res.tenant.name}» ساخته شد و به حساب موجود مالک متصل شد.`, `"${res.tenant.name}" was created and linked to the owner's existing account.`),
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
      <Card title={tr("ایجاد مستأجر (مدرسه یا سازمان) جدید", "Create a new tenant (school or organization)")}>
        <form onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-2" aria-label={tr("ایجاد مستأجر", "Create tenant")}>
          {result ? (
            <div className="sm:col-span-2">
              <Alert tone={result.tone}>{result.text}</Alert>
            </div>
          ) : null}
          <Field id="organization_name" label={tr("نام سازمان", "Organization name")} value={form.organization_name} onChange={set("organization_name")} error={errors.organization_name} />
          <Field id="tenant_name" label={tr("نام مدرسه / مستأجر", "School / tenant name")} value={form.tenant_name} onChange={set("tenant_name")} error={errors.tenant_name} />
          <Field id="tenant_slug" label={tr("شناسه یکتا (لاتین)", "Unique identifier (Latin)")} dir="ltr" value={form.tenant_slug} onChange={set("tenant_slug")} error={errors.tenant_slug} hint={tr("مثال: alborz-high-school", "Example: alborz-high-school")} />
          <Field id="owner_display_name" label={tr("نام مالک", "Owner name")} value={form.owner_display_name} onChange={set("owner_display_name")} error={errors.owner_display_name} />
          <Field id="owner_email" label={tr("ایمیل مالک", "Owner email")} type="email" dir="ltr" value={form.owner_email} onChange={set("owner_email")} error={errors.owner_email} />
          <Field
            id="owner_initial_password"
            label={tr("رمز اولیه مالک", "Owner's initial password")}
            type="password"
            dir="ltr"
            autoComplete="new-password"
            value={form.owner_initial_password ?? ""}
            onChange={set("owner_initial_password")}
            error={errors.owner_initial_password}
            hint={tr("فقط برای کاربر جدید لازم است؛ رمز کاربر موجود تغییر نمی‌کند.", "Needed only for a new user; an existing user's password does not change.")}
          />
          <div className="sm:col-span-2">
            <Button type="submit" busy={busy}>
              {tr("ایجاد مستأجر", "Create tenant")}
            </Button>
          </div>
        </form>
      </Card>

      <Card title={tr("مستأجرها", "Tenants")}>
        {page.kind === "loading" ? <p className="text-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</p> : null}
        {page.kind === "error" ? <Alert>{page.msg}</Alert> : null}
        {page.kind === "ok" && page.data.items.length === 0 ? (
          <p className="text-sm text-text-muted">{tr("هنوز مستأجری ساخته نشده است. اولین مدرسه را با فرم بالا بسازید.", "No tenants yet. Create the first school with the form above.")}</p>
        ) : null}
        {page.kind === "ok" && page.data.items.length > 0 ? (
          <div>
            <ScrollX label={tr("فهرست مستأجرها", "Tenant list")}>
            <table className="w-full text-start text-sm">
              <caption className="sr-only">{tr("فهرست مستأجرها", "Tenant list")}</caption>
              <thead className="text-text-muted">
                <tr>
                  <th scope="col" className="px-2 py-2 text-start font-medium">{tr("نام", "Name")}</th>
                  <th scope="col" className="px-2 py-2 text-start font-medium">{tr("شناسه", "Identifier")}</th>
                  <th scope="col" className="px-2 py-2 text-start font-medium">{tr("وضعیت", "Status")}</th>
                  <th scope="col" className="px-2 py-2 text-start font-medium">{tr("تاریخ ایجاد", "Created")}</th>
                </tr>
              </thead>
              <tbody>
                {page.data.items.map((t) => (
                  <tr key={t.id} className="border-t border-border">
                    <td className="px-2 py-2">{t.name}</td>
                    <td className="px-2 py-2" dir="ltr">{t.slug}</td>
                    <td className="px-2 py-2">{t.status === "active" ? tr("فعال", "Active") : tr("تعلیق", "Suspended")}</td>
                    <td className="px-2 py-2">{formatJalaliDate(t.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </ScrollX>
            <nav aria-label={tr("صفحه‌بندی مستأجرها", "Tenant pages")} className="mt-2 flex flex-wrap items-center gap-3 text-xs text-text-muted">
              <span>
                {tr(
                  `${toPersianDigits(page.data.offset + 1)} تا ${toPersianDigits(page.data.offset + page.data.items.length)} از ${toPersianDigits(page.data.total)} مورد`,
                  `${page.data.offset + 1} to ${page.data.offset + page.data.items.length} of ${page.data.total}`,
                )}
              </span>
              {page.data.offset > 0 ? (
                <Button variant="ghost" onClick={() => setOffset(Math.max(0, page.data.offset - PAGE_SIZE))}>
                  {tr("صفحه قبل", "Previous page")}
                </Button>
              ) : null}
              {page.data.offset + page.data.items.length < page.data.total ? (
                <Button variant="ghost" onClick={() => setOffset(page.data.offset + PAGE_SIZE)}>
                  {tr("صفحه بعد", "Next page")}
                </Button>
              ) : null}
            </nav>
          </div>
        ) : null}
      </Card>
    </>
  );
}
