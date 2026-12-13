"use client";

import Link from "next/link";

import { tr } from "@/lib/i18n";

import { PlanGrid } from "./Pricing";
import { SiteShell } from "./SiteShell";

function features() {
  return [
    {
      title: tr("کلاس زنده", "Live classes"),
      body: tr(
        "کلاس آنلاین با صدا، تصویر، اشتراک صفحه، تخته سفید، نظرسنجی، پرسش و پاسخ و اتاق‌های گروهی؛ حضور و غیاب خودکار ثبت می‌شود.",
        "Online classes with audio, video, screen sharing, a whiteboard, polls, Q&A and breakout rooms; attendance is recorded for you.",
      ),
    },
    {
      title: tr("آزمون و بانک سؤال", "Exams and question banks"),
      body: tr(
        "هشت نوع سؤال، آزمون دستی یا تصادفی از بانک، تایمر و ذخیره خودکار پاسخ، تصحیح خودکار و دستی و کارنامه.",
        "Eight question types, hand-built or random exams from a bank, a timer and autosave, automatic and manual marking, and results.",
      ),
    },
    {
      title: tr("معلم هوشمند", "AI tutor"),
      body: tr(
        "توضیح مفهوم، راهنمایی گام‌به‌گام و تمرین متناسب با پایه، با ارجاع به محتوای همان مدرسه و قواعد ایمنی ویژه دانش‌آموزان.",
        "Explanations, step-by-step hints and practice for the grade, citing the school's own material, with safety rules made for students.",
      ),
    },
    {
      title: tr("دستیار معلم", "Teacher assistant"),
      body: tr(
        "پیش‌نویس طرح درس، سؤال، فلش‌کارت و گزارش کلاس؛ معلم همیشه پیش از انتشار بازبینی می‌کند.",
        "Drafts of lesson plans, questions, flashcards and class reports; the teacher always reviews before anything is published.",
      ),
    },
    {
      title: tr("یادگیری تطبیقی", "Adaptive learning"),
      body: tr(
        "سطح تسلط هر دانش‌آموز در هر مبحث، مرور فاصله‌دار و پیشنهاد مسیر جبرانی، با میزان اطمینان و امکان اصلاح توسط معلم.",
        "Each student's mastery of each unit, spaced review and catch-up paths, with a confidence level and the teacher's final say.",
      ),
    },
    {
      title: tr("پنل والدین و اعلان‌ها", "Guardian portal and notifications"),
      body: tr(
        "نمره، تکلیف، غیبت، برنامه و پیشرفت فرزندان در یک حساب؛ اعلان درون‌برنامه، ایمیل، پیامک و Push با تنظیمات هر کاربر.",
        "Grades, homework, absences, timetables and progress for every child in one account; in-app, email, SMS and push notices with each user's settings.",
      ),
    },
  ];
}

function roles() {
  return [
    { title: tr("مدیران مدرسه و سازمان", "School and organization admins"), body: tr("ساختار مدرسه، کاربران، برنامه و گزارش‌ها در یک جا، با جداسازی کامل داده هر سازمان.", "School structure, people, timetables and reports in one place, with each organization's data kept apart.") },
    { title: tr("معلمان", "Teachers"), body: tr("کلاس، تکلیف، آزمون و کلاس زنده، و دستیاری که وقت آماده‌سازی را کم می‌کند.", "Classes, homework, exams and live lessons, and an assistant that saves preparation time.") },
    { title: tr("دانش‌آموزان", "Students"), body: tr("تکلیف، آزمون، کلاس زنده و مسیر یادگیری شخصی روی وب، موبایل و دسکتاپ.", "Homework, exams, live classes and a personal learning path on the web, mobile and desktop.") },
    { title: tr("والدین", "Guardians"), body: tr("گزارش روشن و غیرتخصصی از پیشرفت و ارتباط با مدرسه در چارچوب مجوزها.", "Clear, plain-language progress reports and contact with the school within its rules.") },
  ];
}

