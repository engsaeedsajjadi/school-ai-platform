"use client";

import { Bell, BellOff, CheckCheck, ExternalLink } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";
import { categoryLabels, channelLabels, deliveryStatusLabels } from "@/lib/messages";
import {
  CATEGORIES,
  enablePush,
  notify,
  pushSupported,
  type Category,
  type Notification,
  type PrefChannel,
  type PreferenceRow,
  type PushConfig,
  type PushSubscription,
} from "@/lib/notify";

import { EmptyState } from "../ds/feedback";
import { Alert, Badge, Button, Card } from "../ui";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

const num = (n: number) => (activeLocale() === "fa" ? toPersianDigits(n) : String(n));
const PAGE = 30;
const POLL_MS = 60_000;

/** Unread count beside the workspace title; refreshed every minute and when the tab returns. */
export function NotificationBell({ tenantId, version }: { tenantId: string; version: number }) {
  const [count, setCount] = useState<number | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      notify.unreadCount(tenantId).then(
        (r) => alive && setCount(r.count),
        () => undefined,
      );
    void load();
    const timer = window.setInterval(() => void load(), POLL_MS);
    const onVisible = () => document.visibilityState === "visible" && void load();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      alive = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [tenantId, version]);
  const unread = count && count > 0 ? count : 0;
  return (
    <a
      href="#inbox"
      className="relative inline-flex size-11 items-center justify-center gap-2 rounded-[var(--radius-md)] text-text-muted transition-colors duration-[var(--motion-fast)] hover:bg-surface-muted hover:text-text xl:w-auto xl:px-3"
    >
      <Bell aria-hidden="true" className="size-5" />
      <span className="sr-only text-body-sm font-semibold text-text xl:not-sr-only">{tr("اعلان‌ها", "Notifications")}</span>
      {unread ? (
        <>
          <span
            aria-hidden
            className="numeric absolute -top-0.5 end-0.5 min-w-5 rounded-full bg-danger px-1 text-center text-[0.6875rem] leading-5 font-bold text-on-danger ring-2 ring-surface xl:static xl:ring-0"
          >
            {num(unread > 99 ? 99 : unread)}
          </span>
          <span className="sr-only">{tr(`: ${num(unread)} اعلان خوانده‌نشده`, `: ${unread} unread notifications`)}</span>
        </>
      ) : null}
    </a>
  );
}

