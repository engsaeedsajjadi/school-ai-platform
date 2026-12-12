"use client";

import { useCallback, useState } from "react";

import { platformBilling, type Feedback, type Lead, type Page, type Plan } from "@/lib/billing";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { leadStatusLabels, planName } from "../billing/labels";
import { Loading, useLoad } from "../tenant/shared";
import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { n, TextArea, useAct } from "./common";

const feedbackCategory: Record<string, () => string> = {
  idea: () => tr("پیشنهاد", "Idea"),
  problem: () => tr("مشکل", "Problem"),
  praise: () => tr("تشکر", "Praise"),
  other: () => tr("سایر", "Other"),
};

function slugify(name: string): string {
  const s = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 63);
  return s.length >= 3 ? s : "";
}

function LeadCard({ lead, plans, canManage, onDone }: { lead: Lead; plans: Plan[]; canManage: boolean; onDone: (result: string) => Promise<void> }) {
  const { busy, act, notice } = useAct(onDone, { quietSuccess: true });
  const [note, setNote] = useState(lead.admin_note);
  const [approving, setApproving] = useState(false);
  const [form, setForm] = useState({
    tenant_name: lead.organization_name,
    tenant_slug: lead.desired_slug ?? slugify(lead.organization_name),
    plan_code: lead.plan_code ?? plans.find((p) => p.active && p.trial_days > 0)?.code ?? plans[0]?.code ?? "",
    password: "",
  });
  const open = lead.status === "new" || lead.status === "contacted";

  return (
    <li className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-border p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold">{lead.organization_name}</span>
        <span className="flex gap-1">
          <Badge>{lead.kind === "demo" ? tr("درخواست دمو", "Demo request") : tr("ثبت‌نام مدرسه", "School signup")}</Badge>
          <Badge tone={lead.status === "approved" ? "success" : lead.status === "rejected" ? "danger" : "neutral"}>{leadStatusLabels[lead.status]}</Badge>
        </span>
      </div>
      <dl className="grid gap-1 sm:grid-cols-[9rem_1fr]">
        <dt className="text-text-muted">{tr("نام رابط", "Contact")}</dt>
        <dd>
          {lead.contact_name}
          {lead.role ? ` (${lead.role})` : ""}
        </dd>
        <dt className="text-text-muted">{tr("ایمیل", "Email")}</dt>
        <dd dir="ltr" className="text-start">{lead.email}</dd>
        {lead.phone ? (
          <>
            <dt className="text-text-muted">{tr("تلفن", "Phone")}</dt>
            <dd dir="ltr" className="text-start">{lead.phone}</dd>
          </>
        ) : null}
        {lead.student_count ? (
          <>
            <dt className="text-text-muted">{tr("تعداد دانش‌آموز", "Students")}</dt>
            <dd>{n(lead.student_count)}</dd>
          </>
        ) : null}
        {lead.city ? (
          <>
            <dt className="text-text-muted">{tr("شهر", "City")}</dt>
            <dd>{lead.city}</dd>
          </>
        ) : null}
        <dt className="text-text-muted">{tr("زمان", "Received")}</dt>
        <dd>{formatJalaliDateTime(lead.created_at)}</dd>
      </dl>
      {lead.message ? <p className="whitespace-pre-wrap rounded-[var(--radius-md)] bg-surface-muted p-2">{lead.message}</p> : null}
      {notice}
      {canManage && open ? (
        <>
          <TextArea id={`lead-note-${lead.id}`} label={tr("یادداشت داخلی", "Internal note")} rows={2} value={note} onChange={setNote} />
          <div className="flex flex-wrap gap-2">
            <Button variant="ghost" busy={busy === "contacted"} onClick={() => act("contacted", async () => (await platformBilling.updateLead(lead.id, { status: "contacted", admin_note: note }), tr("ثبت شد.", "Saved.")))}>
              {tr("پیگیری شد", "Mark contacted")}
            </Button>
            <Button variant="ghost" busy={busy === "rejected"} onClick={() => act("rejected", async () => (await platformBilling.updateLead(lead.id, { status: "rejected", admin_note: note }), tr("درخواست رد شد.", "Request rejected.")))}>
              {tr("رد", "Reject")}
            </Button>
            <Button onClick={() => setApproving((v) => !v)}>{tr("ساخت سازمان", "Create the tenant")}</Button>
          </div>
          {approving ? (
            <form
              className="grid gap-3 rounded-[var(--radius-md)] bg-surface-muted p-3 sm:grid-cols-2"
              onSubmit={(e) => {
                e.preventDefault();
                void act("approve", async () => {
                  const r = await platformBilling.approveLead(lead.id, {
                    tenant_name: form.tenant_name.trim(),
                    tenant_slug: form.tenant_slug.trim(),
                    plan_code: form.plan_code,
                    owner_initial_password: form.password ? form.password : null,
                    admin_note: note,
                  });
                  return r.owner_created
                    ? tr("سازمان و حساب مالک ساخته شد. رمز موقت را جداگانه و امن به مالک بدهید.", "Tenant and owner account created. Give the owner the temporary password separately and safely.")
                    : tr("سازمان ساخته شد و به حساب موجود مالک وصل شد.", "Tenant created and linked to the owner's existing account.");
                });
              }}
            >
              <Field id={`approve-name-${lead.id}`} label={tr("نام سازمان", "Tenant name")} value={form.tenant_name} onChange={(e) => setForm({ ...form, tenant_name: e.target.value })} />
              <Field id={`approve-slug-${lead.id}`} label={tr("شناسه نشانی", "Slug")} dir="ltr" value={form.tenant_slug} onChange={(e) => setForm({ ...form, tenant_slug: e.target.value })} />
              <Select id={`approve-plan-${lead.id}`} label={tr("پلن", "Plan")} value={form.plan_code} onChange={(e) => setForm({ ...form, plan_code: e.target.value })}>
                {plans
                  .filter((p) => p.active)
                  .map((p) => (
                    <option key={p.code} value={p.code}>
                      {planName(p)}
                    </option>
                  ))}
              </Select>
              <Field
                id={`approve-password-${lead.id}`}
                label={tr("رمز موقت مالک (اگر حساب ندارد)", "Owner's temporary password (if no account)")}
                type="password"
                autoComplete="new-password"
                dir="ltr"
                value={form.password}
                hint={tr("حداقل ۱۲ نویسه؛ مالک در اولین ورود آن را عوض می‌کند.", "At least 12 characters; the owner changes it at first sign-in.")}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
              <div className="sm:col-span-2">
                <Button type="submit" busy={busy === "approve"}>{tr("تأیید و ساخت", "Approve and create")}</Button>
              </div>
            </form>
          ) : null}
        </>
      ) : lead.admin_note ? (
        <p className="text-text-muted">{lead.admin_note}</p>
      ) : null}
    </li>
  );
}

