"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { tr } from "@/lib/i18n";

import { PageHeading, SiteShell } from "./SiteShell";

function Article({ eyebrow, title, lead, children }: { eyebrow: string; title: string; lead?: string; children: ReactNode }) {
  return (
    <SiteShell>
      <main className="mx-auto flex max-w-3xl flex-col gap-8 px-4 py-10">
        <PageHeading eyebrow={eyebrow} title={title} lead={lead} />
        {children}
      </main>
    </SiteShell>
  );
}

function Section({ id, title, children }: { id?: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={id ? `${id}-title` : undefined} className="flex flex-col gap-3">
      <h2 id={id ? `${id}-title` : undefined} className="text-lg font-bold">
        {title}
      </h2>
      <div className="flex flex-col gap-2 leading-7 text-text">{children}</div>
    </section>
  );
}

function Steps({ items }: { items: string[] }) {
  return (
    <ol className="flex list-decimal flex-col gap-2 ps-6">
      {items.map((i) => (
        <li key={i}>{i}</li>
      ))}
    </ol>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul className="flex list-disc flex-col gap-2 ps-6">
      {items.map((i) => (
        <li key={i}>{i}</li>
      ))}
    </ul>
  );
}

/** Written for the operator to finish: the legal identity and governing law are theirs to state. */
function OperatorNote() {
  return (
    <p role="note" className="rounded-[var(--radius-md)] border border-border bg-surface-muted p-4 text-sm text-text-muted">
      {tr(
        "این متن رفتار واقعی سامانه را شرح می‌دهد. پیش از انتشار عمومی، مدیر سامانه باید مشخصات حقوقی خود، نشانی تماس و قانون حاکم را به آن بیفزاید و آن را با مشاور حقوقی بازبینی کند.",
        "This text describes how the system actually behaves. Before publishing it, the operator should add its legal name, contact address and governing law, and have it reviewed by legal counsel.",
      )}
    </p>
  );
}

