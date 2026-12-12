import { useRouter } from "expo-router";

import { myExams, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { examStateLabel } from "@/src/labels";
import { Badge, Empty, Resource, Row, Screen } from "@/src/ui";

export default function Exams() {
  const { t, num, relative } = useT();
  const router = useRouter();
  const { state, reload } = useTenantData("exams", myExams);
  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) => {
          if (!rows.length) return <Empty text={t("آزمونی برای شما نیست.", "No exams for you.")} />;
          const order = { open: 0, upcoming: 1, closed: 2 } as Record<string, number>;
          return [...rows]
            .sort((a, b) => (order[a.state] ?? 3) - (order[b.state] ?? 3) || a.opens_at.localeCompare(b.opens_at))
            .map((e) => (
              <Row
                key={e.id}
                testID={`exam-${e.id}`}
                title={e.title}
                subtitle={`${e.subject_name} · ${num(e.duration_minutes)} ${t("دقیقه", "min")} · ${
                  e.state === "upcoming" ? relative(e.opens_at) : e.state === "open" ? `${t("تا", "until")} ${relative(e.closes_at)}` : e.score !== null ? `${num(e.score)}/${num(e.max_score)}` : examStateLabel(e.state, t)
                }`}
                trailing={<Badge label={e.open_attempt_id ? t("ادامه", "Resume") : examStateLabel(e.state, t)} tone={e.state === "open" ? "primary" : "neutral"} />}
                onPress={() => router.push(`/exam/${e.id}`)}
              />
            ));
        }}
      </Resource>
    </Screen>
  );
}
