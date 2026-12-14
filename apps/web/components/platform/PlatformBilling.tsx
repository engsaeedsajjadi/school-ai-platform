"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateTimeField } from "@/components/JalaliDate";
import {
  COST_CATEGORIES,
  formatMoney,
  platformBilling,
  toMinor,
  type Cost,
  type CostCategory,
  type Page,
  type Payment,
  type Plan,
  type PlatformStatus,
  type Report,
  type Settings,
} from "@/lib/billing";
import { formatGregorianMonthSpan, formatJalaliDateTime, recentGregorianMonths, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { paymentStatusLabels, planName, providerLabels, subscriptionStatusLabels } from "../billing/labels";
import { Loading, Table, td, useLoad } from "../tenant/shared";
import { Badge, Button, Card, Field, Select } from "../ui";
import { Check, invalidInput, n, pct, Stat, useAct } from "./common";
import { FeedbackAdmin, LeadsAdmin } from "./LeadsAdmin";
import { PlansAdmin } from "./PlansAdmin";
import { TenantsBillingAdmin } from "./TenantsBillingAdmin";

const costLabels: Record<CostCategory, () => string> = {
  hosting: () => tr("میزبانی", "Hosting"),
  storage: () => tr("ذخیره‌سازی", "Storage"),
  ai: () => tr("هوش مصنوعی", "AI"),
  live: () => tr("کلاس زنده", "Live classes"),
  sms: () => tr("پیامک", "SMS"),
  email: () => tr("ایمیل", "Email"),
  other: () => tr("سایر", "Other"),
};

const money = (m: Record<string, number>) => {
  const parts = Object.entries(m).map(([cur, v]) => formatMoney(v, cur));
  return parts.length ? parts.join(tr("، ", ", ")) : "—";
};
const num = (v: unknown) => (typeof v === "number" ? v : 0);
const str = (v: unknown) => (typeof v === "string" ? v : "");

/** First day of the month, a year back, to today: the API's own default range. */
function defaultRange(): { start: string; end: string } {
  const now = new Date();
  const start = new Date(Date.UTC(now.getUTCFullYear() - 1, now.getUTCMonth(), 1));
  return { start: start.toISOString().slice(0, 10), end: now.toISOString().slice(0, 10) };
}

function ReportsView() {
  const [range, setRange] = useState(defaultRange);
  const [applied, setApplied] = useState(range);
  const fetchReport = useCallback(
    () => platformBilling.report(new Date(`${applied.start}T00:00:00Z`).toISOString(), new Date(`${applied.end}T23:59:59Z`).toISOString()),
    [applied],
  );
  const [report] = useLoad<Report>(fetchReport);

  return (
    <Card title={tr("گزارش‌های تجاری", "Business reports")}>
      <div className="flex flex-col gap-4">
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            setApplied(range);
          }}
        >
          <JalaliDateTimeField id="report-start" label={tr("از", "From")} value={range.start} onChange={(v) => setRange({ ...range, start: v })} withTime={false} />
          <JalaliDateTimeField id="report-end" label={tr("تا", "To")} value={range.end} onChange={(v) => setRange({ ...range, end: v })} withTime={false} />
          <Button type="submit" variant="ghost">{tr("نمایش", "Show")}</Button>
        </form>
        <Loading state={report}>
          {(r) => (
            <div className="flex flex-col gap-5">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Stat label={tr("درآمد ماهانه تکرارشونده (MRR)", "Monthly recurring revenue")} value={money(r.mrr)} />
                <Stat label={tr("درآمد سالانه (ARR)", "Annual run rate")} value={money(r.arr)} />
                <Stat label={tr("بدهی باز", "Open debt")} value={money(r.open_debt)} />
                <Stat label={tr("تبدیل دوره آزمایشی", "Trial conversion")} value={pct(r.trial_conversion.rate)} />
                <Stat label={tr("نرخ تمدید", "Renewal rate")} value={pct(r.renewal.rate)} />
                <Stat label={tr("نرخ ریزش", "Churn rate")} value={pct(r.churn.rate)} />
                {Object.entries(r.subscriptions_by_status).map(([s, c]) => (
                  <Stat key={s} label={`${tr("اشتراک", "Subscriptions")}: ${subscriptionStatusLabels[s] ?? s}`} value={n(c)} />
                ))}
              </div>

              <section aria-label={tr("درآمد ماهانه", "Revenue by month")} className="flex flex-col gap-2">
                <h3 className="text-sm font-bold">{tr("درآمد و هزینه ماهانه", "Revenue and costs by month")}</h3>
                <Table caption={tr("درآمد ماهانه", "Revenue by month")} head={[tr("ماه", "Month"), tr("درآمد", "Revenue"), tr("هزینه", "Cost"), tr("حاشیه", "Margin")]}>
                  {mergeMonths(r).map((m) => (
                    <tr key={`${m.month}-${m.currency}`}>
                      <td className={td}>{formatGregorianMonthSpan(m.month)}</td>
                      <td className={td}>{formatMoney(m.revenue, m.currency)}</td>
                      <td className={td}>{m.cost === null ? "—" : formatMoney(m.cost, m.currency)}</td>
                      <td className={td}>{m.cost === null ? "—" : formatMoney(m.revenue - m.cost, m.currency)}</td>
                    </tr>
                  ))}
                </Table>
              </section>

              <section aria-label={tr("درآمد سالانه", "Revenue by year")} className="flex flex-col gap-2">
                <h3 className="text-sm font-bold">{tr("درآمد سالانه", "Revenue by year")}</h3>
                <ul className="flex flex-wrap gap-3 text-sm">
                  {r.revenue_by_year.map((y) => (
                    <li key={`${String(y.year)}-${str(y.currency)}`}>
                      {toPersianDigits(num(y.year))}: {formatMoney(num(y.amount_minor), str(y.currency))}
                    </li>
                  ))}
                </ul>
              </section>

              <section aria-label={tr("درآمد هر سازمان", "Revenue by tenant")} className="flex flex-col gap-2">
                <h3 className="text-sm font-bold">{tr("درآمد هر سازمان", "Revenue by tenant")}</h3>
                <Table caption={tr("درآمد هر سازمان", "Revenue by tenant")} head={[tr("سازمان", "Tenant"), tr("درآمد", "Revenue")]}>
                  {r.revenue_by_tenant.map((t) => (
                    <tr key={`${str(t.tenant_id)}-${str(t.currency)}`}>
                      <td className={td}>{str(t.tenant)}</td>
                      <td className={td}>{formatMoney(num(t.amount_minor), str(t.currency))}</td>
                    </tr>
                  ))}
                </Table>
              </section>

              <section aria-label={tr("پلن‌ها", "Plans")} className="flex flex-col gap-2">
                <h3 className="text-sm font-bold">{tr("اشتراک‌ها بر اساس پلن", "Subscriptions by plan")}</h3>
                <Table caption={tr("اشتراک‌ها بر اساس پلن", "Subscriptions by plan")} head={[tr("پلن", "Plan"), tr("فعال", "Active"), tr("آزمایشی", "Trial")]}>
                  {r.subscriptions_by_plan.map((p) => (
                    <tr key={str(p.plan)}>
                      <td className={td}>{str(p.name)}</td>
                      <td className={td}>{n(p.active)}</td>
                      <td className={td}>{n(p.trialing)}</td>
                    </tr>
                  ))}
                </Table>
              </section>

              <section aria-label={tr("مصرف", "Usage")} className="flex flex-col gap-2">
                <h3 className="text-sm font-bold">{tr("مصرف هوش مصنوعی و کلاس زنده", "AI and live class usage")}</h3>
                <Table caption={tr("مصرف هر سازمان", "Usage by tenant")} head={[tr("سازمان", "Tenant"), tr("درخواست AI", "AI requests"), tr("توکن", "Tokens"), tr("هزینه AI (دلار)", "AI cost (USD)"), tr("کلاس زنده", "Live classes")]}>
                  {r.usage_by_tenant.map((u) => (
                    <tr key={str(u.tenant_id)}>
                      <td className={td}>{str(u.tenant)}</td>
                      <td className={td}>{n(u.ai_requests)}</td>
                      <td className={td}>{n(u.ai_tokens)}</td>
                      <td className={td} dir="ltr">{toPersianDigits(str(u.ai_cost_usd))}</td>
                      <td className={td}>{n(u.live_sessions)}</td>
                    </tr>
                  ))}
                </Table>
              </section>

              <section aria-label={tr("درخواست‌ها", "Leads")} className="flex flex-wrap gap-3">
                {Object.entries(r.leads).map(([kind, v]) => {
                  const row = (v ?? {}) as Record<string, unknown>;
                  return (
                    <Stat
                      key={kind}
                      label={kind === "demo" ? tr("درخواست دمو (تأییدشده)", "Demo requests (approved)") : tr("ثبت‌نام (تأییدشده)", "Signups (approved)")}
                      value={`${n(row.total)} (${pct(row.approval_rate)})`}
                    />
                  );
                })}
              </section>
            </div>
          )}
        </Loading>
      </div>
    </Card>
  );
}