export function GuidePage() {
  return (
    <Article
      eyebrow={tr("راهنمای شروع", "Getting started")}
      title={tr("از ثبت‌نام تا اولین کلاس", "From signup to your first class")}
      lead={tr("این راهنما مراحل راه‌اندازی مدرسه را به ترتیب نشان می‌دهد.", "This guide walks through setting up a school, in order.")}
    >
      <nav aria-label={tr("فهرست راهنما", "Guide contents")} className="rounded-[var(--radius-md)] border border-border bg-surface p-4 text-sm">
        <ul className="flex flex-wrap gap-x-4 gap-y-2">
          <li><a href="#setup" className="underline">{tr("راه‌اندازی", "Setup")}</a></li>
          <li><a href="#people" className="underline">{tr("کاربران", "People")}</a></li>
          <li><a href="#teaching" className="underline">{tr("آموزش", "Teaching")}</a></li>
          <li><a href="#families" className="underline">{tr("خانواده‌ها", "Families")}</a></li>
          <li><a href="#billing" className="underline">{tr("اشتراک", "Subscription")}</a></li>
        </ul>
      </nav>
      <Section id="setup" title={tr("۱. راه‌اندازی فضای مدرسه", "1. Set up your school's space")}>
        <Steps
          items={[
            tr("از صفحه ثبت‌نام مدرسه درخواست بدهید. پس از تأیید، اطلاعات ورود مالک سازمان برای شما فرستاده می‌شود.", "Send a request from the school signup page. Once it is approved, you receive the organization owner's sign-in details."),
            tr("وارد شوید و رمز عبور موقت را عوض کنید؛ سامانه تا این کار انجام نشود اجازه ادامه نمی‌دهد.", "Sign in and change the temporary password; the system asks for this before anything else."),
            tr("ورود دومرحله‌ای را از تنظیمات حساب فعال کنید.", "Turn on two-step sign-in in your account settings."),
            tr("مدرسه، سال تحصیلی، پایه‌ها و کلاس‌ها را بسازید.", "Create the school, the academic year, grades and classes."),
          ]}
        />
      </Section>
      <Section id="people" title={tr("۲. افزودن کاربران", "2. Add people")}>
        <Bullets
          items={[
            tr("معلمان، دانش‌آموزان و کارکنان را یکی‌یکی یا با فایل اضافه کنید و به هر کدام نقش بدهید.", "Add teachers, students and staff one by one or from a file, and give each a role."),
            tr("هر نقش فقط به داده‌هایی دسترسی دارد که برایش لازم است؛ معلم فقط کلاس‌های خودش را می‌بیند.", "Each role sees only what it needs; a teacher sees only their own classes."),
            tr("تعداد کاربران و کلاس‌ها به سقف پلن شما بستگی دارد. میزان مصرف در صفحه اشتراک دیده می‌شود.", "How many people and classes you can add depends on your plan. Usage shows on the subscription page."),
          ]}
        />
      </Section>
      <Section id="teaching" title={tr("۳. آموزش و ارزشیابی", "3. Teaching and assessment")}>
        <Bullets
          items={[
            tr("برنامه هفتگی، تکالیف، بانک سؤال و آزمون‌ها را از فضای هر کلاس مدیریت کنید.", "Manage the timetable, assignments, question bank and exams from each class."),
            tr("کلاس زنده را زمان‌بندی کنید؛ ضبط جلسه به‌طور پیش‌فرض خاموش است و بدون رضایت شروع نمی‌شود.", "Schedule live classes; recording is off by default and never starts without consent."),
            tr("دستیار هوشمند در طراحی درس و سؤال کمک می‌کند. خروجی آن پیشنهاد است و معلم آن را بازبینی می‌کند.", "The AI assistant helps plan lessons and write questions. Its output is a suggestion for the teacher to review."),
          ]}
        />
      </Section>
      <Section id="families" title={tr("۴. ارتباط با خانواده‌ها", "4. Families")}>
        <Bullets
          items={[
            tr("والدین فقط پس از تأیید مدرسه به اطلاعات فرزندشان دسترسی پیدا می‌کنند.", "Parents see a child's information only after the school approves the link."),
            tr("اعلان‌ها بر اساس رویدادهای آموزشی فرستاده می‌شوند و هر کاربر می‌تواند کانال‌های دریافت را تنظیم کند.", "Notifications follow school events, and each person chooses the channels they receive them on."),
          ]}
        />
      </Section>
      <Section id="billing" title={tr("۵. اشتراک و صورت‌حساب", "5. Subscription and billing")}>
        <Bullets
          items={[
            tr("مالک سازمان پلن را از صفحه «اشتراک و صورت‌حساب» انتخاب یا عوض می‌کند.", "The organization owner picks or changes the plan on the Subscription and billing page."),
            tr("صورت‌حساب‌ها و پرداخت‌ها در همان صفحه فهرست می‌شوند و با درگاه یا انتقال بانکی پرداخت می‌شوند.", "Invoices and payments are listed on the same page, and are paid online or by bank transfer."),
          ]}
        />
        <p>
          <Link href="/pricing" className="font-semibold text-primary underline">{tr("مقایسه پلن‌ها", "Compare plans")}</Link>
        </p>
      </Section>
    </Article>
  );
}

