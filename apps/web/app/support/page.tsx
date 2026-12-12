import type { Metadata } from "next";

import { SupportPage } from "@/components/site/Content";

export const metadata: Metadata = {
  title: "پشتیبانی | School AI Platform",
  description: "پرسش‌های رایج و راه‌های تماس.",
};

export default function Page() {
  return <SupportPage />;
}
