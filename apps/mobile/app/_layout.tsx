import { Vazirmatn_400Regular } from "@expo-google-fonts/vazirmatn/400Regular";
import { Vazirmatn_700Bold } from "@expo-google-fonts/vazirmatn/700Bold";
import { useFonts } from "expo-font";
import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { Stack, useRouter, usePathname, type ErrorBoundaryProps } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect, useMemo } from "react";
import { View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { buildReport, installGlobalHandler } from "@/src/crash";
import { I18nProvider, translator, useT } from "@/src/i18n";
import { routeForLink } from "@/src/links";
import { configureForeground } from "@/src/push";
import { appVersion, AuthProvider, useAuth } from "@/src/session";
import { crashReporter, currentScreen, setReportContext } from "@/src/reporter";
import { makeTheme, ThemeProvider, useTheme } from "@/src/theme";
import { Button, Text } from "@/src/ui";

void SplashScreen.preventAutoHideAsync().catch(() => undefined);
configureForeground();

const bakedServer = (Constants.expoConfig?.extra?.apiUrl as string | null | undefined) ?? null;
setReportContext({ server: bakedServer });

installGlobalHandler((error, fatal) => {
  void crashReporter.report(buildReport(error, "js_error", { appVersion: appVersion(), screen: currentScreen(), fatal }));
});

export function ErrorBoundary({ error, retry }: ErrorBoundaryProps) {
  useEffect(() => {
    void crashReporter.report(buildReport(error, "render_error", { appVersion: appVersion(), screen: currentScreen(), fatal: false }));
  }, [error]);
  // The providers may be what failed, so this screen uses the defaults directly.
  const t = translator("fa").t;
  const th = makeTheme("light");
  return (
    <View style={{ flex: 1, justifyContent: "center", padding: 24, gap: 16, backgroundColor: th.c.bg }}>
      <Text size="title">{t("این صفحه باز نشد", "This screen could not open")}</Text>
      <Text muted>{t("گزارش خطا برای مدرسه فرستاده شد. دوباره امتحان کنید.", "A report went to your school. Please try again.")}</Text>
      <Button label={t("تلاش دوباره", "Try again")} onPress={() => void retry()} />
    </View>
  );
}

function Shell() {
  const { state, prefs } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const server = state.status === "signed_in" ? state.server : (prefs.server ?? bakedServer);
  useEffect(() => {
    setReportContext({ screen: pathname, server });
  }, [pathname, server]);

  useEffect(() => {
    void crashReporter.flush();
  }, [state.status]);

  // A tapped notification opens its screen (only inside the app; links never leave it).
  useEffect(() => {
    const sub = Notifications.addNotificationResponseReceivedListener((r) => {
      const link = (r.notification.request.content.data as { link?: string } | undefined)?.link;
      router.push(routeForLink(link).route as never);
    });
    return () => sub.remove();
  }, [router]);

  return (
    <I18nProvider lang={prefs.lang}>
      <ThemeProvider pref={prefs.theme}>
        <Frame />
      </ThemeProvider>
    </I18nProvider>
  );
}

function Frame() {
  const th = useTheme();
  const { rtl, t } = useT();
  const { state } = useAuth();
  useEffect(() => {
    if (state.status !== "starting") void SplashScreen.hideAsync().catch(() => undefined);
  }, [state.status]);
  const header = useMemo(
    () => ({
      headerStyle: { backgroundColor: th.c.surface },
      headerTintColor: th.c.text,
      headerTitleStyle: { fontFamily: th.font.bold },
      contentStyle: { backgroundColor: th.c.bg },
    }),
    [th],
  );
  if (state.status === "starting") return <View style={{ flex: 1, backgroundColor: th.c.bg }} />;
  return (
    <View style={{ flex: 1, direction: rtl ? "rtl" : "ltr", backgroundColor: th.c.bg }}>
      <StatusBar style={th.scheme === "dark" ? "light" : "dark"} />
      <Stack screenOptions={header}>
        <Stack.Screen name="index" options={{ headerShown: false }} />
        <Stack.Screen name="login" options={{ headerShown: false, title: t("ورود", "Sign in") }} />
        <Stack.Screen name="(app)" options={{ headerShown: false }} />
      </Stack>
    </View>
  );
}

export default function RootLayout() {
  const [fontsLoaded, fontError] = useFonts({ Vazirmatn_400Regular, Vazirmatn_700Bold });
  if (!fontsLoaded && !fontError) return null;
  return (
    <SafeAreaProvider>
      <AuthProvider bakedServer={bakedServer}>
        <Shell />
      </AuthProvider>
    </SafeAreaProvider>
  );
}

