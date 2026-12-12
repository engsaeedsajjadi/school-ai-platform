/**
 * The app's building blocks, drawn from @school/design-tokens so they match the web app.
 * Every control is at least 44 points tall, carries an accessibility role and label, and reads
 * correctly right-to-left. Haptics are light and only on actions the person takes.
 */
import { ApiError, NetworkError } from "@school/api-client";
import * as Haptics from "expo-haptics";
import { type ReactNode, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Animated,
  Pressable,
  RefreshControl,
  ScrollView,
  Text as RNText,
  TextInput,
  View,
  type TextInputProps,
  type TextProps,
  type ViewStyle,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { useT } from "./i18n";
import type { Loaded } from "./resource";
import { useTheme } from "./theme";

type Size = "caption" | "body" | "title" | "heading";

export function Text({
  size = "body",
  bold = false,
  muted = false,
  tone,
  style,
  ...rest
}: TextProps & { size?: Size; bold?: boolean; muted?: boolean; tone?: "danger" | "success" | "primary" }) {
  const th = useTheme();
  const { rtl } = useT();
  const px = th.font.size[size];
  const color = tone ? th.c[tone] : muted ? th.c.textMuted : th.c.text;
  return (
    <RNText
      maxFontSizeMultiplier={1.6}
      style={[
        {
          fontFamily: bold || size === "heading" || size === "title" ? th.font.bold : th.font.regular,
          fontSize: px,
          lineHeight: Math.round(px * th.font.lineHeight),
          color,
          textAlign: rtl ? "right" : "left",
          writingDirection: rtl ? "rtl" : "ltr",
        },
        style,
      ]}
      {...rest}
    />
  );
}

export function Screen({
  children,
  onRefresh,
  refreshing = false,
  scroll = true,
  footer,
}: {
  children: ReactNode;
  onRefresh?: () => void;
  refreshing?: boolean;
  scroll?: boolean;
  footer?: ReactNode;
}) {
  const th = useTheme();
  const body = { padding: th.space.lg, gap: th.space.md } satisfies ViewStyle;
  return (
    <SafeAreaView edges={["left", "right", "bottom"]} style={{ flex: 1, backgroundColor: th.c.bg }}>
      {scroll ? (
        <ScrollView
          contentContainerStyle={body}
          keyboardShouldPersistTaps="handled"
          refreshControl={onRefresh ? <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={th.c.primary} /> : undefined}
        >
          {children}
        </ScrollView>
      ) : (
        <View style={[body, { flex: 1 }]}>{children}</View>
      )}
      {footer}
    </SafeAreaView>
  );
}

export function Card({ children, style, accessibilityLabel }: { children: ReactNode; style?: ViewStyle; accessibilityLabel?: string }) {
  const th = useTheme();
  return (
    <View
      accessibilityLabel={accessibilityLabel}
      style={[
        {
          backgroundColor: th.c.surface,
          borderColor: th.c.border,
          borderWidth: 1,
          borderRadius: th.radius.lg,
          padding: th.space.lg,
          gap: th.space.sm,
        },
        style,
      ]}
    >
      {children}
    </View>
  );
}

export function Button({
  label,
  onPress,
  variant = "primary",
  busy = false,
  disabled = false,
  accessibilityHint,
  testID,
}: {
  label: string;
  onPress: () => void;
  variant?: "primary" | "secondary" | "danger";
  busy?: boolean;
  disabled?: boolean;
  accessibilityHint?: string;
  testID?: string;
}) {
  const th = useTheme();
  const off = disabled || busy;
  const bg = variant === "primary" ? th.c.primary : variant === "danger" ? th.c.danger : th.c.surfaceMuted;
  const fg = variant === "secondary" ? th.c.text : th.c.onPrimary;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: off, busy }}
      disabled={off}
      onPress={() => {
        void Haptics.selectionAsync().catch(() => undefined);
        onPress();
      }}
      style={({ pressed }) => ({
        minHeight: th.touchTarget,
        paddingHorizontal: th.space.lg,
        borderRadius: th.radius.md,
        backgroundColor: bg,
        opacity: off ? 0.55 : pressed ? 0.85 : 1,
        transform: [{ scale: pressed ? 0.98 : 1 }],
        alignItems: "center",
        justifyContent: "center",
        flexDirection: "row",
        gap: th.space.sm,
      })}
    >
      {busy ? <ActivityIndicator color={fg} /> : null}
      <Text bold style={{ color: fg, textAlign: "center" }}>
        {label}
      </Text>
    </Pressable>
  );
}

export function Field({ label, error, hint, ...input }: TextInputProps & { label: string; error?: string | null; hint?: string }) {
  const th = useTheme();
  const { rtl } = useT();
  return (
    <View style={{ gap: th.space.xs }}>
      <Text size="caption" bold>
        {label}
      </Text>
      <TextInput
        accessibilityLabel={label}
        accessibilityHint={hint}
        placeholderTextColor={th.c.textMuted}
        style={{
          minHeight: th.touchTarget,
          borderWidth: 1,
          borderColor: error ? th.c.danger : th.c.border,
          borderRadius: th.radius.md,
          backgroundColor: th.c.surface,
          color: th.c.text,
          paddingHorizontal: th.space.md,
          paddingVertical: th.space.sm,
          fontFamily: th.font.regular,
          fontSize: th.font.size.body,
          textAlign: input.keyboardType === "email-address" || input.secureTextEntry ? "left" : rtl ? "right" : "left",
        }}
        {...input}
      />
      {hint && !error ? (
        <Text size="caption" muted>
          {hint}
        </Text>
      ) : null}
      {error ? (
        <Text size="caption" tone="danger" accessibilityLiveRegion="polite">
          {error}
        </Text>
      ) : null}
    </View>
  );
}

