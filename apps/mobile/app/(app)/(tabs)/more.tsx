import { useRouter } from "expo-router";

import { useT } from "@/src/i18n";
import { audienceOf, teaches } from "@/src/roles";
import { useSignedIn } from "@/src/session";
import { Row, Screen, Section } from "@/src/ui";

export default function More() {
  const { t } = useT();
  const router = useRouter();
  const { role } = useSignedIn();
  const who = audienceOf(role);
  return (
    <Screen>
      <Section title={t("یادگیری", "Learning")}>
        {who === "student" ? <Row title={t("مسیر یادگیری و مرور", "Learning path and reviews")} onPress={() => router.push("/learning")} /> : null}
        {who !== "guardian" ? <Row title={t("معلم هوشمند", "AI tutor")} onPress={() => router.push("/tutor")} /> : null}
        {who !== "guardian" ? <Row title={t("کلاس‌های زنده", "Live classes")} onPress={() => router.push("/live")} /> : null}
        {who !== "guardian" ? <Row title={t("برنامه هفتگی", "Timetable")} onPress={() => router.push("/timetable")} /> : null}
        {teaches(who) ? <Row title={t("بانک سؤال", "Question banks")} onPress={() => router.push("/bank")} /> : null}
      </Section>
      {who === "guardian" || who === "teacher" ? (
        <Section title={t("خانواده و مدرسه", "Family and school")}>
          {who === "guardian" ? <Row title={t("فرزندان", "Children")} onPress={() => router.push("/children")} /> : null}
          <Row title={t("گفتگو با معلم و خانواده", "Conversations")} onPress={() => router.push("/messages")} />
        </Section>
      ) : null}
      <Section title={t("حساب", "Account")}>
        <Row title={t("تنظیمات", "Settings")} onPress={() => router.push("/settings")} />
      </Section>
    </Screen>
  );
}
