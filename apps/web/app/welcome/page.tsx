import type { Metadata } from "next";

import { Landing } from "@/components/site/Landing";

export const metadata: Metadata = {
  title: "پلتفرم هوشمند مدرسه | School AI Platform",
  description: "سامانه یکپارچه مدرسه: کلاس زنده، آزمون و بانک سؤال، پنل والدین، دستیار هوشمند و یادگیری تطبیقی.",
};

export default function WelcomePage() {
  return <Landing />;
}
