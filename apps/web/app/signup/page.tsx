import type { Metadata } from "next";

import { LeadPage } from "@/components/site/Forms";

export const metadata: Metadata = {
  title: "ثبت‌نام مدرسه | School AI Platform",
  description: "درخواست ساخت فضای مدرسه در پلتفرم هوشمند مدرسه.",
};

export default async function SignupPage({ searchParams }: { searchParams: Promise<{ plan?: string | string[] }> }) {
  const { plan } = await searchParams;
  const code = typeof plan === "string" && /^[a-z0-9-]{1,32}$/.test(plan) ? plan : null;
  return <LeadPage kind="signup" initialPlan={code} />;
}