const faq: { q: () => string; a: () => string }[] = [
  {
    q: () => tr("رمز عبورم را فراموش کرده‌ام. چه کنم؟", "I forgot my password. What now?"),
    a: () => tr("از مدیر مدرسه بخواهید رمز شما را بازنشانی کند. برای امنیت، رمز جدید را در اولین ورود عوض کنید.", "Ask your school's administrator to reset it. For safety, change the new password the first time you sign in."),
  },
  {
    q: () => tr("به سقف پلن رسیده‌ایم؛ داده‌ها پاک می‌شوند؟", "We reached our plan's limit. Is data deleted?"),
    a: () => tr("خیر. فقط افزودن مورد جدید متوقف می‌شود. با ارتقای پلن یا حذف موارد قدیمی ادامه دهید.", "No. Only adding new items stops. Upgrade the plan or remove old items to continue."),
  },
  {
    q: () => tr("اگر پرداخت انجام نشود چه می‌شود؟", "What happens if a payment fails?"),
    a: () => tr("صورت‌حساب باز می‌ماند و تا پایان مهلت ارفاق، سامانه کامل کار می‌کند. پس از آن، تا پرداخت انجام شود فقط ثبت مورد جدید بسته می‌شود و دیدن و خروجی گرفتن از داده‌ها باز می‌ماند.", "The invoice stays open and everything keeps working through the grace period. After that, until it is paid, only adding or changing things is blocked; viewing and exporting your data stay open."),
  },
  {
    q: () => tr("آیا کلاس‌ها ضبط می‌شوند؟", "Are classes recorded?"),
    a: () => tr("فقط وقتی معلم ضبط را روشن کند و رضایت لازم ثبت شده باشد. فایل‌ها پس از مدت نگهداری تعیین‌شده پاک می‌شوند.", "Only when the teacher turns recording on and the needed consent is on record. Files are deleted after the set retention period."),
  },
  {
    q: () => tr("دستیار هوشمند به اطلاعات دانش‌آموزان دسترسی دارد؟", "Can the AI assistant see student data?"),
    a: () => tr("دستیار فقط به محتوایی دسترسی دارد که کاربر اجازه دیدنش را دارد و داده مدرسه‌های دیگر را هرگز نمی‌بیند.", "The assistant sees only what the person using it is allowed to see, and never another school's data."),
  },
];

export function SupportPage() {
  return (
    <Article eyebrow={tr("پشتیبانی", "Support")} title={tr("چطور کمکتان کنیم؟", "How can we help?")} lead={tr("پاسخ پرسش‌های رایج اینجاست. اگر پاسخ خود را پیدا نکردید، از راه‌های زیر با ما در تماس باشید.", "Common questions are answered here. If yours isn't, reach us below.")}>
      <Section title={tr("پرسش‌های رایج", "Common questions")}>
        <div className="flex flex-col gap-2">
          {faq.map((f) => (
            <details key={f.q()} className="rounded-[var(--radius-md)] border border-border bg-surface p-4">
              <summary className="cursor-pointer font-semibold">{f.q()}</summary>
              <p className="mt-2 text-text-muted">{f.a()}</p>
            </details>
          ))}
        </div>
      </Section>
      <Section title={tr("تماس با ما", "Contact us")}>
        <div className="grid gap-4 sm:grid-cols-3">
          <SupportCard title={tr("کاربران مدرسه", "School users")} text={tr("برای مشکل حساب یا دسترسی، ابتدا با مدیر مدرسه خود تماس بگیرید.", "For account or access problems, contact your school's administrator first.")} />
          <SupportCard title={tr("مدارس جدید", "New schools")} text={tr("برای معرفی سامانه و قیمت سازمانی، درخواست دمو بدهید.", "For a walkthrough or enterprise pricing, request a demo.")} href="/demo" link={tr("درخواست دمو", "Request a demo")} />
          <SupportCard title={tr("گزارش مشکل یا پیشنهاد", "Problems and ideas")} text={tr("مشکل یا پیشنهاد خود را بفرستید؛ همه پیام‌ها خوانده می‌شوند.", "Send a problem or an idea; every message is read.")} href="/feedback" link={tr("ارسال بازخورد", "Send feedback")} />
        </div>
      </Section>
      <p className="text-sm">
        <Link href="/guide" className="underline">{tr("راهنمای شروع", "Getting started guide")}</Link>
      </p>
    </Article>
  );
}

function SupportCard({ title, text, href, link }: { title: string; text: string; href?: string; link?: string }) {
  return (
    <div className="flex flex-col gap-2 rounded-[var(--radius-lg)] border border-border bg-surface p-4">
      <h3 className="font-bold">{title}</h3>
      <p className="text-sm text-text-muted">{text}</p>
      {href ? (
        <Link href={href} className="mt-auto text-sm font-semibold text-primary underline">
          {link}
        </Link>
      ) : null}
    </div>
  );
}

