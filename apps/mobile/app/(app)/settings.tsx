import { must } from "@school/api-client";
import * as Device from "expo-device";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Alert, Platform, View } from "react-native";

import { tenantPath, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { registerPush, type PushOutcome } from "@/src/push";
import { appVersion, useAuth, useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Banner, Button, Card, errorText, Resource, Row, Screen, Section, Text } from "@/src/ui";

function Choice<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  const th = useTheme();
  return (
    <View style={{ flexDirection: "row", gap: th.space.sm }} accessibilityRole="radiogroup">
      {options.map(([v, label]) => (
        <View key={v} style={{ flex: 1 }}>
          <Button label={label} variant={value === v ? "primary" : "secondary"} onPress={() => onChange(v)} />
        </View>
      ))}
    </View>
  );
}

export default function Settings() {
  const { t, num } = useT();
  const router = useRouter();
  const { prefs, setPrefs, signOut, selectTenant } = useAuth();
  const { session, tenantId, user, server } = useSignedIn();
  const [push, setPush] = useState<PushOutcome | "error" | null>(null);
  const [busy, setBusy] = useState(false);
  const devices = useTenantData("push-devices", (s, tid) => must(s.api.GET("/api/v1/tenants/{tenant_id}/push/devices", tenantPath(tid))));

  const enablePush = async () => {
    setBusy(true);
    try {
      setPush(await registerPush(session, tenantId, appVersion(), Device.modelName ?? Platform.OS));
      void devices.reload();
    } catch {
      setPush("error");
    } finally {
      setBusy(false);
    }
  };

  const pushText: Record<PushOutcome | "error", string> = {
    registered: t("اعلان روی این گوشی روشن شد.", "Notifications are on for this phone."),
    not_offered: t("مدرسه هنوز اعلان گوشی را راه‌اندازی نکرده است.", "Your school has not set up phone notifications yet."),
    denied: t("اجازه اعلان داده نشد. از تنظیمات گوشی می‌توانید آن را روشن کنید.", "Notifications are not allowed. You can turn them on in the phone's settings."),
    unsupported: t("اعلان در iOS هنوز آماده نیست؛ اعلان‌ها در صندوق برنامه دیده می‌شوند.", "Notifications on iOS are not ready yet; they still appear in the app's inbox."),
    error: t("روشن کردن اعلان انجام نشد.", "Turning on notifications failed."),
  };

  const removeDevice = async (id: string) => {
    try {
      await must(session.api.DELETE("/api/v1/tenants/{tenant_id}/push/devices/{device_id}", { params: { path: { tenant_id: tenantId, device_id: id } } }));
      void devices.reload();
    } catch (e) {
      Alert.alert(errorText(e, t));
    }
  };

  const confirmSignOut = () =>
    Alert.alert(t("خروج از حساب", "Sign out"), t("پاسخ‌های ذخیره‌شده و نسخه‌های بدون اتصال از این گوشی پاک می‌شوند.", "Saved copies on this phone are removed."), [
      { text: t("انصراف", "Cancel"), style: "cancel" },
      {
        text: t("خروج", "Sign out"),
        style: "destructive",
        onPress: () =>
          void signOut().then(() => router.replace("/login")),
      },
    ]);

  return (
    <Screen>
      <Section title={t("ظاهر", "Appearance")}>
        <Card>
          <Text bold>{t("زبان", "Language")}</Text>
          <Choice value={prefs.lang} options={[["fa", "فارسی"], ["en", "English"]]} onChange={(lang) => void setPrefs({ lang })} />
          <Text bold>{t("پوسته", "Theme")}</Text>
          <Choice
            value={prefs.theme}
            options={[
              ["system", t("مثل گوشی", "System")],
              ["light", t("روشن", "Light")],
              ["dark", t("تیره", "Dark")],
            ]}
            onChange={(theme) => void setPrefs({ theme })}
          />
        </Card>
      </Section>

      {user.memberships.length > 1 ? (
        <Section title={t("مدرسه یا سازمان", "School or organisation")}>
          {user.memberships.map((m) => (
            <Row key={m.tenant_id} title={m.tenant_name} subtitle={m.tenant_id === tenantId ? t("در حال استفاده", "In use") : undefined} onPress={() => void selectTenant(m.tenant_id)} />
          ))}
        </Section>
      ) : null}

      <Section title={t("اعلان‌ها", "Notifications")}>
        <Card>
          {push ? <Banner tone={push === "registered" ? "neutral" : "danger"} text={pushText[push]} /> : null}
          <Button label={t("روشن کردن اعلان روی این گوشی", "Turn on notifications for this phone")} busy={busy} onPress={() => void enablePush()} />
        </Card>
        <Resource state={devices.state} reload={() => void devices.reload()}>
          {(rows) =>
            rows.map((d) => (
              <Row
                key={d.id}
                title={d.label || (d.platform === "android" ? "Android" : "iOS")}
                subtitle={d.app_version ? t(`نسخه ${num(d.app_version)}`, `Version ${d.app_version}`) : undefined}
                trailing={<Button label={t("حذف", "Remove")} variant="secondary" onPress={() => void removeDevice(d.id)} />}
              />
            ))
          }
        </Resource>
      </Section>

      <Section title={t("حساب", "Account")}>
        <Card>
          <Text bold>{user.display_name}</Text>
          <Text muted>{user.email}</Text>
          <Text size="caption" muted>
            {server}
          </Text>
          {!user.mfa_enabled ? (
            <Text size="caption" muted>
              {t("ورود دومرحله‌ای را از نسخه وب روشن کنید.", "Turn on two-step sign-in from the web app.")}
            </Text>
          ) : null}
        </Card>
        <Button label={t("خروج از حساب", "Sign out")} variant="danger" onPress={confirmSignOut} />
        <Text size="caption" muted style={{ textAlign: "center" }}>
          {t(`نسخه ${num(appVersion())}`, `Version ${appVersion()}`)}
        </Text>
      </Section>
    </Screen>
  );
}
