import { must, type Schemas } from "@school/api-client";
import { useRef, useState } from "react";
import { FlatList, KeyboardAvoidingView, Platform, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { useT } from "@/src/i18n";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Banner, Button, errorText, Field, Text } from "@/src/ui";

type Msg = Schemas["school_api__modules__ai__schemas__MessageOut"];
type Mode = Schemas["TutorAsk"]["mode"];

const MODES: [NonNullable<Mode>, string, string][] = [
  ["explain", "توضیح", "Explain"],
  ["hint", "راهنمایی", "Hint"],
  ["solve_steps", "حل مرحله‌ای", "Step by step"],
  ["check_mistake", "اشتباهم کجاست", "Check my work"],
  ["practice", "تمرین", "Practice"],
];

export default function Tutor() {
  const { t } = useT();
  const th = useTheme();
  const { session, tenantId } = useSignedIn();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [mode, setMode] = useState<NonNullable<Mode>>("explain");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const list = useRef<FlatList<Msg>>(null);

  const ask = async () => {
    const message = text.trim();
    if (!message) return;
    setBusy(true);
    setError(null);
    try {
      const r = await must(
        session.api.POST("/api/v1/tenants/{tenant_id}/ai/tutor", {
          params: { path: { tenant_id: tenantId } },
          body: { message, mode, conversation_id: conversationId },
        }),
      );
      setConversationId(r.conversation_id);
      setMessages((m) => [...m, r.question, r.answer]);
      setText("");
      setTimeout(() => list.current?.scrollToEnd({ animated: true }), 50);
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };

  const feedback = async (m: Msg, helpful: boolean) => {
    try {
      const updated = await must(
        session.api.PUT("/api/v1/tenants/{tenant_id}/ai/messages/{message_id}/feedback", { params: { path: { tenant_id: tenantId, message_id: m.id } }, body: { helpful } }),
      );
      setMessages((all) => all.map((x) => (x.id === m.id ? updated : x)));
    } catch (e) {
      setError(errorText(e, t));
    }
  };

  return (
    <SafeAreaView edges={["left", "right", "bottom"]} style={{ flex: 1, backgroundColor: th.c.bg }}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined} keyboardVerticalOffset={90}>
        <FlatList
          ref={list}
          data={messages}
          keyExtractor={(m) => m.id}
          contentContainerStyle={{ padding: th.space.lg, gap: th.space.md }}
          ListHeaderComponent={
            <Text muted>
              {t(
                "معلم هوشمند گام‌به‌گام کمک می‌کند و جواب آماده تکلیف نمی‌دهد. پاسخ‌ها را با منبع درس بسنجید.",
                "The tutor helps step by step and does not hand out homework answers. Check answers against your course material.",
              )}
            </Text>
          }
          renderItem={({ item: m }) => {
            const mine = m.role === "user";
            return (
              <View
                style={{
                  alignSelf: mine ? "flex-end" : "flex-start",
                  maxWidth: "88%",
                  backgroundColor: mine ? th.c.primary : th.c.surface,
                  borderColor: th.c.border,
                  borderWidth: mine ? 0 : 1,
                  borderRadius: th.radius.lg,
                  padding: th.space.md,
                  gap: th.space.xs,
                }}
              >
                <Text style={mine ? { color: th.c.onPrimary } : undefined}>{m.content}</Text>
                {m.citations.length ? (
                  <Text size="caption" muted>
                    {t("منبع: ", "Source: ")}
                    {m.citations.map((c) => `[${c.n}] ${c.title}`).join("، ")}
                  </Text>
                ) : null}
                {!mine ? (
                  <View style={{ flexDirection: "row", gap: th.space.sm }}>
                    <Button label={m.helpful === true ? t("مفید بود ✓", "Helpful ✓") : t("مفید بود", "Helpful")} variant="secondary" onPress={() => void feedback(m, true)} />
                    <Button label={m.helpful === false ? t("مفید نبود ✓", "Not helpful ✓") : t("مفید نبود", "Not helpful")} variant="secondary" onPress={() => void feedback(m, false)} />
                  </View>
                ) : null}
              </View>
            );
          }}
        />
        <View style={{ padding: th.space.md, gap: th.space.sm, borderTopWidth: 1, borderColor: th.c.border, backgroundColor: th.c.surface }}>
          {error ? <Banner tone="danger" text={error} /> : null}
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: th.space.xs }} accessibilityRole="radiogroup" accessibilityLabel={t("نوع کمک", "Kind of help")}>
            {MODES.map(([v, fa, en]) => (
              <Button key={v} label={t(fa, en)} variant={mode === v ? "primary" : "secondary"} onPress={() => setMode(v)} />
            ))}
          </View>
          <Field label={t("سؤال شما", "Your question")} value={text} onChangeText={setText} multiline maxLength={4000} />
          <Button label={t("بپرس", "Ask")} busy={busy} disabled={!text.trim()} onPress={() => void ask()} />
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