export function PrivacyPage() {
  return (
    <Article eyebrow={tr("حریم خصوصی", "Privacy")} title={tr("سیاست حریم خصوصی", "Privacy policy")}>
      <OperatorNote />
      <Section title={tr("چه اطلاعاتی نگه می‌داریم", "What we keep")}>
        <Bullets
          items={[
            tr("اطلاعات حساب: نام، ایمیل، نقش و سازمان هر کاربر.", "Account details: each person's name, email, role and organization."),
            tr("اطلاعات آموزشی که مدرسه ثبت می‌کند: کلاس‌ها، برنامه، تکالیف، آزمون‌ها، نمرات و حضور و غیاب.", "Educational records the school enters: classes, timetable, assignments, exams, grades and attendance."),
            tr("رویدادهای امنیتی و گزارش ممیزی، مانند ورود، تغییر دسترسی و عملیات حساس.", "Security events and the audit log, such as sign-ins, access changes and sensitive actions."),
            tr("اطلاعات اشتراک و صورت‌حساب سازمان. شماره کارت در این سامانه ذخیره نمی‌شود و پرداخت در درگاه انجام می‌شود.", "The organization's subscription and invoices. Card numbers are never stored here; payment happens at the payment provider."),
            tr("اطلاعاتی که در فرم‌های دمو، ثبت‌نام و بازخورد می‌فرستید.", "What you send through the demo, signup and feedback forms."),
          ]}
        />
      </Section>
      <Section title={tr("چگونه استفاده می‌شود", "How it is used")}>
        <Bullets
          items={[
            tr("فقط برای ارائه خدمات آموزشی به همان مدرسه. داده هر مدرسه از مدرسه‌های دیگر جدا نگه داشته می‌شود.", "Only to provide the service to that school. Each school's data is kept apart from every other school's."),
            tr("دسترسی بر اساس نقش است؛ والدین فقط اطلاعات فرزندان تأییدشده خود و معلمان فقط کلاس‌های خود را می‌بینند.", "Access follows roles; parents see only their approved children and teachers only their own classes."),
            tr("درخواست‌های دستیار هوشمند برای پاسخ‌گویی به ارائه‌دهنده مدل هوش مصنوعی فرستاده می‌شوند. سامانه پیش از ارسال، ایمیل، شماره تلفن و شماره شناسایی، و نام خود کاربر را حذف می‌کند و میزان مصرف را ثبت می‌کند.", "AI assistant requests are sent to the AI model provider to be answered. Before sending, the system removes emails, phone and ID numbers and the person's own name, and records usage."),
            tr("اعلان‌ها از راه ایمیل، پیامک یا اعلان برنامه فرستاده می‌شوند، بسته به تنظیماتی که هر کاربر انتخاب کرده است.", "Notifications go by email, text message or app notification, according to each person's settings."),
          ]}
        />
      </Section>
      <Section title={tr("ضبط کلاس", "Class recordings")}>
        <p>
          {tr(
            "ضبط کلاس زنده به‌طور پیش‌فرض خاموش است، فقط پس از ثبت رضایت آغاز می‌شود و فایل‌ها پس از مدت نگهداری تعیین‌شده توسط مدرسه پاک می‌شوند.",
            "Live class recording is off by default, starts only once consent is recorded, and files are deleted after the retention period the school sets.",
          )}
        </p>
      </Section>
      <Section title={tr("کوکی‌ها و حافظه مرورگر", "Cookies and browser storage")}>
        <Bullets
          items={[
            tr("یک کوکی امن برای حفظ ورود شما به کار می‌رود که اسکریپت‌های صفحه به آن دسترسی ندارند.", "One secure cookie keeps you signed in; scripts on the page cannot read it."),
            tr("زبان و حالت نمایش (روشن یا تیره) در حافظه مرورگر شما ذخیره می‌شود.", "Your language and light or dark mode are saved in your browser."),
            tr("از کوکی‌های تبلیغاتی یا ردیابی شخص ثالث استفاده نمی‌شود.", "No advertising or third-party tracking cookies are used."),
          ]}
        />
      </Section>
      <Section title={tr("حقوق شما", "Your choices")}>
        <p>
          {tr(
            "مدرسه مالک داده‌های آموزشی است. برای دیدن، اصلاح یا حذف اطلاعات خود ابتدا با مدیر مدرسه تماس بگیرید. درخواست‌های مربوط به فرم‌های همین سایت را از صفحه پشتیبانی بفرستید.",
            "The school controls its educational records. To see, correct or delete your information, contact your school's administrator first. For what you sent through this site's forms, write to us from the support page.",
          )}{" "}
          <Link href="/support" className="underline">{tr("پشتیبانی", "Support")}</Link>
        </p>
      </Section>
    </Article>
  );
}

