/**
 * Push on the phone. Android receives through FCM, so the device's FCM token is registered with
 * the school's server (POST /push/devices), which sends through FCM HTTP v1 (ADR-0023).
 *
 * iOS: the server sends through FCM too, which needs an FCM token from the Firebase iOS SDK and
 * the school's own Apple push key in Firebase. That needs an Apple developer account, so iOS
 * does not register here yet and says so in Settings (EXECUTION_STATUS: BLOCKED).
 */
import { must, type Session } from "@school/api-client";
import * as Notifications from "expo-notifications";
import { AndroidImportance } from "expo-notifications";
import { Platform } from "react-native";

export type PushOutcome = "registered" | "not_offered" | "denied" | "unsupported";

export async function registerPush(session: Session, tenantId: string, appVersion: string, label: string): Promise<PushOutcome> {
  if (Platform.OS !== "android") return "unsupported";
  const config = await must(session.api.GET("/api/v1/tenants/{tenant_id}/push/config", { params: { path: { tenant_id: tenantId } } }));
  if (!config.native_enabled) return "not_offered";
  await Notifications.setNotificationChannelAsync("default", {
    name: "اعلان‌های مدرسه",
    importance: AndroidImportance.HIGH,
  });
  let perm = await Notifications.getPermissionsAsync();
  if (!perm.granted && perm.canAskAgain) perm = await Notifications.requestPermissionsAsync();
  if (!perm.granted) return "denied";
  const token = await Notifications.getDevicePushTokenAsync();
  await must(
    session.api.POST("/api/v1/tenants/{tenant_id}/push/devices", {
      params: { path: { tenant_id: tenantId } },
      body: { platform: "android", token: String(token.data), label: label.slice(0, 120), app_version: appVersion.slice(0, 32) },
    }),
  );
  return "registered";
}

/** Notifications that arrive while the app is open show as a banner, without sound. */
export function configureForeground(): void {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: true }),
  });
}
