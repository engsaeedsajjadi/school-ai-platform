"use client";

import Link from "next/link";
import { useCallback, useState, type FormEvent } from "react";

import { site, type FeedbackCategory, type LeadInput, type LeadKind, type PublicPlan } from "@/lib/billing";
import { toLatinDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { planName } from "../billing/labels";
import { Check, TextArea } from "../platform/common";
import { errorText, useLoad } from "../tenant/shared";
import { Alert, Button, Field, Select } from "../ui";
import { PageHeading, SiteShell } from "./SiteShell";

type LeadForm = {
  organization_name: string;
  contact_name: string;
  email: string;
  phone: string;
  role: string;
  student_count: string;
  city: string;
  message: string;
  plan_code: string;
  desired_slug: string;
  website: string;
  consent: boolean;
};
type Errors = Partial<Record<keyof LeadForm, string>>;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const SLUG = /^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$/;

/** Checks the form as the API will, so most mistakes are shown before anything is sent. */
export function validateLead(kind: LeadKind, f: LeadForm): { errors: Errors; body: LeadInput | null } {
  const errors: Errors = {};
  if (f.organization_name.trim().length < 2) errors.organization_name = tr("نام مدرسه یا سازمان را بنویسید.", "Enter the school or organization name.");
  if (f.contact_name.trim().length < 2) errors.contact_name = tr("نام خود را بنویسید.", "Enter your name.");
  if (!EMAIL.test(f.email.trim())) errors.email = tr("ایمیل معتبر نیست.", "Not a valid email.");
  const phone = toLatinDigits(f.phone.trim());
  if (phone && !/^[0-9+()\- ]{6,32}$/.test(phone)) errors.phone = tr("شماره تلفن معتبر نیست.", "Not a valid phone number.");
  const count = toLatinDigits(f.student_count.trim());
  if (count && (!/^\d+$/.test(count) || Number(count) < 1)) errors.student_count = tr("یک عدد بنویسید.", "Enter a number.");
  const slug = f.desired_slug.trim().toLowerCase();
  if (kind === "signup" && slug && !SLUG.test(slug)) errors.desired_slug = tr("حروف کوچک لاتین، رقم و خط تیره؛ دست‌کم ۳ نویسه.", "Lowercase letters, digits and dashes; at least 3 characters.");
  if (!f.consent) errors.consent = tr("برای ارسال، موافقت با تماس لازم است.", "Your agreement to be contacted is needed.");
  if (Object.keys(errors).length) return { errors, body: null };
  return {
    errors,
    body: {
      kind,
      organization_name: f.organization_name.trim(),
      contact_name: f.contact_name.trim(),
      email: f.email.trim(),
      phone: phone || null,
      role: f.role.trim() || null,
      student_count: count ? Number(count) : null,
      city: f.city.trim() || null,
      message: f.message.trim(),
      plan_code: kind === "signup" && f.plan_code ? f.plan_code : null,
      desired_slug: kind === "signup" && slug ? slug : null,
      website: f.website || null,
      consent: f.consent,
    },
  };
}

const emptyLead: LeadForm = {
  organization_name: "",
  contact_name: "",
  email: "",
  phone: "",
  role: "",
  student_count: "",
  city: "",
  message: "",
  plan_code: "",
  desired_slug: "",
  website: "",
  consent: false,
};

export function LeadPage({ kind, initialPlan }: { kind: LeadKind; initialPlan?: string | null }) {
  const fetchPlans = useCallback(() => site.plans(), []);
  const [plans] = useLoad<PublicPlan[]>(fetchPlans);
  const [form, setForm] = useState<LeadForm>({ ...emptyLead, plan_code: initialPlan ?? "" });
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const set = <K extends keyof LeadForm>(k: K, v: LeadForm[K]) => setForm((f) => ({ ...f, [k]: v }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const r = validateLead(kind, form);
    setErrors(r.errors);
    if (!r.body) return;
    setBusy(true);
    setError(null);
    try {
      await site.lead(r.body);
      setSent(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const demo = kind === "demo";
  return (
    <SiteShell>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-4 py-10">
        <PageHeading
          eyebrow={demo ? tr("درخواست دمو", "Request a demo") : tr("ثبت‌نام مدرسه", "School signup")}
          title={demo ? tr("سامانه را با هم ببینیم", "Let us show you around") : tr("فضای مدرسه خود را بسازید", "Set up your school's space")}
          lead={
            demo
              ? tr("فرم را پر کنید؛ کارشناسان ما برای هماهنگی جلسه معرفی با شما تماس می‌گیرند.", "Fill in the form; our team will contact you to arrange a walkthrough.")
              : tr("پس از بررسی درخواست، فضای مدرسه با پلن انتخابی ساخته می‌شود و اطلاعات ورود برای شما فرستاده می‌شود.", "Once we review the request, your school's space is created on the plan you chose and we send you how to sign in.")
          }
        />
        {sent ? (
          <Alert tone="success">
            {tr("درخواست شما ثبت شد. به‌زودی با شما تماس می‌گیریم.", "Your request is in. We will be in touch soon.")}
          </Alert>
        ) : (
          <form onSubmit={submit} noValidate className="flex flex-col gap-4 rounded-[var(--radius-lg)] border border-border bg-surface p-6 shadow-[var(--shadow-card)]" aria-label={demo ? tr("فرم درخواست دمو", "Demo request form") : tr("فرم ثبت‌نام مدرسه", "School signup form")}>
            {error ? <Alert>{error}</Alert> : null}
            <Field id="lead-org" label={tr("نام مدرسه یا سازمان", "School or organization")} autoComplete="organization" value={form.organization_name} error={errors.organization_name} onChange={(e) => set("organization_name", e.target.value)} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="lead-name" label={tr("نام و نام خانوادگی", "Your name")} autoComplete="name" value={form.contact_name} error={errors.contact_name} onChange={(e) => set("contact_name", e.target.value)} />
              <Field id="lead-role" label={tr("سمت (اختیاری)", "Role (optional)")} autoComplete="organization-title" value={form.role} onChange={(e) => set("role", e.target.value)} />
              <Field id="lead-email" label={tr("ایمیل", "Email")} type="email" dir="ltr" autoComplete="email" value={form.email} error={errors.email} onChange={(e) => set("email", e.target.value)} />
              <Field id="lead-phone" label={tr("تلفن (اختیاری)", "Phone (optional)")} type="tel" dir="ltr" autoComplete="tel" value={form.phone} error={errors.phone} onChange={(e) => set("phone", e.target.value)} />
              <Field id="lead-students" label={tr("تعداد دانش‌آموز (اختیاری)", "Number of students (optional)")} inputMode="numeric" value={form.student_count} error={errors.student_count} onChange={(e) => set("student_count", e.target.value)} />
              <Field id="lead-city" label={tr("شهر (اختیاری)", "City (optional)")} autoComplete="address-level2" value={form.city} onChange={(e) => set("city", e.target.value)} />
            </div>
            {!demo ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <Select id="lead-plan" label={tr("پلن", "Plan")} value={form.plan_code} onChange={(e) => set("plan_code", e.target.value)}>
                  <option value="">{tr("هنوز مطمئن نیستم", "Not sure yet")}</option>
                  {(plans.kind === "ok" ? plans.data : [])
                    .filter((p) => !p.contact_sales)
                    .map((p) => (
                      <option key={p.code} value={p.code}>
                        {planName(p)}
                      </option>
                    ))}
                </Select>
                <Field
                  id="lead-slug"
                  label={tr("شناسه دلخواه (اختیاری)", "Preferred short name (optional)")}
                  dir="ltr"
                  hint={tr("مثلاً my-school", "For example my-school")}
                  value={form.desired_slug}
                  error={errors.desired_slug}
                  onChange={(e) => set("desired_slug", e.target.value)}
                />
              </div>
            ) : null}
            <TextArea id="lead-message" label={tr("توضیحات (اختیاری)", "Anything else (optional)")} value={form.message} onChange={(v) => set("message", v)} rows={4} />
            {/* People never see this field; bots that fill it are dropped by the API. */}
            <div aria-hidden className="absolute -start-[9999px] h-0 w-0 overflow-hidden">
              <label htmlFor="lead-website">Website</label>
              <input id="lead-website" name="website" tabIndex={-1} autoComplete="off" value={form.website} onChange={(e) => set("website", e.target.value)} />
            </div>
            <div className="flex flex-col gap-1">
              <Check
                id="lead-consent"
                label={tr("موافقم که درباره همین درخواست با من تماس گرفته شود.", "I agree to be contacted about this request.")}
                checked={form.consent}
                onChange={(v) => set("consent", v)}
              />
              {errors.consent ? <p className="text-xs text-danger">{errors.consent}</p> : null}
              <p className="text-xs text-text-muted">
                {tr("اطلاعات این فرم فقط برای پاسخ به همین درخواست به کار می‌رود.", "What you send here is used only to answer this request.")}{" "}
                <Link href="/privacy" className="underline">{tr("حریم خصوصی", "Privacy")}</Link>
              </p>
            </div>
            <Button type="submit" busy={busy}>
              {demo ? tr("ارسال درخواست دمو", "Send demo request") : tr("ارسال درخواست ثبت‌نام", "Send signup request")}
            </Button>
          </form>
        )}
      </main>
    </SiteShell>
  );
}

const categories: { value: FeedbackCategory; label: () => string }[] = [
  { value: "idea", label: () => tr("پیشنهاد", "Idea") },
  { value: "problem", label: () => tr("گزارش مشکل", "Problem") },
  { value: "praise", label: () => tr("تشکر", "Praise") },
  { value: "other", label: () => tr("سایر", "Other") },
];

export function FeedbackPage() {
  const [category, setCategory] = useState<FeedbackCategory>("idea");
  const [rating, setRating] = useState("");
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [errors, setErrors] = useState<{ message?: string; email?: string }>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: typeof errors = {};
    if (message.trim().length < 3) errs.message = tr("پیام خود را بنویسید.", "Write your message.");
    if (email.trim() && !EMAIL.test(email.trim())) errs.email = tr("ایمیل معتبر نیست.", "Not a valid email.");
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    setError(null);
    try {
      await site.feedback({
        category,
        rating: rating ? Number(rating) : null,
        message: message.trim(),
        page: "/feedback",
        email: email.trim() || null,
        website: website || null,
      });
      setSent(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SiteShell>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-4 py-10">
        <PageHeading eyebrow={tr("بازخورد", "Feedback")} title={tr("نظر شما برای ما مهم است", "Tell us what you think")} lead={tr("پیشنهاد، مشکل یا هر نکته‌ای را بنویسید؛ تیم محصول همه پیام‌ها را می‌خواند.", "Send an idea, a problem or anything else; the product team reads every message.")} />
        {sent ? (
          <Alert tone="success">{tr("سپاس! بازخورد شما ثبت شد.", "Thank you! Your feedback is in.")}</Alert>
        ) : (
          <form onSubmit={submit} noValidate className="flex flex-col gap-4 rounded-[var(--radius-lg)] border border-border bg-surface p-6 shadow-[var(--shadow-card)]" aria-label={tr("فرم بازخورد", "Feedback form")}>
            {error ? <Alert>{error}</Alert> : null}
            <div className="grid gap-4 sm:grid-cols-2">
              <Select id="fb-category" label={tr("نوع", "Kind")} value={category} onChange={(e) => setCategory(e.target.value as FeedbackCategory)}>
                {categories.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label()}
                  </option>
                ))}
              </Select>
              <Select id="fb-rating" label={tr("امتیاز (اختیاری)", "Rating (optional)")} value={rating} onChange={(e) => setRating(e.target.value)}>
                <option value="">—</option>
                {[5, 4, 3, 2, 1].map((r) => (
                  <option key={r} value={r}>
                    {"★".repeat(r)}
                  </option>
                ))}
              </Select>
            </div>
            <TextArea id="fb-message" label={tr("پیام", "Message")} value={message} onChange={setMessage} rows={5} />
            {errors.message ? <p className="-mt-3 text-xs text-danger">{errors.message}</p> : null}
            <Field id="fb-email" label={tr("ایمیل برای پاسخ (اختیاری)", "Email for a reply (optional)")} type="email" dir="ltr" value={email} error={errors.email} onChange={(e) => setEmail(e.target.value)} />
            <div aria-hidden className="absolute -start-[9999px] h-0 w-0 overflow-hidden">
              <label htmlFor="fb-website">Website</label>
              <input id="fb-website" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
            </div>
            <Button type="submit" busy={busy}>{tr("ارسال بازخورد", "Send feedback")}</Button>
          </form>
        )}
      </main>
    </SiteShell>
  );
}
