import type { Metadata } from "next";

import { GuidePage } from "@/components/site/Content";

export const metadata: Metadata = {
  title: "راهنمای شروع | School AI Platform",
  description: "مراحل راه‌اندازی مدرسه در پلتفرم هوشمند مدرسه.",
};

export default function Page() {
  return <GuidePage />;
}
