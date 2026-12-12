"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import { billing, formatMoney, site, type Invoice, type Overview, type Page, type Payment, type PublicPlan } from "@/lib/billing";
import { formatJalaliDate, formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { Alert, Badge, Button, Card } from "../ui";
import { errorText, Loading, Table, td, useLoad, type Notice } from "../tenant/shared";
import {
  featureLabels,
  invoiceStatusLabels,
  limitLabels,
  limitText,
  paymentStatusLabels,
  planDescription,
  planName,
  priceText,
  providerLabels,
  statusTone,
  subscriptionStatusLabels,
} from "./labels";

/** What the payer sees after a gateway sends them back here (the API decides what happened). */
function returnNotice(payment: string | null): Notice {
  switch (payment) {
    case "succeeded":
      return { tone: "success", text: tr("پرداخت تأیید شد. سپاس!", "Payment confirmed. Thank you!") };
    case "failed":
      return { tone: "danger", text: tr("پرداخت تأیید نشد و مبلغی کسر نشده است؛ دوباره امتحان کنید.", "The payment was not confirmed and nothing was charged; try again.") };
    case "canceled":
      return { tone: "danger", text: tr("پرداخت را لغو کردید. صورت‌حساب همچنان باز است.", "You canceled the payment. The invoice is still open.") };
    case "pending":
    case "return":
      return { tone: "success", text: tr("در حال تأیید پرداخت با درگاه…", "Confirming the payment with the gateway…") };
    default:
      return null;
  }
}

function UsageBar({ used, limit }: { used: number | null; limit: number | null }) {
  if (used === null || limit === null || limit === 0) return null;
  const pct = Math.min(100, Math.round((used / limit) * 100));
  const tone = pct >= 100 ? "bg-danger" : pct >= 80 ? "bg-accent" : "bg-primary";
  return (
    <div className="h-1.5 w-full rounded-full bg-surface-muted" aria-hidden>
      <div className={`h-1.5 rounded-full ${tone}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

const leave = (url: string) => window.location.assign(url);

export function BillingPanel({
  tenantId,
  payment,
  invoiceId,
  navigate = leave,
}: {
  tenantId: string;
  payment: string | null;
  invoiceId: string | null;
  /** Where a checkout address is opened; the browser itself unless a test watches it. */
  navigate?: (url: string) => void;
}) {
  const fetchAccess = useCallback(() => api.tenantAccess(tenantId), [tenantId]);
  const [access] = useLoad(fetchAccess);
  const fetchOverview = useCallback(() => billing.overview(tenantId), [tenantId]);
  const [overview, reloadOverview] = useLoad<Overview>(fetchOverview);
  const fetchPlans = useCallback(() => site.plans(), []);
  const [plans] = useLoad<PublicPlan[]>(fetchPlans);
  const fetchInvoices = useCallback(() => billing.invoices(tenantId), [tenantId]);
  const [invoices, reloadInvoices] = useLoad<Page<Invoice>>(fetchInvoices);
  const fetchPayments = useCallback(() => billing.payments(tenantId), [tenantId]);
  const [payments, reloadPayments] = useLoad<Page<Payment>>(fetchPayments);
  const [notice, setNotice] = useState<Notice>(() => returnNotice(payment));
  const [busy, setBusy] = useState<string | null>(null);

  const reloadAll = useCallback(async () => {
    await Promise.all([reloadOverview(), reloadInvoices(), reloadPayments()]);
  }, [reloadOverview, reloadInvoices, reloadPayments]);

  // A card gateway confirms by webhook, a moment after the payer is back: ask a few times.
  useEffect(() => {
    if (!invoiceId || (payment !== "return" && payment !== "pending")) return;
    let tries = 0;
    let stop = false;
    const tick = async () => {
      if (stop) return;
      try {
        const inv = await billing.invoice(tenantId, invoiceId);
        if (inv.status === "paid") {
          setNotice({ tone: "success", text: tr("پرداخت تأیید شد. سپاس!", "Payment confirmed. Thank you!") });
          await reloadAll();
          return;
        }
      } catch {
        // keep the waiting notice; the next tick or a reload shows the state
      }
      if (++tries < 10) window.setTimeout(() => void tick(), 2000);
      else setNotice({ tone: "danger", text: tr("تأیید پرداخت هنوز نرسیده است. چند دقیقه بعد صفحه را تازه کنید.", "The confirmation has not arrived yet. Refresh in a few minutes.") });
    };
    void tick();
    return () => {
      stop = true;
    };
  }, [invoiceId, payment, tenantId, reloadAll]);

  const canManage = access.kind === "ok" && access.data.permissions.includes("tenant.billing.manage");

  async function act(key: string, fn: () => Promise<string>) {
    setBusy(key);
    setNotice(null);
    try {
      setNotice({ tone: "success", text: await fn() });
      await reloadAll();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(null);
    }
  }

  async function pay(inv: Invoice, provider: string) {
    setBusy(`pay-${inv.id}-${provider}`);
    setNotice(null);
    try {
      const c = await billing.checkout(tenantId, inv.id, provider);
      // The API built this address from the gateway's answer; only an https page is followed.
      if (!c.redirect_url.startsWith("https://")) throw new Error("insecure_redirect");
      navigate(c.redirect_url);
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
      setBusy(null);
    }
  }

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-5 px-4 py-6">
      <h1 className="text-xl font-extrabold">{tr("اشتراک و صورت‌حساب", "Plan and billing")}</h1>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={overview}>
        {(o) =>
          o.mode === "off" ? (
            <Card title={tr("اشتراک", "Subscription")}>
              <p className="text-sm text-text-muted">
                {tr(
                  "این سامانه بدون پلن و پرداخت اجرا می‌شود؛ همه امکانات بدون سقف در دسترس است.",
                  "This platform runs without plans or payments; everything is available without limits.",
                )}
              </p>
            </Card>
          ) : (
            <>
              <Card title={tr("پلن فعلی", "Current plan")}>
                {!o.writable ? (
                  <div className="mb-3">
                    <Alert>{tr("اشتراک معلق است؛ تا پرداخت صورت‌حساب باز، فقط امکان مشاهده دارید.", "The subscription is suspended; you can only read until the open invoice is paid.")}</Alert>
                  </div>
                ) : null}
                {o.plan ? (
                  <div className="flex flex-col gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-lg font-bold">{planName(o.plan)}</span>
                      {o.subscription ? (
                        <Badge tone={statusTone(o.subscription.status)}>{subscriptionStatusLabels[o.subscription.status]}</Badge>
                      ) : (
                        <Badge>{tr("پلن پیش‌فرض", "Default plan")}</Badge>
                      )}
                      <span className="text-sm text-text-muted">{priceText(o.plan)}</span>
                    </div>
                    {o.subscription ? (
                      <dl className="grid gap-1 text-sm sm:grid-cols-[12rem_1fr]">
                        {o.subscription.trial_ends_at && o.subscription.status === "trialing" ? (
                          <>
                            <dt className="text-text-muted">{tr("پایان دوره آزمایشی", "Trial ends")}</dt>
                            <dd>{formatJalaliDate(o.subscription.trial_ends_at)}</dd>
                          </>
                        ) : null}
                        <dt className="text-text-muted">
                          {o.subscription.cancel_at_period_end ? tr("پایان اشتراک", "Ends on") : tr("تمدید بعدی", "Renews on")}
                        </dt>
                        <dd>{formatJalaliDate(o.subscription.current_period_end)}</dd>
                        {o.pending_plan ? (
                          <>
                            <dt className="text-text-muted">{tr("پلن دوره بعد", "Next period's plan")}</dt>
                            <dd>{planName(o.pending_plan)}</dd>
                          </>
                        ) : null}
                      </dl>
                    ) : null}
                    {o.plan.features.length ? (
                      <p className="text-sm text-text-muted">{o.plan.features.map((f) => featureLabels[f] ?? f).join(tr("، ", ", "))}</p>
                    ) : null}
                    {canManage && o.subscription && o.subscription.status !== "canceled" ? (
                      <div className="flex flex-wrap gap-2">
                        {o.subscription.cancel_at_period_end ? (
                          <Button
                            variant="ghost"
                            busy={busy === "resume"}
                            onClick={() => act("resume", async () => (await billing.resume(tenantId), tr("اشتراک ادامه می‌یابد.", "The subscription will continue.")))}
                          >
                            {tr("ادامه اشتراک", "Keep the subscription")}
                          </Button>
                        ) : (
                          <Button
                            variant="ghost"
                            busy={busy === "cancel"}
                            onClick={() => {
                              if (!window.confirm(tr("اشتراک در پایان دوره فعلی لغو شود؟", "Cancel at the end of the current period?"))) return;
                              void act("cancel", async () => (await billing.cancel(tenantId), tr("اشتراک در پایان دوره لغو می‌شود.", "The subscription ends at the period end.")));
                            }}
                          >
                            {tr("لغو در پایان دوره", "Cancel at period end")}
                          </Button>
                        )}
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <p className="text-sm text-text-muted">{tr("سازمان هنوز پلنی ندارد و بدون سقف کار می‌کند.", "The organization has no plan yet and works without limits.")}</p>
                )}
              </Card>

              <Card title={tr("مصرف", "Usage")}>
                <ul className="grid gap-3 sm:grid-cols-2">
                  {o.usage.map((u) => (
                    <li key={u.key} className="flex flex-col gap-1">
                      <div className="flex items-center justify-between gap-2 text-sm">
                        <span>{limitLabels[u.key] ?? u.label}</span>
                        <span className="text-text-muted">
                          {u.used === null ? limitText(u.limit) : `${limitText(u.used)} / ${limitText(u.limit)}`}
                        </span>
                      </div>
                      <UsageBar used={u.used} limit={u.limit} />
                    </li>
                  ))}
                </ul>
              </Card>

              {o.open_invoices.length ? (
                <Card title={tr("صورت‌حساب‌های باز", "Open invoices")}>
                  <ul className="flex flex-col gap-3">
                    {o.open_invoices.map((inv) => (
                      <li key={inv.id} className="flex flex-col gap-2 rounded-[var(--radius-md)] bg-surface-muted p-3 text-sm">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span dir="ltr" className="font-medium">{inv.number}</span>
                          <span className="font-bold">{formatMoney(inv.total_minor - inv.amount_paid_minor, inv.currency)}</span>
                        </div>
                        <span className="text-text-muted">
                          {tr("سررسید:", "Due:")} {formatJalaliDate(inv.due_at)}
                        </span>
                        {canManage ? (
                          <div className="flex flex-wrap gap-2">
                            {o.providers
                              .filter((p) => p !== "manual")
                              .map((p) => (
                                <Button key={p} busy={busy === `pay-${inv.id}-${p}`} onClick={() => void pay(inv, p)}>
                                  {tr("پرداخت با", "Pay with")} {providerLabels[p] ?? p}
                                </Button>
                              ))}
                          </div>
                        ) : null}
                        {o.bank_transfer ? (
                          <p className="text-xs text-text-muted">
                            {tr(
                              `برای پرداخت با حواله بانکی، شماره صورت‌حساب را در شرح حواله بنویسید و رسید را به ${o.support_email || "پشتیبانی"} بفرستید.`,
                              `To pay by bank transfer, put the invoice number in the transfer note and send the receipt to ${o.support_email || "support"}.`,
                            )}
                          </p>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </Card>
              ) : null}

              <Card title={tr("پلن‌ها", "Plans")}>
                <Loading state={plans} empty={(d) => d.length === 0}>
                  {(list) => (
                    <ul className="grid gap-3 md:grid-cols-2">
                      {list.map((p) => {
                        const current = o.plan?.code === p.code && !!o.subscription;
                        return (
                          <li key={p.code} className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-border p-4">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold">{planName(p)}</span>
                              {current ? <Badge tone="success">{tr("پلن شما", "Your plan")}</Badge> : null}
                            </div>
                            <span className="text-sm">{priceText(p)}</span>
                            <p className="text-sm text-text-muted">{planDescription(p)}</p>
                            {canManage && !current && !p.contact_sales ? (
                              <Button
                                variant="ghost"
                                busy={busy === `plan-${p.code}`}
                                onClick={() =>
                                  act(`plan-${p.code}`, async () => {
                                    const live = o.subscription && o.subscription.status !== "canceled";
                                    const r = live ? await billing.change(tenantId, p.code) : await billing.subscribe(tenantId, p.code);
                                    if (r.effective === "period_end") return tr("پلن از دوره بعد عوض می‌شود.", "The plan changes from the next period.");
                                    return r.invoice
                                      ? tr("پلن عوض شد؛ صورت‌حساب آن در بالای صفحه است.", "Plan changed; its invoice is at the top of the page.")
                                      : tr("پلن عوض شد.", "Plan changed.");
                                  })
                                }
                              >
                                {o.subscription && o.subscription.status !== "canceled" ? tr("تغییر به این پلن", "Switch to this plan") : tr("انتخاب این پلن", "Choose this plan")}
                              </Button>
                            ) : null}
                            {p.contact_sales ? (
                              <a href="/demo" className="text-sm text-accent underline">
                                {tr("درخواست مشاوره", "Talk to us")}
                              </a>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </Loading>
              </Card>
            </>
          )
        }
      </Loading>

      <Card title={tr("صورت‌حساب‌ها", "Invoices")}>
        <Loading state={invoices} empty={(d) => d.items.length === 0}>
          {(page) => (
            <Table caption={tr("صورت‌حساب‌ها", "Invoices")} head={[tr("شماره", "Number"), tr("تاریخ", "Date"), tr("مبلغ", "Amount"), tr("وضعیت", "Status")]}>
              {page.items.map((i) => (
                <tr key={i.id}>
                  <td className={td} dir="ltr">{i.number}</td>
                  <td className={td}>{formatJalaliDate(i.created_at)}</td>
                  <td className={td}>{formatMoney(i.total_minor, i.currency)}</td>
                  <td className={td}>
                    <Badge tone={i.status === "paid" ? "success" : i.status === "open" ? "danger" : "neutral"}>{invoiceStatusLabels[i.status]}</Badge>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </Card>

      <Card title={tr("پرداخت‌ها", "Payments")}>
        <Loading state={payments} empty={(d) => d.items.length === 0}>
          {(page) => (
            <Table caption={tr("پرداخت‌ها", "Payments")} head={[tr("زمان", "When"), tr("روش", "Method"), tr("مبلغ", "Amount"), tr("وضعیت", "Status")]}>
              {page.items.map((p) => (
                <tr key={p.id}>
                  <td className={td}>{formatJalaliDateTime(p.created_at)}</td>
                  <td className={td}>{providerLabels[p.provider] ?? p.provider}</td>
                  <td className={td}>
                    {formatMoney(p.amount_minor, p.currency)}
                    {p.refunded_minor ? ` (${tr("بازپرداخت", "refunded")} ${formatMoney(p.refunded_minor, p.currency)})` : ""}
                  </td>
                  <td className={td}>
                    <Badge tone={p.status === "succeeded" ? "success" : p.status === "failed" ? "danger" : "neutral"}>{paymentStatusLabels[p.status]}</Badge>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </Card>
    </main>
  );
}