export function TermsPage() {
  return (
    <Article eyebrow={tr("شرایط استفاده", "Terms")} title={tr("شرایط استفاده از خدمات", "Terms of service")}>
      <OperatorNote />
      <Section title={tr("حساب و دسترسی", "Accounts and access")}>
        <Bullets
          items={[
            tr("حساب‌ها را مدرسه می‌سازد و مسئول کاربرانی است که به آن‌ها دسترسی می‌دهد.", "Schools create accounts and are responsible for the people they give access to."),
            tr("هر کاربر مسئول حفظ رمز عبور خود است و نباید حساب خود را در اختیار دیگری بگذارد.", "Each person keeps their password private and does not share their account."),
          ]}
        />
      </Section>
      <Section title={tr("پلن‌ها و پرداخت", "Plans and payment")}>
        <Bullets
          items={[
            tr("هر پلن سقف‌ها و امکانات مشخصی دارد که در صفحه قیمت‌ها آمده است.", "Each plan has the limits and features shown on the pricing page."),
            tr("اشتراک در پایان هر دوره تمدید و صورت‌حساب آن صادر می‌شود، مگر اینکه پیش از آن لغو شود.", "A subscription renews at the end of each period and an invoice is issued, unless it is cancelled first."),
            tr("ارتقای پلن بی‌درنگ اعمال می‌شود و تفاوت هزینه باقی‌مانده دوره در صورت‌حساب می‌آید. تنزل پلن از دوره بعد اعمال می‌شود.", "An upgrade applies at once, and the difference for the rest of the period is invoiced. A downgrade applies from the next period."),
            tr("اگر صورت‌حساب تا پایان مهلت ارفاق پرداخت نشود، اشتراک تعلیق می‌شود: ثبت و تغییر بسته می‌شود و دیدن و خروجی گرفتن از داده‌ها باز می‌ماند.", "If an invoice is not paid by the end of the grace period, the subscription is suspended: adding and changing things is blocked, while viewing and exporting data stay open."),
          ]}
        />
      </Section>
      <Section title={tr("استفاده مجاز", "Acceptable use")}>
        <Bullets
          items={[
            tr("سامانه فقط برای اهداف آموزشی مدرسه به کار می‌رود.", "The system is for the school's educational work only."),
            tr("تلاش برای دسترسی به داده‌های مدرسه‌ای دیگر یا دور زدن محدودیت‌های امنیتی ممنوع است.", "Trying to reach another school's data or get around security limits is not allowed."),
            tr("پاسخ‌های دستیار هوشمند ممکن است نادرست باشند و جایگزین قضاوت معلم نیستند.", "AI assistant answers can be wrong and do not replace a teacher's judgment."),
          ]}
        />
      </Section>
      <Section title={tr("پایان همکاری", "Ending the service")}>
        <p>
          {tr(
            "مدرسه می‌تواند اشتراک را در هر زمان لغو کند تا در پایان دوره جاری خاتمه یابد. ضبط‌های کلاس و تاریخچه دستیار هوش مصنوعی (گفتگوها و سابقه مصرف) پس از مدت نگهداری پلن پاک می‌شوند. سایر داده‌ها به درخواست مدرسه حذف می‌شوند؛ مدت نگهداری پس از پایان همکاری را مدیر سامانه در این بخش اعلام می‌کند.",
            "A school can cancel at any time, and the subscription ends at the close of the current period. Class recordings and the AI assistant's history (conversations and usage records) are deleted after the plan's retention period. Other data is deleted at the school's request; the operator states here how long it is kept after the service ends.",
          )}
        </p>
      </Section>
    </Article>
  );
}
