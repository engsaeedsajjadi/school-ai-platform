import { must } from "@school/api-client";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, View } from "react-native";

import { tenantPath, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { routeForLink } from "@/src/links";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Banner, Button, Card, Empty, errorText, Resource, Screen, Text } from "@/src/ui";

export default function Inbox() {
  const { t, relative } = useT();
  const th = useTheme();
  const router = useRouter();
  const { session, tenantId } = useSignedIn();
  const [error, setError] = useState<string | null>(null);
  const { state, reload } = useTenantData("inbox", (s, tid) => must(s.api.GET("/api/v1/tenants/{tenant_id}/notifications", tenantPath(tid))));

  const markRead = async (ids: string[] | null) => {
    try {
      await must(session.api.POST("/api/v1/tenants/{tenant_id}/notifications/read", { ...tenantPath(tenantId), body: { ids } }));
      void reload();
    } catch (e) {
      setError(errorText(e, t));
    }
  };

  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      {error ? <Banner tone="danger" text={error} /> : null}
      <Resource state={state} reload={() => void reload()}>
        {(rows) => {
          if (!rows.length) return <Empty text={t("اعلانی ندارید.", "No notifications.")} />;
          const unread = rows.filter((n) => !n.read_at).length;
          return (
            <>
              {unread ? <Button label={t("علامت خوانده‌شده برای همه", "Mark all as read")} variant="secondary" onPress={() => void markRead(null)} /> : null}
              {rows.map((n) => (
                <Pressable
                  key={n.id}
                  accessibilityRole="button"
                  accessibilityLabel={`${n.read_at ? "" : t("خوانده‌نشده: ", "Unread: ")}${n.title}`}
                  onPress={() => {
                    if (!n.read_at) void markRead([n.id]);
                    router.push(routeForLink(n.link).route as never);
                  }}
                >
                  <Card style={n.read_at ? undefined : { borderColor: th.c.primary, borderWidth: 2 }}>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", gap: th.space.sm }}>
                      <Text bold style={{ flex: 1 }}>
                        {n.title}
                      </Text>
                      <Text size="caption" muted>
                        {relative(n.created_at)}
                      </Text>
                    </View>
                    <Text>{n.body}</Text>
                  </Card>
                </Pressable>
              ))}
            </>
          );
        }}
      </Resource>
    </Screen>
  );
}