function mergeMonths(r: Report): { month: string; currency: string; revenue: number; cost: number | null }[] {
  const out = new Map<string, { month: string; currency: string; revenue: number; cost: number | null }>();
  for (const m of r.revenue_by_month) {
    const k = `${str(m.month)}|${str(m.currency)}`;
    out.set(k, { month: str(m.month), currency: str(m.currency), revenue: num(m.amount_minor), cost: null });
  }
  for (const c of r.costs_by_month) {
    const k = `${str(c.month)}|${str(c.currency)}`;
    const cur = out.get(k) ?? { month: str(c.month), currency: str(c.currency), revenue: num(c.revenue_minor), cost: null };
    cur.cost = num(c.cost_minor);
    out.set(k, cur);
  }
  return [...out.values()].sort((a, b) => b.month.localeCompare(a.month));
}

function CostsView({ canManage }: { canManage: boolean }) {
  const fetchCosts = useCallback(() => platformBilling.costs(), []);
  const [costs, reload] = useLoad<Cost[]>(fetchCosts);
  const { busy, act, notice } = useAct(reload);
  const [form, setForm] = useState({ month: new Date().toISOString().slice(0, 7), category: "hosting" as CostCategory, amount: "", currency: "IRR", note: "" });

  function submit(e: FormEvent) {
    e.preventDefault();
    const currency = form.currency.trim().toUpperCase();
    const amount = toMinor(form.amount, currency);
    void act("add", async () => {
      if (!/^\d{4}-\d{2}$/.test(form.month) || !Number.isFinite(amount) || amount <= 0) throw invalidInput();
      await platformBilling.addCost({ month: `${form.month}-01`, category: form.category, amount_minor: amount, currency, note: form.note.trim() });
      setForm({ ...form, amount: "", note: "" });
      return tr("هزینه ثبت شد.", "Cost recorded.");
    });
  }

  return (
    <Card title={tr("هزینه زیرساخت", "Infrastructure costs")}>
      <div className="flex flex-col gap-3">
        {notice}
        {canManage ? (
          <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[14rem_10rem_1fr_6rem] sm:items-end" aria-label={tr("ثبت هزینه", "Record a cost")}>
            <Select id="cost-month" label={tr("ماه", "Month")} value={form.month} onChange={(e) => setForm({ ...form, month: e.target.value })}>
              {recentGregorianMonths(24).map((m) => (
                <option key={m} value={m}>
                  {formatGregorianMonthSpan(m)}
                </option>
              ))}
            </Select>
            <Select id="cost-category" label={tr("دسته", "Category")} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value as CostCategory })}>
              {COST_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {costLabels[c]()}
                </option>
              ))}
            </Select>
            <Field id="cost-amount" label={tr("مبلغ", "Amount")} dir="ltr" inputMode="decimal" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
            <Field id="cost-currency" label={tr("ارز", "Currency")} dir="ltr" value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })} />
            <div className="sm:col-span-3">
              <Field id="cost-note" label={tr("شرح", "Note")} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
            </div>
            <Button type="submit" busy={busy === "add"}>{tr("ثبت", "Add")}</Button>
          </form>
        ) : null}
        <Loading state={costs} empty={(d) => d.length === 0}>
          {(list) => (
            <Table caption={tr("هزینه‌ها", "Costs")} head={[tr("ماه", "Month"), tr("دسته", "Category"), tr("مبلغ", "Amount"), tr("شرح", "Note"), ""]}>
              {list.map((c) => (
                <tr key={c.id}>
                  <td className={td}>{formatGregorianMonthSpan(c.month)}</td>
                  <td className={td}>{costLabels[c.category]?.() ?? c.category}</td>
                  <td className={td}>{formatMoney(c.amount_minor, c.currency)}</td>
                  <td className={td}>{c.note}</td>
                  <td className={td}>
                    {canManage ? (
                      <Button variant="ghost" busy={busy === c.id} onClick={() => act(c.id, async () => (await platformBilling.deleteCost(c.id), tr("حذف شد.", "Deleted.")))}>
                        {tr("حذف", "Delete")}
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </div>
    </Card>
  );
}

const PROVIDERS = ["manual", "stripe", "zarinpal"] as const;

function SettingsView({ canManage }: { canManage: boolean }) {
  const fetchSettings = useCallback(() => platformBilling.settings(), []);
  const [settings, reload] = useLoad<Settings>(fetchSettings);
  const fetchPlans = useCallback(() => platformBilling.plans(), []);
  const [plans] = useLoad<Plan[]>(fetchPlans);
  const [draft, setDraft] = useState<Record<string, unknown> | null>(null);
  const { busy, act, notice } = useAct(async () => {
    setDraft(null);
    await reload();
  });

  return (
    <Card title={tr("تنظیمات پرداخت و صورت‌حساب", "Billing settings")}>
      <Loading state={settings}>
        {(s) => {
          const v = draft ?? s.values;
          const set = (k: string, val: unknown) => setDraft({ ...v, [k]: val });
          const providers = Array.isArray(v.enabled_providers) ? (v.enabled_providers as string[]) : [];
          return (
            <form
              className="flex flex-col gap-4"
              onSubmit={(e) => {
                e.preventDefault();
                void act("save", async () => (await platformBilling.saveSettings(v), tr("تنظیمات ذخیره شد.", "Settings saved.")));
              }}
            >
              {notice}
              <div className="grid gap-3 sm:grid-cols-2">
                <Select id="set-default-plan" label={tr("پلن پیش‌فرض سازمان بدون اشتراک", "Plan of a tenant with no subscription")} disabled={!canManage} value={str(v.default_plan_code)} onChange={(e) => set("default_plan_code", e.target.value || null)}>
                  <option value="">{tr("بدون پلن (نامحدود)", "No plan (no limits)")}</option>
                  {(plans.kind === "ok" ? plans.data : []).map((p) => (
                    <option key={p.code} value={p.code}>
                      {planName(p)}
                    </option>
                  ))}
                </Select>
                <Field id="set-prefix" label={tr("پیشوند شماره صورت‌حساب", "Invoice number prefix")} dir="ltr" disabled={!canManage} value={str(v.invoice_prefix)} onChange={(e) => set("invoice_prefix", e.target.value)} />
                <Field id="set-due" label={tr("مهلت پرداخت صورت‌حساب (روز)", "Invoice due after (days)")} inputMode="numeric" disabled={!canManage} value={String(v.invoice_due_days ?? "")} onChange={(e) => set("invoice_due_days", Number(e.target.value))} />
                <Field id="set-grace" label={tr("مهلت پیش از تعلیق (روز)", "Grace before suspension (days)")} inputMode="numeric" disabled={!canManage} value={String(v.grace_days ?? "")} onChange={(e) => set("grace_days", Number(e.target.value))} />
                <Field id="set-tax" label={tr("مالیات (در هزار)", "Tax (per thousand)")} inputMode="numeric" disabled={!canManage} hint={tr("مثلاً ۱۰۰ یعنی ۱۰٪", "For example 100 means 10%")} value={String(v.tax_rate_permille ?? "")} onChange={(e) => set("tax_rate_permille", Number(e.target.value))} />
                <Field id="set-support" label={tr("ایمیل پشتیبانی", "Support email")} type="email" dir="ltr" disabled={!canManage} value={str(v.support_email)} onChange={(e) => set("support_email", e.target.value)} />
                <Field id="set-seller" label={tr("نام فروشنده روی صورت‌حساب", "Seller name on invoices")} disabled={!canManage} value={str(v.seller_name)} onChange={(e) => set("seller_name", e.target.value)} />
                <Field id="set-seller-details" label={tr("نشانی و شناسه مالیاتی فروشنده", "Seller address and tax id")} disabled={!canManage} value={str(v.seller_details)} onChange={(e) => set("seller_details", e.target.value)} />
              </div>
              <fieldset className="flex flex-col gap-1">
                <legend className="text-sm font-bold">{tr("روش‌های پرداخت فعال", "Enabled payment methods")}</legend>
                {PROVIDERS.map((p) => (
                  <Check
                    key={p}
                    id={`set-provider-${p}`}
                    label={`${providerLabels[p]}${p === "manual" || s.configured_providers.includes(p) ? "" : ` (${tr("کلید روی سرور تنظیم نشده", "key not set on the server")})`}`}
                    checked={providers.includes(p)}
                    onChange={(on) => canManage && set("enabled_providers", on ? [...providers, p] : providers.filter((x) => x !== p))}
                  />
                ))}
              </fieldset>
              {canManage ? (
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" busy={busy === "save"} disabled={!draft}>{tr("ذخیره", "Save")}</Button>
                  <Button type="button" variant="ghost" busy={busy === "sweep"} onClick={() => act("sweep", async () => {
                    const r = await platformBilling.sweep();
                    const total = Object.values(r).reduce((a, b) => a + b, 0);
                    return tr(`بررسی اشتراک‌ها انجام شد (${n(total)} تغییر).`, `Subscriptions checked (${total} changes).`);
                  })}>
                    {tr("بررسی اشتراک‌ها اکنون", "Check subscriptions now")}
                  </Button>
                </div>
              ) : null}
            </form>
          );
        }}
      </Loading>
    </Card>
  );
}

function StatusView() {
  const fetchStatus = useCallback(() => platformBilling.status(), []);
  const [status] = useLoad<PlatformStatus>(fetchStatus);
  const [offset, setOffset] = useState(0);
  const fetchPayments = useCallback(() => platformBilling.payments({ offset }), [offset]);
  const [payments] = useLoad<Page<Payment>>(fetchPayments);
  return (
    <>
      <Card title={tr("وضعیت سرویس‌ها", "Service status")}>
        <Loading state={status}>
          {(s) => (
            <div className="flex flex-col gap-3 text-sm">
              <ul className="grid gap-2 sm:grid-cols-2">
                {s.services.map((x) => (
                  <li key={x.name} className="flex items-center justify-between gap-2 rounded-[var(--radius-md)] bg-surface-muted px-3 py-2">
                    <span dir="ltr">{x.name}</span>
                    <Badge tone={x.ok ? "success" : "danger"}>{x.ok ? tr("سالم", "OK") : tr("مشکل", "Problem")}</Badge>
                  </li>
                ))}
              </ul>
              <p>
                {tr("حالت پرداخت:", "Billing mode:")} <span dir="ltr">{s.billing_mode}</span>
              </p>
              <p>
                {tr("کارهای ناموفق در ۲۴ ساعت اخیر:", "Failed jobs in the last 24 hours:")} {n(s.failed_jobs_24h)}
              </p>
              <p className="text-text-muted">{s.client_errors_note}</p>
            </div>
          )}
        </Loading>
      </Card>
      <Card title={tr("همه پرداخت‌ها", "All payments")}>
        <Loading state={payments} empty={(d) => d.items.length === 0}>
          {(page) => (
            <>
              <Table caption={tr("پرداخت‌ها", "Payments")} head={[tr("زمان", "When"), tr("روش", "Method"), tr("مبلغ", "Amount"), tr("وضعیت", "Status")]}>
                {page.items.map((p) => (
                  <tr key={p.id}>
                    <td className={td}>{formatJalaliDateTime(p.created_at)}</td>
                    <td className={td}>{providerLabels[p.provider] ?? p.provider}</td>
                    <td className={td}>{formatMoney(p.amount_minor, p.currency)}</td>
                    <td className={td}>
                      {paymentStatusLabels[p.status]}
                      {p.failure_code ? <span dir="ltr" className="ms-1 text-xs text-text-muted">{p.failure_code}</span> : null}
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
      </Card>
    </>
  );
}

type Tab = "reports" | "tenants" | "plans" | "leads" | "settings" | "status";

export function PlatformBilling({ canManage }: { canManage: boolean }) {
  const [tab, setTab] = useState<Tab>("reports");
  const tabs: { key: Tab; label: string }[] = [
    { key: "reports", label: tr("گزارش‌ها", "Reports") },
    { key: "tenants", label: tr("سازمان‌ها", "Tenants") },
    { key: "plans", label: tr("پلن‌ها", "Plans") },
    { key: "leads", label: tr("درخواست‌ها و بازخورد", "Leads and feedback") },
    { key: "settings", label: tr("تنظیمات و هزینه‌ها", "Settings and costs") },
    { key: "status", label: tr("وضعیت و پرداخت‌ها", "Status and payments") },
  ];
  return (
    <div className="flex flex-col gap-5">
      <div role="tablist" aria-label={tr("بخش‌های مدیریت پلتفرم", "Platform admin sections")} className="flex flex-wrap gap-2">
        {tabs.map((t) => (
          <button
            key={t.key}
            role="tab"
            type="button"
            id={`tab-${t.key}`}
            aria-selected={tab === t.key}
            aria-controls={`panel-${t.key}`}
            onClick={() => setTab(t.key)}
            className={`min-h-11 rounded-[var(--radius-md)] px-4 text-sm font-semibold ${tab === t.key ? "bg-primary text-on-primary" : "border border-border hover:bg-surface-muted"}`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="flex flex-col gap-5">
        {tab === "reports" ? <ReportsView /> : null}
        {tab === "tenants" ? <TenantsBillingAdmin canManage={canManage} /> : null}
        {tab === "plans" ? <PlansAdmin canManage={canManage} /> : null}
        {tab === "leads" ? (
          <>
            <LeadsAdmin canManage={canManage} />
            <FeedbackAdmin canManage={canManage} />
          </>
        ) : null}
        {tab === "settings" ? (
          <>
            <SettingsView canManage={canManage} />
            <CostsView canManage={canManage} />
          </>
        ) : null}
        {tab === "status" ? <StatusView /> : null}
      </div>
    </div>
  );
}
