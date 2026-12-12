import type { Metadata } from "next";

import { PrivacyPage } from "@/components/site/Content";

export const metadata: Metadata = {
  title: "حریم خصوصی | School AI Platform",
  description: "سیاست حریم خصوصی پلتفرم هوشمند مدرسه.",
};

export default function Page() {
  return <PrivacyPage />;
}
