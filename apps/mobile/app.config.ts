import type { ConfigContext, ExpoConfig } from "expo/config";

/**
 * Build settings come from the environment so one source tree serves every school that runs
 * its own copy (ADR-0023). Nothing here is secret: the FCM file and the signing keys are given
 * to the build by CI or EAS and are never committed (see docs/mobile/README.md).
 */
const env = process.env;
const appId = env.SCHOOL_APP_ID ?? "app.schoolai.mobile";

export default ({ config }: ConfigContext): ExpoConfig => ({
  ...config,
  name: env.SCHOOL_APP_NAME ?? "مدرسه هوشمند",
  slug: "school-ai-platform",
  version: env.SCHOOL_APP_VERSION ?? "1.0.0",
  orientation: "default",
  scheme: env.SCHOOL_APP_SCHEME ?? "schoolai",
  userInterfaceStyle: "automatic",
  icon: "./assets/icon.png",
  ios: {
    bundleIdentifier: appId,
    supportsTablet: true,
    buildNumber: env.SCHOOL_BUILD_NUMBER ?? "1",
    infoPlist: {
      NSCameraUsageDescription: "برای روشن کردن دوربین در کلاس زنده",
      NSMicrophoneUsageDescription: "برای صحبت در کلاس زنده",
      ITSAppUsesNonExemptEncryption: false,
    },
    ...(env.SCHOOL_IOS_GOOGLE_SERVICES ? { googleServicesFile: env.SCHOOL_IOS_GOOGLE_SERVICES } : {}),
  },
  android: {
    package: appId,
    versionCode: Number(env.SCHOOL_BUILD_NUMBER ?? "1"),
    adaptiveIcon: { foregroundImage: "./assets/adaptive-icon.png", backgroundColor: "#1d4ed8" },
    allowBackup: false,
    permissions: [
      "android.permission.CAMERA",
      "android.permission.RECORD_AUDIO",
      "android.permission.MODIFY_AUDIO_SETTINGS",
      "android.permission.ACCESS_NETWORK_STATE",
      "android.permission.POST_NOTIFICATIONS",
    ],
    blockedPermissions: ["android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE"],
    ...(env.SCHOOL_ANDROID_GOOGLE_SERVICES ? { googleServicesFile: env.SCHOOL_ANDROID_GOOGLE_SERVICES } : {}),
  },
  web: { bundler: "metro", output: "single" },
  plugins: [
    "expo-router",
    ["expo-splash-screen", { image: "./assets/splash.png", imageWidth: 200, resizeMode: "contain", backgroundColor: "#f6f5f1", dark: { backgroundColor: "#111318" } }],
    "expo-font",
    ["expo-secure-store", { configureAndroidBackup: true, faceIDPermission: false }],
    ["expo-notifications", { color: "#0f5f58" }],
    "expo-localization",
    "@livekit/react-native-expo-plugin",
    [
      "expo-build-properties",
      {
        android: { minSdkVersion: 26, usesCleartextTraffic: false },
        ios: { deploymentTarget: "16.4" },
      },
    ],
  ],
  experiments: { typedRoutes: false },
  extra: {
    supportsRTL: true,
    apiUrl: env.EXPO_PUBLIC_API_URL ?? null,
  },
});
