"use client";

import { useCallback, useState, type FormEvent } from "react";

import { ai, type AIStatus, type Policy, type Usage } from "@/lib/ai";
import { formatJalaliDate, formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { num } from "./AssignmentsSection";
import { Loading, Table, td, useLoad } from "./shared";

function featureLabel(f: string): string {
  switch (f) {
    case "tutor":
      return tr("معلم هوشمند", "Tutor");
    case "draft":
      return tr("پیش‌نویس معلم", "Teacher drafts");
    case "essay_feedback":
      return tr("تصحیح تشریحی", "Essay feedback");
    case "embedding":
      return tr("جست‌وجوی محتوا", "Material search");
    case "ocr":
      return tr("خواندن متن تصویر", "Text from photos");
    case "stt":
      return tr("گفتار به متن", "Speech to text");
    case "tts":
      return tr("متن به گفتار", "Text to speech");
    default:
      return f;
  }
}

function usageStatusLabel(s: string): string {
  switch (s) {
    case "ok":
      return tr("موفق", "Answered");
    case "blocked":
      return tr("مسدود", "Blocked");
    case "error":
      return tr("خطا", "Error");
    case "cached":
      return tr("از حافظه", "Cached");
    case "limited":
      return tr("سقف مصرف", "Over a limit");
    default:
      return s;
  }
}

/**
 * The organization's AI settings and a usage report of counts only (no prompt, answer or who
 * asked what). Needs ai.manage, which only organization owners and admins hold; the API checks.
 */
export function AIAdminSection({ tenantId }: { tenantId: string }) {
  return (
    <Card id="ai-admin" title={tr("تنظیمات هوش مصنوعی", "AI settings")}>
      <div className="flex flex-col gap-6">
        <Providers tenantId={tenantId} />
        <PolicyForm tenantId={tenantId} />
        <UsageReport tenantId={tenantId} />
      </div>
    </Card>
  );
}

function Providers({ tenantId }: { tenantId: string }) {
  const [status] = useLoad<AIStatus>(useCallback(() => ai.status(tenantId), [tenantId]));
  return (
    <Section title={tr("مدل‌های تنظیم‌شده روی سرور", "Models set up on the server")}>
      <Loading state={status}>
        {(s) =>
          s.providers.length === 0 ? (
            <p className="text-sm text-text-muted">
              {tr("هنوز مدلی روی سرور تنظیم نشده است؛ راهنمای docs/operations/AI.md را ببینید.", "No model is set up on the server yet; see docs/operations/AI.md.")}
            </p>
          ) : (
            <Table caption={tr("مدل‌ها", "Models")} head={[tr("نقش", "Role"), tr("ارائه‌دهنده", "Provider"), tr("مدل", "Model"), tr("محل پردازش", "Runs on"), tr("وضعیت", "State")]}>
              {s.providers.map((p) => (
                <tr key={p.slot}>
                  <td className={td}>{p.slot === "primary" ? tr("اصلی", "Primary") : p.slot === "fallback" ? tr("جایگزین", "Fallback") : tr("جست‌وجو", "Search")}</td>
                  <td className={td}>{p.provider}</td>
                  <td className={td} dir="ltr">
                    {p.model}
                  </td>
                  <td className={td}>{p.external ? tr("سرویس بیرونی", "External service") : tr("سرور خود سازمان", "Your own server")}</td>
                  <td className={td}>{p.usable ? <Badge tone="success">{tr("قابل استفاده", "In use")}</Badge> : <Badge>{tr("مجاز نیست", "Not allowed")}</Badge>}</td>
                </tr>
              ))}
            </Table>
          )
        }
      </Loading>
    </Section>
  );
}

function PolicyForm({ tenantId }: { tenantId: string }) {
  const [policy] = useLoad<Policy>(useCallback(() => ai.policy(tenantId), [tenantId]));
  return (
    <Section title={tr("سیاست استفاده", "Usage policy")}>
      {/* The editor keeps the saved policy the server returns; reloading would remount it and
          drop the "saved" message before anyone reads it. */}
      <Loading state={policy}>{(p) => <PolicyEditor tenantId={tenantId} policy={p} />}</Loading>
    </Section>
  );
}

function PolicyEditor({ tenantId, policy }: { tenantId: string; policy: Policy }) {
  const [p, setP] = useState(policy);
  const [budget, setBudget] = useState(policy.monthly_budget_usd ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { busy, notice, run } = useSubmit();

  function check(name: keyof Policy, label: string, help: string) {
    const id = `pol-${name}`;
    return (
      <div className="flex items-start gap-2">
        <input id={id} type="checkbox" className="mt-1 size-4" checked={Boolean(p[name])} onChange={(e) => setP({ ...p, [name]: e.target.checked })} />
        <label htmlFor={id} className="text-sm">
          <span className="font-medium">{label}</span>
          <span className="block text-xs text-text-muted">{help}</span>
        </label>
      </div>
    );
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const age = Number(p.consent_required_under_age);
    const st = Number(p.student_daily_tokens);
    const sf = Number(p.staff_daily_tokens);
    if (!Number.isInteger(age) || age < 0 || age > 25) errs.age = tr("سن بین ۰ و ۲۵ است.", "Age is 0 to 25.");
    if (!Number.isInteger(st) || st < 0) errs.st = tr("عدد صحیح نامنفی وارد کنید.", "Enter a whole number, 0 or more.");
    if (!Number.isInteger(sf) || sf < 0) errs.sf = tr("عدد صحیح نامنفی وارد کنید.", "Enter a whole number, 0 or more.");
    const b = String(budget).trim();
    if (b && !(Number(b) >= 0)) errs.budget = tr("مبلغ معتبر وارد کنید یا خالی بگذارید.", "Enter an amount or leave it empty.");
    setErrors(errs);
    if (Object.keys(errs).length) return;
    await run(async () => {
      const saved = await ai.updatePolicy(tenantId, {
        enabled: p.enabled,
        tutor_enabled: p.tutor_enabled,
        allow_external: p.allow_external,
        block_during_exams: p.block_during_exams,
        consent_required_under_age: age,
        student_daily_tokens: st,
        staff_daily_tokens: sf,
        ...(b ? { monthly_budget_usd: Number(b) } : { clear_budget: true }),
      });
      setP(saved);
      setBudget(saved.monthly_budget_usd ?? "");
      return tr("سیاست ذخیره شد.", "Policy saved.");
    });
  }

  return (
    <form onSubmit={save} noValidate className="flex flex-col gap-3" aria-label={tr("سیاست هوش مصنوعی", "AI policy")}>
      {check("enabled", tr("هوش مصنوعی روشن باشد", "AI is on"), tr("خاموش کردن، معلم هوشمند و دستیار معلم را با هم می‌بندد.", "Turning it off closes both the tutor and the teacher's assistant."))}
      {check("tutor_enabled", tr("معلم هوشمند برای دانش‌آموزان", "AI tutor for students"), tr("دستیار معلم جدا از این گزینه باز می‌ماند.", "The teacher's assistant stays open either way."))}
      {check(
        "allow_external",
        tr("استفاده از سرویس بیرونی مجاز باشد", "Allow an external service"),
        tr(
          "اگر روشن باشد، متن پرسش‌ها پس از حذف ایمیل، تلفن و شناسه‌ها برای ارائه‌دهنده بیرونی فرستاده می‌شود. خاموش یعنی فقط مدل روی سرور خودتان.",
          "When on, questions go to the external provider after emails, phones and ids are removed. Off means only a model on your own server.",
        ),
      )}
      {check("block_during_exams", tr("بستن معلم هوشمند هنگام آزمون", "Close the tutor during exams"), tr("دانش‌آموزی که آزمونش در جریان است، تا پایان آن به معلم هوشمند دسترسی ندارد.", "A student with an exam in progress can't use the tutor until it ends."))}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          id="pol-age"
          inputMode="numeric"
          label={tr("رضایت ولی لازم است برای سن کمتر از", "Guardian consent needed under age")}
          value={String(p.consent_required_under_age)}
          error={errors.age}
          onChange={(e) => setP({ ...p, consent_required_under_age: Number(e.target.value) })}
        />
        <Field
          id="pol-budget"
          inputMode="decimal"
          label={tr("سقف هزینه ماهانه به دلار (خالی یعنی بدون سقف)", "Monthly budget in USD (empty for none)")}
          value={budget}
          error={errors.budget}
          onChange={(e) => setBudget(e.target.value)}
        />
        <Field
          id="pol-st"
          inputMode="numeric"
          label={tr("سهم روزانه هر دانش‌آموز (توکن)", "Daily allowance per student (tokens)")}
          value={String(p.student_daily_tokens)}
          error={errors.st}
          onChange={(e) => setP({ ...p, student_daily_tokens: Number(e.target.value) })}
        />
        <Field
          id="pol-sf"
          inputMode="numeric"
          label={tr("سهم روزانه هر کارمند (توکن)", "Daily allowance per staff member (tokens)")}
          value={String(p.staff_daily_tokens)}
          error={errors.sf}
          onChange={(e) => setP({ ...p, staff_daily_tokens: Number(e.target.value) })}
        />
      </div>
      <p className="text-xs text-text-muted">
        {tr("دانش‌آموزی که سن او ثبت نشده، کم‌سن به حساب می‌آید و رضایت ولی لازم دارد.", "A student whose age isn't recorded is treated as a minor and needs a guardian's consent.")}
        {policy.updated_at ? ` ${tr("آخرین تغییر:", "Last changed:")} ${formatJalaliDateTime(policy.updated_at)}` : null}
      </p>
      <div>
        <Button type="submit" busy={busy}>
          {tr("ذخیره سیاست", "Save policy")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </form>
  );
}

function money(v: string): string {
  return num(Number(v).toFixed(4));
}

function UsageReport({ tenantId }: { tenantId: string }) {
  const [days, setDays] = useState(30);
  const [usage] = useLoad<Usage>(useCallback(() => ai.usage(tenantId, days), [tenantId, days]));
  return (
    <Section title={tr("گزارش مصرف", "Usage report")}>
      <div className="max-w-xs">
        <Select id="usage-days" label={tr("بازه", "Period")} value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
          <option value="7">{tr("۷ روز اخیر", "Last 7 days")}</option>
          <option value="30">{tr("۳۰ روز اخیر", "Last 30 days")}</option>
          <option value="90">{tr("۹۰ روز اخیر", "Last 90 days")}</option>
        </Select>
      </div>
      <Loading state={usage}>
        {(u) => (
          <div className="flex flex-col gap-3">
            <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
              {[
                [tr("درخواست‌ها", "Requests"), num(u.requests)],
                [tr("دانش‌آموزان", "Students"), num(u.learners)],
                [tr("کارمندان", "Staff"), num(u.staff)],
                [tr("هزینه بازه (دلار)", "Period cost (USD)"), money(u.cost_usd)],
                [tr("هزینه این ماه (دلار)", "This month (USD)"), money(u.month_cost_usd)],
                [tr("سقف ماهانه", "Monthly budget"), u.monthly_budget_usd === null ? tr("بدون سقف", "None") : money(u.monthly_budget_usd)],
                [tr("پاسخ با مدل جایگزین", "Answered by fallback"), num(u.fallback_requests)],
                [tr("نیازمند توجه", "Flagged"), num(u.flagged_requests)],
              ].map(([k, v]) => (
                <div key={k} className="rounded-[var(--radius-md)] border border-border p-3">
                  <dt className="text-xs text-text-muted">{k}</dt>
                  <dd className="text-lg font-bold">{v}</dd>
                </div>
              ))}
            </dl>
            <p className="text-xs text-text-muted">
              {tr(
                "این گزارش فقط شمارش است؛ متن پرسش‌ها و پاسخ‌ها و اینکه چه کسی چه پرسیده نمایش داده نمی‌شود. «نیازمند توجه» پیام‌هایی است که نشانه نگرانی درباره سلامت داشت و به جای پاسخ مدل، راهنمای کمک گرفت.",
                "Counts only: no question, answer or who asked what is shown. Flagged messages showed signs of a wellbeing concern and got a help message instead of a model answer.",
              )}
            </p>
            {u.rows.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("در این بازه مصرفی ثبت نشده است.", "No use in this period.")}</p>
            ) : (
              <Table
                caption={tr("مصرف روزانه", "Daily use")}
                head={[tr("روز", "Day"), tr("قابلیت", "Feature"), tr("نتیجه", "Result"), tr("درخواست", "Requests"), tr("توکن ورودی", "Input tokens"), tr("توکن خروجی", "Output tokens"), tr("هزینه", "Cost")]}
              >
                {u.rows.map((r) => (
                  <tr key={`${r.day}-${r.feature}-${r.status}`}>
                    <td className={td}>{formatJalaliDate(r.day)}</td>
                    <td className={td}>{featureLabel(r.feature)}</td>
                    <td className={td}>{usageStatusLabel(r.status)}</td>
                    <td className={td}>{num(r.requests)}</td>
                    <td className={td}>{num(r.input_tokens)}</td>
                    <td className={td}>{num(r.output_tokens)}</td>
                    <td className={td}>{money(r.cost_usd)}</td>
                  </tr>
                ))}
              </Table>
            )}
          </div>
        )}
      </Loading>
    </Section>
  );
}
