import type { Metadata } from "next";

import { TermsPage } from "@/components/site/Content";

export const metadata: Metadata = {
  title: "شرایط استفاده | School AI Platform",
  description: "شرایط استفاده از پلتفرم هوشمند مدرسه.",
};

export default function Page() {
  return <TermsPage />;
}