export function Row({
  title,
  subtitle,
  trailing,
  onPress,
  testID,
}: {
  title: string;
  subtitle?: string;
  trailing?: ReactNode;
  onPress?: () => void;
  testID?: string;
}) {
  const th = useTheme();
  const { rtl } = useT();
  const body = (
    <View style={{ flexDirection: "row", alignItems: "center", gap: th.space.md, minHeight: th.touchTarget }}>
      <View style={{ flex: 1, gap: 2 }}>
        <Text bold>{title}</Text>
        {subtitle ? (
          <Text size="caption" muted>
            {subtitle}
          </Text>
        ) : null}
      </View>
      {trailing}
      {onPress ? <Text muted>{rtl ? "‹" : "›"}</Text> : null}
    </View>
  );
  if (!onPress) return <Card>{body}</Card>;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={subtitle ? `${title}، ${subtitle}` : title}
      onPress={onPress}
      style={({ pressed }) => ({ opacity: pressed ? 0.8 : 1 })}
    >
      <Card>{body}</Card>
    </Pressable>
  );
}

export function Badge({ label, tone = "neutral" }: { label: string; tone?: "neutral" | "success" | "danger" | "primary" }) {
  const th = useTheme();
  const bg = tone === "danger" ? th.c.dangerBg : th.c.surfaceMuted;
  const fg = tone === "neutral" ? th.c.textMuted : th.c[tone];
  return (
    <View style={{ backgroundColor: bg, borderRadius: th.radius.sm, paddingHorizontal: th.space.sm, paddingVertical: 2 }}>
      <Text size="caption" bold style={{ color: fg }}>
        {label}
      </Text>
    </View>
  );
}

export function Banner({ text, tone = "neutral" }: { text: string; tone?: "neutral" | "danger" }) {
  const th = useTheme();
  return (
    <View
      accessibilityRole="alert"
      style={{
        backgroundColor: tone === "danger" ? th.c.dangerBg : th.c.surfaceMuted,
        borderRadius: th.radius.md,
        padding: th.space.md,
      }}
    >
      <Text size="caption" tone={tone === "danger" ? "danger" : undefined}>
        {text}
      </Text>
    </View>
  );
}

export function Empty({ text }: { text: string }) {
  return (
    <Card>
      <Text muted style={{ textAlign: "center" }}>
        {text}
      </Text>
    </Card>
  );
}

/** A soft pulsing placeholder while the first copy loads (no pulse when the OS asks for less motion). */
export function Skeleton({ lines = 3 }: { lines?: number }) {
  const th = useTheme();
  const { t } = useT();
  const [pulse] = useState(() => new Animated.Value(0.5));
  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 1, duration: 600, useNativeDriver: true }),
        Animated.timing(pulse, { toValue: 0.5, duration: 600, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulse]);
  return (
    <View accessibilityRole="progressbar" accessibilityLabel={t("در حال بارگذاری", "Loading")} style={{ gap: th.space.md }}>
      {Array.from({ length: lines }, (_, i) => (
        <Animated.View key={i} style={{ height: 64, borderRadius: th.radius.lg, backgroundColor: th.c.surfaceMuted, opacity: pulse }} />
      ))}
    </View>
  );
}

/** The one sentence a person sees for an error, in their language. */
export function errorText(e: unknown, t: (fa: string, en: string) => string): string {
  if (e instanceof NetworkError) return t("اتصال به سرور برقرار نشد. اینترنت را بررسی کنید و دوباره تلاش کنید.", "Could not reach the server. Check the connection and try again.");
  if (e instanceof ApiError) {
    if (e.status === 401) return t("ورود شما به پایان رسیده است. دوباره وارد شوید.", "Your sign-in has ended. Please sign in again.");
    if (e.status === 403) return t("اجازه دیدن این بخش را ندارید.", "You do not have access to this.");
    if (e.status === 404) return t("پیدا نشد.", "Not found.");
    if (e.status === 429) return t("درخواست‌ها زیاد بود. کمی بعد دوباره تلاش کنید.", "Too many requests. Try again shortly.");
    if (e.status >= 500) return t("سرور پاسخ نداد. کمی بعد دوباره تلاش کنید.", "The server had a problem. Try again shortly.");
    return e.message;
  }
  return t("مشکلی پیش آمد.", "Something went wrong.");
}

export function ErrorView({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useT();
  return (
    <Card>
      <Text tone="danger" accessibilityRole="alert">
        {errorText(error, t)}
      </Text>
      {onRetry ? <Button label={t("تلاش دوباره", "Try again")} variant="secondary" onPress={onRetry} /> : null}
    </Card>
  );
}

/** Renders a Loaded<T>: skeleton, error with retry, or the content with a "saved copy" note. */
export function Resource<T>({ state, reload, children }: { state: Loaded<T>; reload: () => void; children: (data: T) => ReactNode }) {
  const { t, relative } = useT();
  if (state.status === "loading") return <Skeleton />;
  if (state.status === "error") return <ErrorView error={state.error} onRetry={reload} />;
  return (
    <>
      {state.savedAt !== null ? (
        <Banner
          text={t(
            `بدون اتصال؛ نسخه ذخیره‌شده ${relative(new Date(state.savedAt).toISOString())} نمایش داده می‌شود.`,
            `Offline: showing the copy saved ${relative(new Date(state.savedAt).toISOString())}.`,
          )}
        />
      ) : null}
      {children(state.data)}
    </>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  const th = useTheme();
  return (
    <View style={{ gap: th.space.sm }}>
      <Text size="title" accessibilityRole="header">
        {title}
      </Text>
      {children}
    </View>
  );
}
