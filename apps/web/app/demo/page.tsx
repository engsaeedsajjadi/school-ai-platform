import type { Metadata } from "next";

import { LeadPage } from "@/components/site/Forms";

export const metadata: Metadata = {
  title: "درخواست دمو | School AI Platform",
  description: "درخواست جلسه معرفی پلتفرم هوشمند مدرسه.",
};

export default function DemoPage() {
  return <LeadPage kind="demo" />;
}
