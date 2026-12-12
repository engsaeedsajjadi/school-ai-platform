import { myTimetable, useTenantData } from "@/src/data";
import { schoolWeekday, useT } from "@/src/i18n";
import { Empty, Resource, Row, Screen, Section } from "@/src/ui";

const WEEKDAYS: [string, string][] = [
  ["شنبه", "Saturday"],
  ["یکشنبه", "Sunday"],
  ["دوشنبه", "Monday"],
  ["سه‌شنبه", "Tuesday"],
  ["چهارشنبه", "Wednesday"],
  ["پنجشنبه", "Thursday"],
  ["جمعه", "Friday"],
];

export default function Timetable() {
  const { t, num } = useT();
  const { state, reload } = useTenantData("timetable", myTimetable);
  const today = schoolWeekday(new Date());
  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) => {
          if (!rows.length) return <Empty text={t("برنامه‌ای منتشر نشده است.", "No timetable has been published.")} />;
          const days = [0, 1, 2, 3, 4, 5, 6].filter((d) => rows.some((r) => r.weekday === d));
          return days.map((d) => (
            <Section key={d} title={`${t(...WEEKDAYS[d]!)}${d === today ? t(" (امروز)", " (today)") : ""}`}>
              {rows
                .filter((r) => r.weekday === d)
                .sort((a, b) => a.starts_at.localeCompare(b.starts_at))
                .map((r) => (
                  <Row
                    key={r.id}
                    title={r.subject_name ?? r.classroom_name}
                    subtitle={`${num(r.starts_at.slice(0, 5))}–${num(r.ends_at.slice(0, 5))} · ${r.classroom_name}${r.teacher_name ? ` · ${r.teacher_name}` : ""}${r.room ? ` · ${r.room}` : ""}`}
                  />
                ))}
            </Section>
          ));
        }}
      </Resource>
    </Screen>
  );
}
