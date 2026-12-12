import { must, type Schemas } from "@school/api-client";
import { useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import { useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Banner, Button, Empty, errorText, Field, Resource, Screen, Text } from "@/src/ui";

type Msg = Schemas["school_api__modules__portal__schemas__MessageOut"];

export default function Conversation() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, dateTime } = useT();
  const th = useTheme();
  const { session, tenantId } = useSignedIn();
  const path = { params: { path: { tenant_id: tenantId, conversation_id: id } } };
  const { state, reload } = useTenantData(`conversation:${id}`, (s, tenant) => must(s.api.GET("/api/v1/tenants/{tenant_id}/conversations/{conversation_id}/messages", { params: { path: { tenant_id: tenant, conversation_id: id } } })), [id]);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      await must(session.api.POST("/api/v1/tenants/{tenant_id}/conversations/{conversation_id}/messages", { ...path, body: { body: body.trim() } }));
      setBody("");
      await reload();
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Screen
      onRefresh={() => void reload()}
      footer={
        <View style={{ padding: th.space.md, gap: th.space.sm, borderTopWidth: 1, borderColor: th.c.border, backgroundColor: th.c.surface }}>
          {error ? <Banner tone="danger" text={error} /> : null}
          <Field label={t("پاسخ شما", "Your reply")} value={body} onChangeText={setBody} multiline maxLength={4000} />
          <Button label={t("ارسال", "Send")} busy={busy} disabled={!body.trim()} onPress={() => void send()} />
        </View>
      }
    >
      <Resource state={state} reload={() => void reload()}>
        {(rows: Msg[]) =>
          rows.length ? (
            rows.map((m) => (
              <View
                key={m.id}
                style={{
                  alignSelf: m.mine ? "flex-end" : "flex-start",
                  maxWidth: "88%",
                  backgroundColor: m.mine ? th.c.primary : th.c.surface,
                  borderColor: th.c.border,
                  borderWidth: m.mine ? 0 : 1,
                  borderRadius: th.radius.lg,
                  padding: th.space.md,
                }}
              >
                <Text size="caption" style={m.mine ? { color: th.c.onPrimary } : undefined} muted={!m.mine}>
                  {m.sender_name} · {dateTime(m.created_at)}
                </Text>
                <Text style={m.mine ? { color: th.c.onPrimary } : undefined}>{m.body}</Text>
              </View>
            ))
          ) : (
            <Empty text={t("هنوز پیامی نیست.", "No messages yet.")} />
          )
        }
      </Resource>
    </Screen>
  );
}