export function LeadsAdmin({ canManage }: { canManage: boolean }) {
  const [status, setStatus] = useState("new");
  const fetchLeads = useCallback(() => platformBilling.leads({ status: status || undefined }), [status]);
  const [leads, reload] = useLoad<Page<Lead>>(fetchLeads);
  const fetchPlans = useCallback(() => platformBilling.plans(), []);
  const [plans] = useLoad<Plan[]>(fetchPlans);
  // A handled request can leave the filtered list, so its result is shown above it.
  const [result, setResult] = useState<string | null>(null);
  const done = useCallback(
    async (text: string) => {
      setResult(text);
      await reload();
    },
    [reload],
  );

  return (
    <Card title={tr("درخواست‌های دمو و ثبت‌نام", "Demo and signup requests")}>
      <div className="flex flex-col gap-3">
        {result ? <Alert tone="success">{result}</Alert> : null}
        <div className="max-w-xs">
          <Select id="lead-status" label={tr("وضعیت", "Status")} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">{tr("همه", "All")}</option>
            {(["new", "contacted", "approved", "rejected"] as const).map((s) => (
              <option key={s} value={s}>
                {leadStatusLabels[s]}
              </option>
            ))}
          </Select>
        </div>
        <Loading state={leads} empty={(d) => d.items.length === 0}>
          {(page) => (
            <ul className="flex flex-col gap-3">
              {page.items.map((l) => (
                <LeadCard key={l.id} lead={l} plans={plans.kind === "ok" ? plans.data : []} canManage={canManage} onDone={done} />
              ))}
            </ul>
          )}
        </Loading>
      </div>
    </Card>
  );
}

export function FeedbackAdmin({ canManage }: { canManage: boolean }) {
  const [showResolved, setShowResolved] = useState(false);
  const fetchFeedback = useCallback(() => platformBilling.feedback({ resolved: showResolved ? undefined : false }), [showResolved]);
  const [items, reload] = useLoad<Page<Feedback>>(fetchFeedback);
  const { busy, act, notice } = useAct(reload);

  return (
    <Card
      title={tr("بازخورد کاربران", "Feedback")}
      actions={
        <Button variant="ghost" onClick={() => setShowResolved((v) => !v)}>
          {showResolved ? tr("فقط باز", "Open only") : tr("همه", "Show all")}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        {notice}
        <Loading state={items} empty={(d) => d.items.length === 0}>
          {(page) => (
            <ul className="flex flex-col gap-2">
              {page.items.map((f) => (
                <li key={f.id} className="flex flex-col gap-1 rounded-[var(--radius-md)] border border-border p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge>{feedbackCategory[f.category]?.() ?? f.category}</Badge>
                    {f.rating ? <span aria-label={tr(`امتیاز ${f.rating} از ۵`, `Rated ${f.rating} of 5`)}>{"★".repeat(f.rating)}</span> : null}
                    <span className="text-text-muted">{formatJalaliDateTime(f.created_at)}</span>
                    {f.page ? <span dir="ltr" className="text-xs text-text-muted">{f.page}</span> : null}
                    {f.resolved ? <Badge tone="success">{tr("بررسی‌شده", "Resolved")}</Badge> : null}
                  </div>
                  <p className="whitespace-pre-wrap">{f.message}</p>
                  {f.email ? <span dir="ltr" className="text-start text-xs text-text-muted">{f.email}</span> : null}
                  {canManage ? (
                    <div>
                      <Button variant="ghost" busy={busy === f.id} onClick={() => act(f.id, async () => (await platformBilling.resolveFeedback(f.id, !f.resolved), tr("ثبت شد.", "Saved.")))}>
                        {f.resolved ? tr("باز کردن دوباره", "Reopen") : tr("بررسی شد", "Mark resolved")}
                      </Button>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </Loading>
      </div>
    </Card>
  );
}
