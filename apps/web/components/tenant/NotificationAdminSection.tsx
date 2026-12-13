"use client";

import { useCallback, useState, type FormEvent } from "react";

import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";
import { categoryLabels, channelLabels } from "@/lib/messages";
import { notify, type FailedDelivery, type Template } from "@/lib/notify";

import { Alert, Badge, Button, Card, Field } from "../ui";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

const area = "min-h-24 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text";

/**
 * Tenant-wide notification settings for academic admins: the wording of each message and
 * the deliveries that failed after every retry. Needs notifications.manage; the API checks.
 */
export function NotificationAdminSection({ tenantId, tenantWide }: { tenantId: string; tenantWide: boolean }) {
  return (
    <Card id="notification-admin" title={tr("مدیریت اعلان‌ها", "Notification settings")}>
      <div className="flex flex-col gap-6">
        {tenantWide ? <Templates tenantId={tenantId} /> : null}
        <Failed tenantId={tenantId} />
      </div>
    </Card>
  );
}

function Templates({ tenantId }: { tenantId: string }) {
  const [list, reload] = useLoad<Template[]>(useCallback(() => notify.templates(tenantId), [tenantId]));
  const [editing, setEditing] = useState<string | null>(null);
  return (
    <section aria-label={tr("متن پیام‌ها", "Message wording")} className="flex flex-col gap-2">
      <h3 className="text-sm font-bold">{tr("متن پیام‌ها", "Message wording")}</h3>
      <p className="text-xs text-text-muted">
        {tr(
          "متن پیش‌فرض هر اعلان را می‌توانید برای مدرسه‌تان تغییر دهید. مقدارهای داخل {{ }} هنگام ارسال پر می‌شوند.",
          "You can change the default wording of each notification. Values inside {{ }} are filled in when it is sent.",
        )}
      </p>
      <Loading state={list}>
        {(rows) => (
          <ul className="flex flex-col gap-2">
            {rows
              .filter((t) => t.locale === (activeLocale() === "fa" ? "fa" : "en"))
              .map((t) => {
                const key = `${t.category}:${t.locale}`;
                return (
                  <li key={key} className="rounded-[var(--radius-md)] border border-border p-3 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold">
                        {categoryLabels[t.category]} {t.custom ? <Badge>{tr("سفارشی", "Custom")}</Badge> : null}
                      </span>
                      <Button variant="ghost" aria-expanded={editing === key} onClick={() => setEditing(editing === key ? null : key)}>
                        {editing === key ? tr("بستن", "Close") : tr("ویرایش", "Edit")}
                      </Button>
                    </div>
                    {editing === key ? (
                      <TemplateEditor tenantId={tenantId} template={t} onSaved={() => void reload()} />
                    ) : (
                      <p className="mt-1 text-text-muted">{t.title}</p>
                    )}
                  </li>
                );
              })}
          </ul>
        )}
      </Loading>
    </section>
  );
}

function TemplateEditor({ tenantId, template, onSaved }: { tenantId: string; template: Template; onSaved: () => void }) {
  const [title, setTitle] = useState(template.title);
  const [body, setBody] = useState(template.body);
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const id = `tpl-${template.category}-${template.locale}`;

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await notify.saveTemplate(tenantId, template.category, template.locale, { title, body });
      setNotice({ tone: "success", text: tr("ذخیره شد.", "Saved.") });
      onSaved();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    setBusy(true);
    setNotice(null);
    try {
      await notify.resetTemplate(tenantId, template.category, template.locale);
      setNotice({ tone: "success", text: tr("متن پیش‌فرض برگشت.", "Back to the default wording.") });
      onSaved();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void save(e)} className="mt-2 flex flex-col gap-2">
      <Field id={`${id}-title`} label={tr("عنوان", "Title")} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-body`} className="text-sm font-medium">
          {tr("متن", "Body")}
        </label>
        <textarea id={`${id}-body`} className={area} value={body} maxLength={2000} onChange={(e) => setBody(e.target.value)} />
      </div>
      {template.placeholders.length > 0 ? (
        <p className="text-xs text-text-muted" dir="ltr">
          {template.placeholders.map((p) => `{{${p}}}`).join("  ")}
        </p>
      ) : null}
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy}>
          {tr("ذخیره", "Save")}
        </Button>
        {template.custom ? (
          <Button type="button" variant="ghost" onClick={() => void reset()} disabled={busy}>
            {tr("بازگشت به پیش‌فرض", "Reset to default")}
          </Button>
        ) : null}
      </div>
    </form>
  );
}

function Failed({ tenantId }: { tenantId: string }) {
  const [list, reload] = useLoad<FailedDelivery[]>(useCallback(() => notify.failed(tenantId), [tenantId]));
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const n = (v: number) => (activeLocale() === "fa" ? toPersianDigits(v) : String(v));

  async function retry(id: string) {
    setBusy(id);
    setNotice(null);
    try {
      await notify.retry(tenantId, id);
      setNotice({ tone: "success", text: tr("دوباره در صف ارسال قرار گرفت.", "Queued again.") });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-label={tr("ارسال‌های ناموفق", "Failed deliveries")} className="flex flex-col gap-2">
      <h3 className="text-sm font-bold">{tr("ارسال‌های ناموفق", "Failed deliveries")}</h3>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={list} empty={(d) => d.length === 0}>
        {(rows) => (
          <Table
            caption={tr("ارسال‌های ناموفق", "Failed deliveries")}
            head={[tr("گیرنده", "Recipient"), tr("اعلان", "Notification"), tr("کانال", "Channel"), tr("تلاش", "Attempts"), tr("زمان", "When"), ""]}
          >
            {rows.map((f) => (
              <tr key={f.id}>
                <td className={td}>{f.display_name}</td>
                <td className={td}>
                  {f.title}
                  <span className="block text-xs text-text-muted">{categoryLabels[f.category]}</span>
                </td>
                <td className={td}>
                  {channelLabels[f.channel]}
                  {f.error_code ? <span className="block text-xs text-danger" dir="ltr">{f.error_code}</span> : null}
                </td>
                <td className={td}>{n(f.attempts)}</td>
                <td className={td}>{formatJalaliDateTime(f.updated_at ?? f.created_at)}</td>
                <td className={td}>
                  <Button variant="ghost" busy={busy === f.id} disabled={busy !== null} onClick={() => void retry(f.id)}>
                    {tr("ارسال دوباره", "Retry")}
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </section>
  );
}
