"use client";

import Link from "next/link";
import { useCallback } from "react";

import { FEATURE_KEYS, LIMIT_KEYS, site, type PublicPlan } from "@/lib/billing";
import { toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { featureLabels, limitLabels, limitText, planDescription, planName, priceText } from "../billing/labels";
import { Loading, Table, td, useLoad } from "../tenant/shared";
import { PageHeading, SiteShell } from "./SiteShell";

function usePlans() {
  const fetchPlans = useCallback(() => site.plans(), []);
  return useLoad<PublicPlan[]>(fetchPlans)[0];
}

export function PlanCards({ plans, heading: Heading = "h3" }: { plans: PublicPlan[]; heading?: "h2" | "h3" }) {
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {plans.map((p) => (
        <li key={p.code} className="flex flex-col gap-3 rounded-[var(--radius-lg)] border border-border bg-surface p-5 shadow-[var(--shadow-card)]">
          <Heading className="text-lg font-bold">{planName(p)}</Heading>
          <p className="text-xl font-extrabold">{priceText(p)}</p>
          {p.trial_days ? (
            <p className="text-sm text-success">{tr(`${toPersianDigits(p.trial_days)} روز آزمایش رایگان`, `${p.trial_days}-day free trial`)}</p>
          ) : null}
          <p className="text-sm text-text-muted">{planDescription(p)}</p>
          <ul className="flex flex-col gap-1 text-sm">
            <li>
              {limitText(p.limits.students)} {tr("دانش‌آموز", "students")}
            </li>
            <li>
              {limitText(p.limits.teachers)} {tr("معلم", "teachers")}
            </li>
            {p.features.map((f) => (
              <li key={f}>✓ {featureLabels[f] ?? f}</li>
            ))}
          </ul>
          <Link
            href={p.contact_sales ? "/demo" : `/signup?plan=${encodeURIComponent(p.code)}`}
            className="mt-auto inline-flex min-h-11 items-center justify-center rounded-[var(--radius-md)] bg-primary px-4 text-sm font-semibold text-on-primary hover:bg-primary-strong"
          >
            {p.contact_sales ? tr("تماس با فروش", "Contact sales") : tr("شروع با این پلن", "Start with this plan")}
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** The plan cards alone, for the landing page. */
export function PlanGrid() {
  const plans = usePlans();
  return (
    <Loading state={plans} empty={(d) => d.length === 0}>
      {(list) => <PlanCards plans={list} />}
    </Loading>
  );
}

export function Pricing() {
  const plans = usePlans();
  return (
    <SiteShell>
      <main className="mx-auto flex max-w-6xl flex-col gap-8 px-4 py-10">
        <PageHeading
          eyebrow={tr("قیمت‌ها", "Pricing")}
          title={tr("پلنی متناسب با اندازه مدرسه شما", "A plan for the size of your school")}
          lead={tr("هر زمان می‌توانید پلن را ارتقا دهید یا در پایان دوره تغییر دهید. قیمت‌ها را مدیر پلتفرم تعیین می‌کند و همین‌جا به‌روز است.", "Upgrade any time, or change at the end of a period. Prices are set by the platform team and are always current here.")}
        />
        <Loading state={plans} empty={(d) => d.length === 0}>
          {(list) => (
            <>
              <PlanCards plans={list} heading="h2" />
              <section aria-labelledby="compare-title" className="flex flex-col gap-3">
                <h2 id="compare-title" className="text-xl font-extrabold">{tr("مقایسه پلن‌ها", "Compare plans")}</h2>
                <Table caption={tr("مقایسه سقف‌ها و امکانات پلن‌ها", "Plan limits and features")} head={[tr("ویژگی", "Feature"), ...list.map((p) => planName(p))]}>
                  {LIMIT_KEYS.map((k) => (
                    <tr key={k}>
                      <th scope="row" className={`${td} text-start font-medium`}>{limitLabels[k]}</th>
                      {list.map((p) => (
                        <td key={p.code} className={td}>{limitText(p.limits[k])}</td>
                      ))}
                    </tr>
                  ))}
                  {FEATURE_KEYS.map((f) => (
                    <tr key={f}>
                      <th scope="row" className={`${td} text-start font-medium`}>{featureLabels[f]}</th>
                      {list.map((p) => (
                        <td key={p.code} className={td}>
                          {p.features.includes(f) ? <span aria-label={tr("دارد", "Included")}>✓</span> : <span aria-label={tr("ندارد", "Not included")}>—</span>}
                        </td>
                      ))}
                    </tr>
                  ))}
                </Table>
              </section>
            </>
          )}
        </Loading>
      </main>
    </SiteShell>
  );
}
