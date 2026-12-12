import type { Metadata } from "next";

import { FeedbackPage } from "@/components/site/Forms";

export const metadata: Metadata = {
  title: "بازخورد | School AI Platform",
  description: "ارسال پیشنهاد، گزارش مشکل یا نظر.",
};

export default function Page() {
  return <FeedbackPage />;
}
