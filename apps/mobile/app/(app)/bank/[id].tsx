import { must } from "@school/api-client";
import { Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";

import { useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { kindLabel } from "@/src/labels";
import { Badge, Button, Card, Empty, Field, Resource, Screen, Text } from "@/src/ui";

const PAGE = 30;

export default function Bank() {
  const { id, school, title } = useLocalSearchParams<{ id: string; school: string; title?: string }>();
  const { t, num } = useT();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const { state, reload } = useTenantData(
    `bank:${id}:${query}:${offset}`,
    (s, tenant) =>
      must(
        s.api.GET("/api/v1/tenants/{tenant_id}/schools/{school_id}/question-banks/{bank_id}/questions", {
          params: { path: { tenant_id: tenant, school_id: school, bank_id: id }, query: { q: query || undefined, limit: PAGE, offset } },
        }),
      ),
    [id, school, query, offset],
  );
  return (
    <>
      <Stack.Screen options={{ title: title ?? t("بانک سؤال", "Question bank") }} />
      <Screen onRefresh={() => void reload()}>
        <Field label={t("جستجو در سؤال‌ها", "Search questions")} value={q} onChangeText={setQ} returnKeyType="search" onSubmitEditing={() => { setOffset(0); setQuery(q.trim()); }} />
        <Resource state={state} reload={() => void reload()}>
          {(page) => (
            <>
              {page.items.length ? (
                page.items.map((x) => (
                  <Card key={x.id}>
                    <Text>{x.prompt}</Text>
                    <Text size="caption" muted>
                      {kindLabel(x.kind, t)} · {num(x.points)} {t("نمره", "pts")}
                      {x.difficulty ? ` · ${t("دشواری", "difficulty")} ${num(x.difficulty)}` : ""}
                    </Text>
                    {x.tags.length ? <Badge label={x.tags.join("، ")} /> : null}
                  </Card>
                ))
              ) : (
                <Empty text={t("سؤالی پیدا نشد.", "No questions found.")} />
              )}
              <Text muted size="caption">
                {num(Math.min(page.total, offset + 1))}–{num(Math.min(page.total, offset + page.items.length))} {t("از", "of")} {num(page.total)}
              </Text>
              {offset > 0 ? <Button label={t("قبلی", "Previous")} variant="secondary" onPress={() => setOffset(Math.max(0, offset - PAGE))} /> : null}
              {offset + PAGE < page.total ? <Button label={t("بعدی", "Next")} variant="secondary" onPress={() => setOffset(offset + PAGE)} /> : null}
              <Text muted size="caption">{t("ساخت و ویرایش سؤال در نسخه وب انجام می‌شود.", "Questions are created and edited on the web.")}</Text>
            </>
          )}
        </Resource>
      </Screen>
    </>
  );
}
