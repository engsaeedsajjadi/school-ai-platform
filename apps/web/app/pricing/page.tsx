import type { Metadata } from "next";

import { Pricing } from "@/components/site/Pricing";

export const metadata: Metadata = {
  title: "قیمت‌ها | School AI Platform",
  description: "مقایسه پلن‌های پلتفرم هوشمند مدرسه.",
};

export default function PricingPage() {
  return <Pricing />;
}
