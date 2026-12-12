import { Redirect, Stack } from "expo-router";
import { useEffect } from "react";

import { useT } from "@/src/i18n";
import { onReconnect } from "@/src/net";
import { registerPush } from "@/src/push";
import { appVersion, useAuth } from "@/src/session";
import { crashReporter } from "@/src/reporter";
import { useTheme } from "@/src/theme";

export default function SignedInLayout() {
  const { state } = useAuth();
  const { t } = useT();
  const th = useTheme();

  const session = state.status === "signed_in" ? state.session : null;
  const tenantId = state.status === "signed_in" ? (state.membership?.tenant_id ?? null) : null;

  useEffect(() => {
    if (!session || !tenantId) return;
    // Best effort: a phone without Google services or a refused permission just has no push.
    void registerPush(session, tenantId, appVersion(), "").catch(() => undefined);
  }, [session, tenantId]);

  useEffect(() => onReconnect(() => void crashReporter.flush()), []);

  if (state.status !== "signed_in") return <Redirect href="/login" />;
  return (
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: th.c.surface },
        headerTintColor: th.c.text,
        headerTitleStyle: { fontFamily: th.font.bold },
        contentStyle: { backgroundColor: th.c.bg },
        headerBackButtonDisplayMode: "minimal",
      }}
    >
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="assignment/[id]" options={{ title: t("تکلیف", "Assignment") }} />
      <Stack.Screen name="exam/[examId]" options={{ title: t("آزمون", "Exam") }} />
      <Stack.Screen name="attempt/[examId]/[attemptId]" options={{ title: t("در حال آزمون", "Exam in progress"), gestureEnabled: false }} />
      <Stack.Screen name="live/index" options={{ title: t("کلاس‌های زنده", "Live classes") }} />
      <Stack.Screen name="live/[id]" options={{ title: t("کلاس زنده", "Live class"), gestureEnabled: false }} />
      <Stack.Screen name="children/index" options={{ title: t("فرزندان", "Children") }} />
      <Stack.Screen name="children/[id]" options={{ title: t("فرزند", "Child") }} />
      <Stack.Screen name="bank/index" options={{ title: t("بانک سؤال", "Question banks") }} />
      <Stack.Screen name="bank/[id]" options={{ title: t("سؤال‌ها", "Questions") }} />
      <Stack.Screen name="messages/index" options={{ title: t("گفتگوها", "Conversations") }} />
      <Stack.Screen name="messages/[id]" options={{ title: t("گفتگو", "Conversation") }} />
      <Stack.Screen name="learning" options={{ title: t("مسیر یادگیری", "Learning path") }} />
      <Stack.Screen name="tutor" options={{ title: t("معلم هوشمند", "AI tutor") }} />
      <Stack.Screen name="timetable" options={{ title: t("برنامه هفتگی", "Timetable") }} />
      <Stack.Screen name="settings" options={{ title: t("تنظیمات", "Settings") }} />
    </Stack>
  );
}
