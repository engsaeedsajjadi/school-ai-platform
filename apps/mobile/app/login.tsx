import { ApiError } from "@school/api-client";
import Constants from "expo-constants";
import { useRouter } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, View } from "react-native";

import { ServerAddressError } from "@/src/config";
import { useT } from "@/src/i18n";
import { useAuth } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Banner, Button, Card, errorText, Field, Screen, Text } from "@/src/ui";

const baked = (Constants.expoConfig?.extra?.apiUrl as string | null | undefined) ?? null;

export default function Login() {
  const { t } = useT();
  const th = useTheme();
  const router = useRouter();
  const { state, prefs, signIn, verifyMfa } = useAuth();
  const [server, setServer] = useState(prefs.server ?? baked ?? "");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [step, setStep] = useState<"password" | "mfa">("password");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const explain = (e: unknown): string => {
    if (e instanceof ServerAddressError)
      return e.reason === "insecure"
        ? t("نشانی سرور باید با https شروع شود.", "The server address must use https.")
        : t("نشانی سرور درست نیست.", "That server address is not valid.");
    if (e instanceof ApiError && e.status === 401)
      return step === "password" ? t("ایمیل یا رمز عبور درست نیست.", "Wrong email or password.") : t("کد درست نیست.", "That code is not right.");
    if (e instanceof ApiError && e.code === "too_many_attempts")
      return t("تلاش‌های ناموفق زیاد بود. کمی بعد دوباره امتحان کنید.", "Too many failed attempts. Try again later.");
    return errorText(e, t);
  };

  const submit = async () => {
    setError(null);
    setBusy(true);
    try {
      if (step === "password") {
        const r = await signIn(server, email, password);
        setPassword("");
        if (r === "mfa") return setStep("mfa");
      } else {
        await verifyMfa(code);
      }
      router.replace("/home");
    } catch (e) {
      setError(explain(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: th.c.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Screen>
        <View style={{ paddingTop: th.space.xxl, gap: th.space.sm }}>
          <Text size="heading" accessibilityRole="header">
            {t("مدرسه هوشمند", "School AI")}
          </Text>
          <Text muted>{t("با حسابی که مدرسه به شما داده وارد شوید.", "Sign in with the account your school gave you.")}</Text>
        </View>
        {state.status === "signed_out" && state.reason === "expired" ? (
          <Banner text={t("ورود شما به پایان رسید. دوباره وارد شوید.", "Your sign-in ended. Please sign in again.")} />
        ) : null}
        <Card>
          {step === "password" ? (
            <>
              {baked ? null : (
                <Field
                  label={t("نشانی سرور مدرسه", "School server address")}
                  hint={t("مثلاً school.example.ir", "For example school.example.com")}
                  value={server}
                  onChangeText={setServer}
                  autoCapitalize="none"
                  autoCorrect={false}
                  keyboardType="url"
                  textContentType="URL"
                  testID="server"
                />
              )}
              <Field
                label={t("ایمیل", "Email")}
                value={email}
                onChangeText={setEmail}
                autoCapitalize="none"
                autoCorrect={false}
                keyboardType="email-address"
                textContentType="username"
                autoComplete="email"
                testID="email"
              />
              <Field
                label={t("رمز عبور", "Password")}
                value={password}
                onChangeText={setPassword}
                secureTextEntry
                textContentType="password"
                autoComplete="current-password"
                onSubmitEditing={() => void submit()}
                testID="password"
              />
            </>
          ) : (
            <Field
              label={t("کد شش‌رقمی برنامه احراز هویت", "Six-digit code from your authenticator app")}
              value={code}
              onChangeText={setCode}
              keyboardType="number-pad"
              textContentType="oneTimeCode"
              autoComplete="one-time-code"
              maxLength={8}
              autoFocus
              testID="code"
            />
          )}
          {error ? <Banner tone="danger" text={error} /> : null}
          <Button
            testID="submit"
            label={step === "password" ? t("ورود", "Sign in") : t("تأیید", "Verify")}
            busy={busy}
            disabled={step === "password" ? !email || !password || (!baked && !server) : code.length < 6}
            onPress={() => void submit()}
          />
          {step === "mfa" ? (
            <Button label={t("بازگشت", "Back")} variant="secondary" onPress={() => (setStep("password"), setCode(""))} />
          ) : null}
        </Card>
        <Text size="caption" muted>
          {t(
            "رمز عبور روی گوشی ذخیره نمی‌شود. اگر رمز را فراموش کرده‌اید، از مدیر مدرسه بخواهید آن را بازنشانی کند.",
            "Your password is not stored on the phone. If you forgot it, ask your school's administrator to reset it.",
          )}
        </Text>
      </Screen>
    </KeyboardAvoidingView>
  );
}