/** The person's own notifications, newest first, with read state and how each one was sent. */
export function InboxSection({ tenantId, onChanged }: { tenantId: string; onChanged: () => void }) {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [items, setItems] = useState<Notification[] | null>(null);
  const [more, setMore] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    (before?: string) =>
      notify.inbox(tenantId, { unread: unreadOnly || undefined, before, limit: PAGE }).then(
        (page) => {
          setNotice(null);
          setItems((prev) => (before && prev ? [...prev, ...page] : page));
          setMore(page.length === PAGE);
        },
        (err: unknown) => setNotice({ tone: "danger", text: errorText(err) }),
      ),
    [tenantId, unreadOnly],
  );
  useEffect(() => {
    void load();
  }, [load]);

  async function markRead(ids: string[] | null) {
    setBusy(true);
    try {
      await notify.markRead(tenantId, ids);
      const at = new Date().toISOString();
      setItems((prev) =>
        (prev ?? [])
          .map((n) => (ids === null || ids.includes(n.id) ? { ...n, read_at: n.read_at ?? at } : n))
          .filter((n) => !unreadOnly || n.read_at === null),
      );
      onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  const unread = (items ?? []).filter((n) => n.read_at === null).length;
  return (
    <Card
      id="inbox"
      title={tr("اعلان‌های من", "My notifications")}
      icon={<Bell />}
      actions={
        <Button variant="ghost" onClick={() => void markRead(null)} busy={busy} disabled={unread === 0 && !unreadOnly}>
          <CheckCheck aria-hidden="true" className="size-4" />
          {tr("خواندن همه", "Mark all read")}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="size-4 accent-[var(--color-primary)]" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />
          {tr("فقط خوانده‌نشده‌ها", "Unread only")}
        </label>
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
        {items === null && notice ? null : items === null ? (
          // Room for the list that is about to arrive, so the sections below do not jump.
          <p className="min-h-96 text-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</p>
        ) : items.length === 0 ? (
          <EmptyState icon={<BellOff />} title={tr("اعلانی ندارید.", "You have no notifications.")} />
        ) : (
          <ul className="flex flex-col gap-2" aria-live="polite">
            {items.map((n) => (
              <li
                key={n.id}
                className={`rounded-[var(--radius-md)] border border-s-4 px-3 py-2.5 text-sm transition-colors ${n.read_at ? "border-border border-s-border" : "border-primary/40 border-s-primary bg-primary-soft/50"}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="flex items-center gap-2 font-bold">
                    {n.read_at ? null : <span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-primary" />}
                    {n.read_at ? null : <span className="sr-only">{tr("خوانده‌نشده: ", "Unread: ")}</span>}
                    {n.title}
                  </h3>
                  <span className="text-xs text-text-muted">{formatJalaliDateTime(n.created_at)}</span>
                </div>
                <p className="mt-1 whitespace-pre-line">{n.body}</p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <Badge>{categoryLabels[n.category] ?? n.category}</Badge>
                  {n.deliveries.map((d) => (
                    <Badge key={d.channel} tone={d.status === "sent" ? "success" : d.status === "failed" ? "danger" : "neutral"}>
                      {`${channelLabels[d.channel]}: ${deliveryStatusLabels[d.status]}`}
                    </Badge>
                  ))}
                  {n.link ? (
                    <a
                      href={n.link}
                      className="link"
                      onClick={() => {
                        if (n.read_at === null) void markRead([n.id]);
                      }}
                    >
                      {tr("مشاهده", "Open")}
                      <ExternalLink aria-hidden="true" className="ms-1 inline size-3.5 align-[-0.15em]" />
                    </a>
                  ) : null}
                  {n.read_at === null ? (
                    <Button variant="ghost" onClick={() => void markRead([n.id])} disabled={busy}>
                      {tr("خواندم", "Mark read")}
                    </Button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
        {more && items && items.length > 0 ? (
          <Button variant="ghost" onClick={() => void load(items[items.length - 1]!.created_at)}>
            {tr("اعلان‌های قدیمی‌تر", "Older notifications")}
          </Button>
        ) : null}
      </div>
    </Card>
  );
}

const PREF_CHANNELS: PrefChannel[] = ["in_app", "push", "email", "sms"];

/** Which events reach the person on which channel, and the browsers that get push. */
export function NotificationSettingsSection({ tenantId }: { tenantId: string }) {
  const [prefs, reload] = useLoad<PreferenceRow[]>(useCallback(() => notify.preferences(tenantId), [tenantId]));
  const [notice, setNotice] = useState<Notice>(null);
  const [saving, setSaving] = useState<string | null>(null);

  async function toggle(category: Category, channel: PrefChannel, enabled: boolean) {
    const key = `${category}:${channel}`;
    setSaving(key);
    setNotice(null);
    try {
      await notify.savePreferences(tenantId, [{ category, channel, enabled }]);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setSaving(null);
    }
  }

  return (
    <Card title={tr("تنظیمات اعلان", "Notification settings")}>
      <div className="flex flex-col gap-4">
        <p className="text-sm text-text-muted">
          {tr(
            "برای هر رویداد انتخاب کنید از چه راهی خبردار شوید. اگر «داخل برنامه» را خاموش کنید، آن رویداد در فهرست اعلان‌ها هم نمایش داده نمی‌شود.",
            "Choose how each event reaches you. Turning off “In the app” also hides that event from your notification list.",
          )}
        </p>
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
        <Loading state={prefs}>
          {(rows) => {
            const cell = (c: Category, ch: PrefChannel) => rows.find((r) => r.category === c && r.channel === ch);
            const present = CATEGORIES.filter((c) => rows.some((r) => r.category === c));
            return (
              <Table
                caption={tr("تنظیمات اعلان", "Notification settings")}
                head={[tr("رویداد", "Event"), ...PREF_CHANNELS.map((ch) => channelLabels[ch] ?? ch)]}
              >
                {present.map((c) => (
                  <tr key={c}>
                    <th scope="row" className={`${td} text-start font-medium`}>
                      {categoryLabels[c] ?? c}
                    </th>
                    {PREF_CHANNELS.map((ch) => {
                      const r = cell(c, ch);
                      if (!r) return <td key={ch} className={td} />;
                      const label = `${categoryLabels[c]} – ${channelLabels[ch]}`;
                      return (
                        <td key={ch} className={td}>
                          <label className="inline-flex min-h-11 min-w-11 items-center justify-center">
                            <input
                              type="checkbox"
                              aria-label={label}
                              checked={r.enabled && r.available}
                              disabled={!r.available || saving !== null}
                              onChange={(e) => void toggle(c, ch, e.target.checked)}
                            />
                          </label>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </Table>
            );
          }}
        </Loading>
        {prefs.kind === "ok" && prefs.data.some((r) => !r.available) ? (
          <p className="text-xs text-text-muted">
            {tr(
              "گزینه‌های غیرفعال روی این سرور راه‌اندازی نشده‌اند.",
              "Disabled options are not set up on this server.",
            )}
          </p>
        ) : null}
        <PushDevices tenantId={tenantId} />
      </div>
    </Card>
  );
}

function PushDevices({ tenantId }: { tenantId: string }) {
  const [config] = useLoad<PushConfig>(useCallback(() => notify.pushConfig(tenantId), [tenantId]));
  const [devices, reload] = useLoad<PushSubscription[]>(useCallback(() => notify.pushSubscriptions(tenantId), [tenantId]));
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  if (config.kind !== "ok" || !config.data.enabled) return null;

  async function enable() {
    setBusy(true);
    setNotice(null);
    try {
      const sub = await enablePush(tenantId, browserLabel());
      if (sub === null) {
        setNotice({
          tone: "danger",
          text: tr("اجازه نمایش اعلان داده نشد. از تنظیمات مرورگر آن را فعال کنید.", "Notifications were not allowed. Turn them on in the browser settings."),
        });
      } else {
        setNotice({ tone: "success", text: tr("اعلان مرورگر برای این دستگاه فعال شد.", "Browser notifications are on for this device.") });
      }
      await reload();
    } catch (err) {
      setNotice({
        tone: "danger",
        text: err instanceof Error && err.message === "push_unavailable" ? tr("این مرورگر از اعلان پشتیبانی نمی‌کند.", "This browser does not support notifications.") : errorText(err),
      });
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setBusy(true);
    try {
      await notify.unsubscribePush(tenantId, id);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={tr("دستگاه‌های دریافت اعلان", "Devices that get push")} className="flex flex-col gap-2">
      <h3 className="text-sm font-bold">{tr("اعلان مرورگر", "Browser notifications")}</h3>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {pushSupported() ? (
        <div>
          <Button onClick={() => void enable()} busy={busy}>
            {tr("فعال‌سازی روی این دستگاه", "Turn on for this device")}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-text-muted">{tr("این مرورگر از اعلان پشتیبانی نمی‌کند.", "This browser does not support notifications.")}</p>
      )}
      <Loading state={devices} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-col gap-1 text-sm">
            {list.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] bg-surface-muted px-3 py-1">
                <span>
                  {d.label}{" "}
                  <span className="text-xs text-text-muted">
                    {d.last_success_at
                      ? tr(`آخرین اعلان: ${formatJalaliDateTime(d.last_success_at)}`, `Last delivered: ${formatJalaliDateTime(d.last_success_at)}`)
                      : tr(`ثبت: ${formatJalaliDateTime(d.created_at)}`, `Added: ${formatJalaliDateTime(d.created_at)}`)}
                  </span>
                </span>
                <Button variant="ghost" onClick={() => void remove(d.id)} disabled={busy}>
                  {tr("حذف", "Remove")}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </section>
  );
}

/** A short name for this browser, so the person can tell devices apart; no fingerprinting. */
function browserLabel(): string {
  const ua = navigator.userAgent;
  const browser = /Edg\//.test(ua) ? "Edge" : /Firefox\//.test(ua) ? "Firefox" : /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "Browser";
  const os = /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iOS" : /Windows/.test(ua) ? "Windows" : /Mac OS X/.test(ua) ? "macOS" : /Linux/.test(ua) ? "Linux" : "";
  return os ? `${browser} · ${os}` : browser;
}