export function Landing() {
  return (
    <SiteShell>
      <main>
      <section className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-14 sm:py-20">
          <p className="text-sm font-semibold text-accent">{tr("سامانه یکپارچه آموزش هوشمند", "One platform for smart schooling")}</p>
          <h1 className="max-w-3xl text-3xl leading-tight font-extrabold sm:text-5xl">
            {tr("مدرسه، کلاس زنده و هوش مصنوعی آموزشی، در یک سامانه امن", "Your school, live classes and educational AI in one secure platform")}
          </h1>
          <p className="max-w-2xl text-lg text-text-muted">
            {tr(
              "از ثبت‌نام و برنامه هفتگی تا آزمون، کلاس آنلاین، معلم هوشمند و پنل والدین. فارسی و راست‌به‌چپ، روی وب، موبایل و دسکتاپ.",
              "From enrollment and timetables to exams, online classes, an AI tutor and a guardian portal. Persian-first and right-to-left, on the web, mobile and desktop.",
            )}
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/demo" className="inline-flex min-h-12 items-center rounded-[var(--radius-md)] bg-primary px-6 font-semibold text-on-primary hover:bg-primary-strong">
              {tr("درخواست دمو", "Request a demo")}
            </Link>
            <Link href="/signup" className="inline-flex min-h-12 items-center rounded-[var(--radius-md)] border border-border px-6 font-semibold hover:bg-surface-muted">
              {tr("ثبت‌نام مدرسه", "Sign up your school")}
            </Link>
          </div>
        </div>
      </section>

      <section id="features" aria-labelledby="features-title" className="mx-auto flex max-w-6xl scroll-mt-4 flex-col gap-6 px-4 py-14">
        <h2 id="features-title" className="text-2xl font-extrabold">{tr("امکانات", "Features")}</h2>
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features().map((f) => (
            <li key={f.title} className="flex flex-col gap-2 rounded-[var(--radius-lg)] border border-border bg-surface p-5 shadow-[var(--shadow-card)] transition-transform duration-[var(--motion-fast)] hover:-translate-y-0.5 motion-reduce:transition-none motion-reduce:hover:translate-y-0">
              <h3 className="font-bold">{f.title}</h3>
              <p className="text-sm text-text-muted">{f.body}</p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="roles-title" className="border-y border-border bg-surface">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-14">
          <h2 id="roles-title" className="text-2xl font-extrabold">{tr("برای همه افراد مدرسه", "For everyone at school")}</h2>
          <ul className="grid gap-4 sm:grid-cols-2">
            {roles().map((r) => (
              <li key={r.title} className="flex flex-col gap-1">
                <h3 className="font-bold">{r.title}</h3>
                <p className="text-sm text-text-muted">{r.body}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section aria-labelledby="trust-title" className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-14">
        <h2 id="trust-title" className="text-2xl font-extrabold">{tr("امنیت و حریم خصوصی", "Security and privacy")}</h2>
        <ul className="grid gap-3 text-sm sm:grid-cols-2">
          <li>{tr("داده هر سازمان در پایگاه داده جدا نگه داشته می‌شود و هر دسترسی حساس ثبت می‌شود.", "Each organization's data is isolated in the database and every sensitive access is logged.")}</li>
          <li>{tr("ضبط کلاس به‌طور پیش‌فرض خاموش است و بدون رضایت ثبت‌شده انجام نمی‌شود.", "Class recording is off by default and never runs without recorded consent.")}</li>
          <li>{tr("هوش مصنوعی خارجی فقط با اجازه مدیر سازمان و بدون نام و شناسه دانش‌آموز به کار می‌رود.", "External AI is used only with the organization's permission and without student names or ids.")}</li>
          <li>{tr("ورود دومرحله‌ای، نشست امن و سقف درخواست برای همه حساب‌ها.", "Two-step sign-in, secure sessions and rate limits for every account.")}</li>
        </ul>
      </section>

      <section aria-labelledby="pricing-title" className="border-t border-border bg-surface">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-14">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <h2 id="pricing-title" className="text-2xl font-extrabold">{tr("پلن‌ها", "Plans")}</h2>
            <Link href="/pricing" className="text-sm font-semibold text-accent underline">
              {tr("مقایسه کامل پلن‌ها", "Compare all plans")}
            </Link>
          </div>
          <PlanGrid />
        </div>
      </section>
      </main>
    </SiteShell>
  );
}
