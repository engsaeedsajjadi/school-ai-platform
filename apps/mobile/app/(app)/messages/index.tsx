import { must } from "@school/api-client";
import { useRouter } from "expo-router";

import { useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { Badge, Empty, Resource, Row, Screen } from "@/src/ui";

export default function Conversations() {
  const { t, relative } = useT();
  const router = useRouter();
  const { state, reload } = useTenantData("conversations", (s, tenant) => must(s.api.GET("/api/v1/tenants/{tenant_id}/conversations", { params: { path: { tenant_id: tenant } } })));
  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) =>
          rows.length ? (
            rows.map((c) => (
              <Row
                key={c.id}
                testID={`conversation-${c.id}`}
                title={c.subject}
                subtitle={`${c.my_side === "guardian" ? (c.teacher_name ?? t("دفتر مدرسه", "School office")) : c.guardian_name} · ${c.student_name} · ${relative(c.last_message_at)}`}
                trailing={c.unread ? <Badge label={t("تازه", "New")} tone="primary" /> : c.status === "closed" ? <Badge label={t("بسته", "Closed")} /> : undefined}
                onPress={() => router.push(`/messages/${c.id}`)}
              />
            ))
          ) : (
            <Empty text={t("گفتگویی ندارید.", "No conversations.")} />
          )
        }
      </Resource>
    </Screen>
  );
}
