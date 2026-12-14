"use client";

import { useCallback, useState } from "react";

import { JalaliDateTimeField } from "@/components/JalaliDate";
import { formatMoney, platformBilling, toMinor, type Invoice, type Page, type Payment, type Plan, type TenantDetail, type TenantRow } from "@/lib/billing";
import { formatJalaliDate, formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";

import {
  invoiceStatusLabels,
  limitLabels,
  limitText,
  paymentStatusLabels,
  planName,
  providerLabels,
  statusTone,
  subscriptionStatusLabels,
} from "../billing/labels";
import { Loading, Table, td, useLoad } from "../tenant/shared";
import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { Check, invalidInput, useAct } from "./common";

function TenantDetailView({ tenantId, plans, canManage, onChanged }: { tenantId: string; plans: Plan[]; canManage: boolean; onChanged: () => Promise<void> }) {
  const fetchDetail = useCallback(() => platformBilling.tenant(tenantId), [tenantId]);
  const [detail, reload] = useLoad<TenantDetail>(fetchDetail);
  const { busy, act, notice } = useAct(async () => {
    await reload();
    await onChanged();
  });
  const [planCode, setPlanCode] = useState("");
  const [allowTrial, setAllowTrial] = useState(false);
  const [reason, setReason] = useState("");
  const [oneOff, setOneOff] = useState({ description: "", amount: "", currency: "IRR" });
  const [manual, setManual] = useState<{ invoice: Invoice | null; reference: string; amount: string; date: string }>({ invoice: null, reference: "", amount: "", date: "" });
  const [refund, setRefund] = useState<{ payment: Payment | null; amount: string; gateway: boolean; reason: string }>({ payment: null, amount: "", gateway: true, reason: "" });

  return (
    <Loading state={detail}>
      {(d) => {
        const sub = d.subscription;
        const live = sub && sub.status !== "canceled";
        return (
          <div className="flex flex-col gap-4 rounded-[var(--radius-md)] border border-border p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-bold">{d.row.tenant_name}</h3>
              <span className="flex flex-wrap gap-1">
                <Badge tone={d.row.tenant_status === "active" ? "success" : "danger"}>
                  {d.row.tenant_status === "active" ? tr("سازمان فعال", "Tenant active") : tr("سازمان معلق", "Tenant suspended")}
                </Badge>
                {sub ? <Badge tone={statusTone(sub.status)}>{subscriptionStatusLabels[sub.status]}</Badge> : <Badge>{tr("بدون اشتراک", "No subscription")}</Badge>}
              </span>
            </div>
            {notice}
            <dl className="grid gap-1 text-sm sm:grid-cols-[12rem_1fr]">
              <dt className="text-text-muted">{tr("پلن", "Plan")}</dt>
              <dd>{d.plan ? planName(d.plan) : "—"}</dd>
              {sub ? (
                <>
                  <dt className="text-text-muted">{tr("پایان دوره", "Period ends")}</dt>
                  <dd>
                    {formatJalaliDate(sub.current_period_end)}
                    {sub.cancel_at_period_end ? ` (${tr("لغو در پایان دوره", "cancels at period end")})` : ""}
                  </dd>
                </>
              ) : null}
              <dt className="text-text-muted">{tr("بدهی باز", "Open balance")}</dt>
              <dd>{d.row.open_due_minor && d.row.currency ? formatMoney(d.row.open_due_minor, d.row.currency) : "—"}</dd>
            </dl>
            <ul className="grid gap-1 text-sm sm:grid-cols-2">
              {d.usage.map((u) => (
                <li key={u.key} className="flex justify-between gap-2">
                  <span className="text-text-muted">{limitLabels[u.key] ?? u.label}</span>
                  <span>{u.used === null ? limitText(u.limit) : `${limitText(u.used)} / ${limitText(u.limit)}`}</span>
                </li>
              ))}
            </ul>

            {canManage ? (
              <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
                <Select id={`sub-plan-${tenantId}`} label={live ? tr("تغییر پلن", "Change plan") : tr("شروع اشتراک", "Start a subscription")} value={planCode} onChange={(e) => setPlanCode(e.target.value)}>
                  <option value="">{tr("انتخاب پلن…", "Choose a plan…")}</option>
                  {plans
                    .filter((p) => p.active)
                    .map((p) => (
                      <option key={p.code} value={p.code}>
                        {planName(p)}
                      </option>
                    ))}
                </Select>
                <Button
                  disabled={!planCode}
                  busy={busy === "plan"}
                  onClick={() =>
                    act("plan", async () => {
                      const r = live ? await platformBilling.change(tenantId, planCode) : await platformBilling.subscribe(tenantId, planCode, allowTrial);
                      return r.effective === "period_end" ? tr("پلن از دوره بعد عوض می‌شود.", "The plan changes from the next period.") : tr("پلن اعمال شد.", "Plan applied.");
                    })
                  }
                >
                  {tr("اعمال", "Apply")}
                </Button>
                {!live ? <Check id={`sub-trial-${tenantId}`} label={tr("با دوره آزمایشی پلن", "With the plan's trial")} checked={allowTrial} onChange={setAllowTrial} /> : null}
              </div>
            ) : null}

            {canManage ? (
              <div className="flex flex-col gap-2">
                <Field id={`tenant-reason-${tenantId}`} label={tr("دلیل (برای تعلیق، فعال‌سازی یا ابطال صورت‌حساب)", "Reason (to suspend, reactivate or void an invoice)")} value={reason} onChange={(e) => setReason(e.target.value)} />
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="ghost"
                    disabled={reason.trim().length < 3}
                    busy={busy === "status"}
                    onClick={() =>
                      act("status", async () => {
                        const next = d.row.tenant_status === "active" ? "suspended" : "active";
                        await platformBilling.setTenantStatus(tenantId, next, reason.trim());
                        setReason("");
                        return next === "suspended" ? tr("سازمان معلق شد.", "Tenant suspended.") : tr("سازمان دوباره فعال شد.", "Tenant reactivated.");
                      })
                    }
                  >
                    {d.row.tenant_status === "active" ? tr("تعلیق سازمان", "Suspend tenant") : tr("فعال‌سازی سازمان", "Reactivate tenant")}
                  </Button>
                  {live ? (
                    <>
                      <Button variant="ghost" busy={busy === "cancel-end"} onClick={() => act("cancel-end", async () => (await platformBilling.cancel(tenantId, true), tr("اشتراک در پایان دوره لغو می‌شود.", "Cancels at the period end.")))}>
                        {tr("لغو در پایان دوره", "Cancel at period end")}
                      </Button>
                      <Button
                        variant="ghost"
                        busy={busy === "cancel-now"}
                        onClick={() => {
                          if (!window.confirm(tr("اشتراک همین حالا لغو شود؟", "End the subscription now?"))) return;
                          void act("cancel-now", async () => (await platformBilling.cancel(tenantId, false), tr("اشتراک لغو شد.", "Subscription ended.")));
                        }}
                      >
                        {tr("لغو فوری", "End now")}
                      </Button>
                    </>
                  ) : null}
                </div>
              </div>
            ) : null}

            <h4 className="text-sm font-bold">{tr("صورت‌حساب‌ها", "Invoices")}</h4>
            {d.invoices.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("صورت‌حسابی نیست.", "No invoices.")}</p>
            ) : (
              <Table caption={tr("صورت‌حساب‌ها", "Invoices")} head={[tr("شماره", "Number"), tr("مبلغ", "Amount"), tr("پرداخت‌شده", "Paid"), tr("وضعیت", "Status"), ""]}>
                {d.invoices.map((i) => (
                  <tr key={i.id}>
                    <td className={td} dir="ltr">{i.number}</td>
                    <td className={td}>{formatMoney(i.total_minor, i.currency)}</td>
                    <td className={td}>{formatMoney(i.amount_paid_minor, i.currency)}</td>
                    <td className={td}>
                      <Badge tone={i.status === "paid" ? "success" : i.status === "open" ? "danger" : "neutral"}>{invoiceStatusLabels[i.status]}</Badge>
                    </td>
                    <td className={td}>
                      {canManage && i.status === "open" ? (
                        <span className="flex flex-wrap gap-1">
                          <Button variant="ghost" onClick={() => setManual({ invoice: i, reference: "", amount: "", date: new Date().toISOString().slice(0, 10) })}>
                            {tr("ثبت حواله", "Record transfer")}
                          </Button>
                          <Button
                            variant="ghost"
                            disabled={reason.trim().length < 3}
                            busy={busy === `void-${i.id}`}
                            onClick={() => act(`void-${i.id}`, async () => (await platformBilling.voidInvoice(i.id, reason.trim()), tr("صورت‌حساب باطل شد.", "Invoice voided.")))}
                          >
                            {tr("ابطال", "Void")}
                          </Button>
                        </span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </Table>
            )}
            {manual.invoice ? (
              <form
                className="grid gap-3 rounded-[var(--radius-md)] bg-surface-muted p-3 sm:grid-cols-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  const inv = manual.invoice!;
                  const amount = toMinor(manual.amount, inv.currency);
                  void act("manual", async () => {
                    if (!Number.isFinite(amount) || amount <= 0) throw invalidInput();
                    await platformBilling.recordPayment(inv.id, { reference: manual.reference.trim(), amount_minor: amount, paid_at: paidAt(manual.date) });
                    setManual({ invoice: null, reference: "", amount: "", date: "" });
                    return tr("پرداخت ثبت شد.", "Payment recorded.");
                  });
                }}
              >
                <Field id="manual-ref" label={tr("شماره پیگیری بانک", "Bank reference")} dir="ltr" value={manual.reference} onChange={(e) => setManual({ ...manual, reference: e.target.value })} />
                <Field id="manual-amount" label={`${tr("مبلغ", "Amount")} (${manual.invoice.currency})`} dir="ltr" inputMode="decimal" value={manual.amount} onChange={(e) => setManual({ ...manual, amount: e.target.value })} />
                <JalaliDateTimeField id="manual-date" label={tr("تاریخ واریز", "Paid on")} value={manual.date} onChange={(v) => setManual({ ...manual, date: v })} withTime={false} />
                <div className="flex gap-2 sm:col-span-3">
                  <Button type="submit" busy={busy === "manual"}>{tr("ثبت پرداخت", "Record payment")}</Button>
                  <Button type="button" variant="ghost" onClick={() => setManual({ invoice: null, reference: "", amount: "", date: "" })}>{tr("انصراف", "Cancel")}</Button>
                </div>
              </form>
            ) : null}

            <h4 className="text-sm font-bold">{tr("پرداخت‌ها", "Payments")}</h4>
            {d.payments.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("پرداختی نیست.", "No payments.")}</p>
            ) : (
              <Table caption={tr("پرداخت‌ها", "Payments")} head={[tr("زمان", "When"), tr("روش", "Method"), tr("مبلغ", "Amount"), tr("وضعیت", "Status"), ""]}>
                {d.payments.map((p) => (
                  <tr key={p.id}>
                    <td className={td}>{formatJalaliDateTime(p.created_at)}</td>
                    <td className={td}>{providerLabels[p.provider] ?? p.provider}</td>
                    <td className={td}>
                      {formatMoney(p.amount_minor, p.currency)}
                      {p.refunded_minor ? ` (−${formatMoney(p.refunded_minor, p.currency)})` : ""}
                    </td>
                    <td className={td}>{paymentStatusLabels[p.status]}</td>
                    <td className={td}>
                      {canManage && p.status === "succeeded" && p.refunded_minor < p.amount_minor ? (
                        <Button variant="ghost" onClick={() => setRefund({ payment: p, amount: "", gateway: p.provider !== "manual", reason: "" })}>
                          {tr("بازپرداخت", "Refund")}
                        </Button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </Table>
            )}
            {refund.payment ? (
              <form
                className="grid gap-3 rounded-[var(--radius-md)] bg-surface-muted p-3 sm:grid-cols-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const p = refund.payment!;
                  const amount = toMinor(refund.amount, p.currency);
                  if (!window.confirm(tr("بازپرداخت انجام شود؟ این کار برگشت‌پذیر نیست.", "Make this refund? It cannot be undone."))) return;
                  void act("refund", async () => {
                    if (!Number.isFinite(amount) || amount <= 0) throw invalidInput();
                    await platformBilling.refund(p.id, { amount_minor: amount, through_gateway: refund.gateway, reason: refund.reason.trim() });
                    setRefund({ payment: null, amount: "", gateway: true, reason: "" });
                    return tr("بازپرداخت ثبت شد.", "Refund recorded.");
                  });
                }}
              >
                <Field id="refund-amount" label={`${tr("مبلغ بازپرداخت", "Refund amount")} (${refund.payment.currency})`} dir="ltr" inputMode="decimal" value={refund.amount} onChange={(e) => setRefund({ ...refund, amount: e.target.value })} />
                <Field id="refund-reason" label={tr("دلیل", "Reason")} value={refund.reason} onChange={(e) => setRefund({ ...refund, reason: e.target.value })} />
                {refund.payment.provider !== "manual" ? (
                  <Check id="refund-gateway" label={tr("بازپرداخت از طریق درگاه (خاموش = ثبت بازپرداخت دستی)", "Through the gateway (off = record a refund made by hand)")} checked={refund.gateway} onChange={(v) => setRefund({ ...refund, gateway: v })} />
                ) : null}
                <div className="flex gap-2 sm:col-span-2">
                  <Button type="submit" busy={busy === "refund"}>{tr("ثبت بازپرداخت", "Refund")}</Button>
                  <Button type="button" variant="ghost" onClick={() => setRefund({ payment: null, amount: "", gateway: true, reason: "" })}>{tr("انصراف", "Cancel")}</Button>
                </div>
              </form>
            ) : null}

            {canManage ? (
              <form
                className="grid gap-3 sm:grid-cols-[1fr_10rem_6rem_auto] sm:items-end"
                aria-label={tr("صورت‌حساب موردی", "One-off invoice")}
                onSubmit={(e) => {
                  e.preventDefault();
                  const currency = oneOff.currency.trim().toUpperCase();
                  const amount = toMinor(oneOff.amount, currency);
                  void act("one-off", async () => {
                    if (!Number.isFinite(amount) || amount <= 0 || !oneOff.description.trim()) throw invalidInput();
                    await platformBilling.invoice(tenantId, { currency, description: oneOff.description.trim(), amount_minor: amount });
                    setOneOff({ description: "", amount: "", currency });
                    return tr("صورت‌حساب صادر شد.", "Invoice issued.");
                  });
                }}
              >
                <Field id="oneoff-desc" label={tr("صورت‌حساب موردی: شرح", "One-off invoice: description")} value={oneOff.description} onChange={(e) => setOneOff({ ...oneOff, description: e.target.value })} />
                <Field id="oneoff-amount" label={tr("مبلغ", "Amount")} dir="ltr" inputMode="decimal" value={oneOff.amount} onChange={(e) => setOneOff({ ...oneOff, amount: e.target.value })} />
                <Field id="oneoff-currency" label={tr("ارز", "Currency")} dir="ltr" value={oneOff.currency} onChange={(e) => setOneOff({ ...oneOff, currency: e.target.value })} />
                <Button type="submit" busy={busy === "one-off"}>{tr("صدور", "Issue")}</Button>
              </form>
            ) : null}
          </div>
        );
      }}
    </Loading>
  );
}

// The day the bank shows, stored at noon UTC so it reads as that day in any zone;
// today's date is capped at now, since the API refuses a time in the future.
export function paidAt(day: string, now: Date = new Date()): string {
  const noon = new Date(`${day}T12:00:00Z`);
  return (noon > now ? now : noon).toISOString();
}

export function TenantsBillingAdmin({ canManage }: { canManage: boolean }) {
  const [offset, setOffset] = useState(0);
  const fetchRows = useCallback(() => platformBilling.tenants(offset), [offset]);
  const [rows, reload] = useLoad<Page<TenantRow>>(fetchRows);
  const fetchPlans = useCallback(() => platformBilling.plans(), []);
  const [plans] = useLoad<Plan[]>(fetchPlans);
  const [selected, setSelected] = useState<string | null>(null);

  return (
    <Card title={tr("سازمان‌ها و اشتراک‌ها", "Tenants and subscriptions")}>
      <div className="flex flex-col gap-4">
        <Loading state={rows} empty={(d) => d.items.length === 0}>
          {(page) => (
            <>
              <Table caption={tr("سازمان‌ها", "Tenants")} head={[tr("سازمان", "Tenant"), tr("پلن", "Plan"), tr("اشتراک", "Subscription"), tr("بدهی", "Due"), ""]}>
                {page.items.map((r) => (
                  <tr key={r.tenant_id} aria-selected={selected === r.tenant_id}>
                    <td className={td}>
                      <span className="font-medium">{r.tenant_name}</span>{" "}
                      {r.tenant_status === "suspended" ? <Badge tone="danger">{tr("معلق", "Suspended")}</Badge> : null}
                    </td>
                    <td className={td} dir="ltr">{r.plan_code ?? "—"}</td>
                    <td className={td}>{r.subscription_status ? <Badge tone={statusTone(r.subscription_status)}>{subscriptionStatusLabels[r.subscription_status]}</Badge> : "—"}</td>
                    <td className={td}>{r.open_due_minor && r.currency ? formatMoney(r.open_due_minor, r.currency) : "—"}</td>
                    <td className={td}>
                      <Button variant="ghost" onClick={() => setSelected(selected === r.tenant_id ? null : r.tenant_id)}>
                        {selected === r.tenant_id ? tr("بستن", "Close") : tr("جزئیات", "Details")}
                      </Button>
                    </td>
                  </tr>
                ))}
              </Table>
              {page.total > page.limit ? (
                <div className="flex gap-2">
                  <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - page.limit))}>{tr("قبلی", "Previous")}</Button>
                  <Button variant="ghost" disabled={offset + page.limit >= page.total} onClick={() => setOffset(offset + page.limit)}>{tr("بعدی", "Next")}</Button>
                </div>
              ) : null}
            </>
          )}
        </Loading>
        {selected ? (
          plans.kind === "ok" ? (
            <TenantDetailView key={selected} tenantId={selected} plans={plans.data} canManage={canManage} onChanged={reload} />
          ) : (
            <Alert>{tr("فهرست پلن‌ها بارگذاری نشد.", "The plan list did not load.")}</Alert>
          )
        ) : null}
      </div>
    </Card>
  );
}
