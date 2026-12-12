import { useRouter } from "expo-router";

import { myLive, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { liveStatusLabel } from "@/src/labels";
import { Badge, Empty, Resource, Row, Screen } from "@/src/ui";

export default function LiveList() {
  const { t, relative, time } = useT();
  const router = useRouter();
  const { state, reload } = useTenantData("live", myLive);
  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) => {
          if (!rows.length) return <Empty text={t("کلاس زنده‌ای برنامه‌ریزی نشده است.", "No live classes are scheduled.")} />;
          const order = { live: 0, scheduled: 1, ended: 2, cancelled: 3 } as Record<string, number>;
          return [...rows]
            .sort((a, b) => (order[a.status] ?? 4) - (order[b.status] ?? 4) || a.scheduled_start_at.localeCompare(b.scheduled_start_at))
            .map((s) => (
              <Row
                key={s.id}
                testID={`live-${s.id}`}
                title={s.title}
                subtitle={`${s.subject_name ?? s.classroom_name} · ${s.status === "scheduled" ? relative(s.scheduled_start_at) : `${time(s.scheduled_start_at)}–${time(s.scheduled_end_at)}`}${s.teacher_name ? ` · ${s.teacher_name}` : ""}`}
                trailing={<Badge label={liveStatusLabel(s.status, t)} tone={s.status === "live" ? "primary" : "neutral"} />}
                onPress={s.can_join ? () => router.push(`/live/${s.id}`) : undefined}
              />
            ));
        }}
      </Resource>
    </Screen>
  );
}
