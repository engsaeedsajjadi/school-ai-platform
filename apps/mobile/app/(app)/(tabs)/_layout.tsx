import type { ColorValue } from "react-native";
import Ionicons from "@expo/vector-icons/Ionicons";
import { Tabs } from "expo-router";
import type { ComponentProps } from "react";

import { useT } from "@/src/i18n";
import { audienceOf } from "@/src/roles";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";

type Icon = ComponentProps<typeof Ionicons>["name"];

export default function TabsLayout() {
  const { t } = useT();
  const th = useTheme();
  const { role } = useSignedIn();
  const who = audienceOf(role);
  const icon = (name: Icon) =>
    function TabIcon({ color, size }: { color: ColorValue; size: number }) {
      return <Ionicons name={name} color={typeof color === "string" ? color : undefined} size={size} />;
    };
  return (
    <Tabs
      screenOptions={{
        headerStyle: { backgroundColor: th.c.surface },
        headerTintColor: th.c.text,
        headerTitleStyle: { fontFamily: th.font.bold },
        tabBarActiveTintColor: th.c.primary,
        tabBarInactiveTintColor: th.c.textMuted,
        tabBarStyle: { backgroundColor: th.c.surface, borderTopColor: th.c.border },
        tabBarLabelStyle: { fontFamily: th.font.regular, fontSize: 12 },
      }}
    >
      <Tabs.Screen name="home" options={{ title: t("خانه", "Home"), tabBarIcon: icon("home-outline") }} />
      <Tabs.Screen
        name="assignments"
        options={{ title: t("تکالیف", "Assignments"), tabBarIcon: icon("document-text-outline"), href: who === "student" ? undefined : null }}
      />
      <Tabs.Screen
        name="exams"
        options={{ title: t("آزمون‌ها", "Exams"), tabBarIcon: icon("timer-outline"), href: who === "student" ? undefined : null }}
      />
      <Tabs.Screen name="inbox" options={{ title: t("اعلان‌ها", "Inbox"), tabBarIcon: icon("notifications-outline") }} />
      <Tabs.Screen name="more" options={{ title: t("بیشتر", "More"), tabBarIcon: icon("grid-outline") }} />
    </Tabs>
  );
}
