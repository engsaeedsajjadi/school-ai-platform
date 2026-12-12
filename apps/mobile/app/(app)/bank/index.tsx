import { must } from "@school/api-client";
import { useRouter } from "expo-router";

import { useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { Badge, Empty, Resource, Row, Screen, Section } from "@/src/ui";

/** Banks of every school the person teaches in; the API decides which banks each may see. */
export default function Banks() {
  const { t, num } = useT();
  const router = useRouter();
  const { state, reload } = useTenantData("banks", async (s, tenant) => {
    const classes = await must(s.api.GET("/api/v1/tenants/{tenant_id}/my-classes", { params: { path: { tenant_id: tenant } } }));
    const schools = [...new Set(classes.filter((c) => c.role === "teacher").map((c) => c.school_id))];
    return Promise.all(
      schools.map(async (school_id) => ({
        school_id,
        banks: await must(s.api.GET("/api/v1/tenants/{tenant_id}/schools/{school_id}/question-banks", { params: { path: { tenant_id: tenant, school_id } } })),
      })),
    );
  });
  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(schools) => {
          const all = schools.flatMap((s) => s.banks);
          if (!all.length) return <Empty text={t("بانک سؤالی ندارید. بانک را در نسخه وب بسازید.", "You have no question banks. Create one on the web.")} />;
          return schools.map((s) => (
            <Section key={s.school_id} title={schools.length > 1 ? t("مدرسه", "School") : t("بانک‌های سؤال", "Question banks")}>
              {s.banks.map((b) => (
                <Row
                  key={b.id}
                  title={b.title}
                  subtitle={b.subject_name ?? b.description ?? undefined}
                  trailing={<Badge label={`${num(b.question_count)} ${t("سؤال", "questions")}`} />}
                  onPress={() => router.push({ pathname: "/bank/[id]", params: { id: b.id, school: b.school_id, title: b.title } })}
                />
              ))}
            </Section>
          ));
        }}
      </Resource>
    </Screen>
  );
}
